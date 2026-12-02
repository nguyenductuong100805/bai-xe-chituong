import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.database import Base, SessionLocal, engine, transaction_scope
from app.dal.license_dal import LicenseRuleDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.routers import auth, chat, contracts, notifications, vehicles
from app.routers.auth import ensure_admin_account
from app.services.rental_service import RentalService

UPLOAD_DIR = Path("/tmp/uploads") if os.environ.get("VERCEL") else Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


async def _periodic_background_worker(interval_seconds: int = 60) -> None:
    """
    Job định kỳ chạy nền (mỗi 60 giây khi chạy server liên tục):
    1. Quét tự động hết hạn đơn REQUESTED / AWAITING_DEPOSIT quá hạn -> EXPIRED & báo Hàng chờ.
    2. Quét nhắc lịch sắp đến giờ nhận xe / trả xe -> lưu vào bảng notifications.
    """
    while True:
        await asyncio.sleep(interval_seconds)
        db = SessionLocal()
        try:
            svc = RentalService(db)
            svc.expire_overdue_contracts()
            svc.scan_upcoming_reminders()
        except Exception:
            pass
        finally:
            db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_init_error = None
    worker_task = None
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            with transaction_scope(db):
                PolicyDAL(db).ensure_default_policies()
                PromoDAL(db).ensure_sample_promos()
                LicenseRuleDAL(db).ensure_default_rules()
            ensure_admin_account(db)
            svc = RentalService(db)
            svc.expire_overdue_contracts()
            svc.scan_upcoming_reminders()
        finally:
            db.close()

        if not os.environ.get("VERCEL"):
            worker_task = asyncio.create_task(_periodic_background_worker(60))
    except Exception as exc:
        app.state.db_init_error = str(exc)

    yield

    if worker_task is not None:
        worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task


app = FastAPI(
    title="Nhà Xe Chí Tường — API Quản Lý & Sàn Cho Thuê Ô Tô",
    description="Hệ thống sàn cho thuê xe tự lái & có tài xế chuẩn DAL + ORM + Transaction + State Machine.",
    version="2.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(vehicles.router)
app.include_router(contracts.router)
app.include_router(notifications.router)


@app.get("/api/health")
def health_check():
    err = getattr(app.state, "db_init_error", None)
    if err:
        return {"status": "degraded", "brand": "Nhà Xe Chí Tường", "db_error": err}
    return {"status": "ok", "brand": "Nhà Xe Chí Tường"}
