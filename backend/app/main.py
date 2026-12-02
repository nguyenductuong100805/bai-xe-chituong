import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.database import Base, SessionLocal, engine, transaction_scope
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.routers import auth, chat, contracts, vehicles
from app.routers.auth import ensure_admin_account
from app.services.rental_service import RentalService

UPLOAD_DIR = Path("/tmp/uploads") if os.environ.get("VERCEL") else Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


async def _periodic_expiry_worker(interval_seconds: int = 60) -> None:
    """
    Job định kỳ chạy nền (mỗi 60 giây khi chạy server liên tục) để tự động chuyển
    các đơn REQUESTED quá hạn duyệt hoặc AWAITING_DEPOSIT quá hạn cọc sang EXPIRED
    và thông báo cho Hàng chờ.
    """
    while True:
        await asyncio.sleep(interval_seconds)
        db = SessionLocal()
        try:
            RentalService(db).expire_overdue_contracts()
        except Exception:
            pass
        finally:
            db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_init_error = None
    expiry_task = None
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            with transaction_scope(db):
                PolicyDAL(db).ensure_default_policies()
                PromoDAL(db).ensure_sample_promos()
            ensure_admin_account(db)
            RentalService(db).expire_overdue_contracts()
        finally:
            db.close()

        if not os.environ.get("VERCEL"):
            expiry_task = asyncio.create_task(_periodic_expiry_worker(60))
    except Exception as exc:
        app.state.db_init_error = str(exc)

    yield

    if expiry_task is not None:
        expiry_task.cancel()
        with suppress(asyncio.CancelledError):
            await expiry_task


app = FastAPI(
    title="Nhà Xe Chí Tường — API Quản Lý & Sàn Cho Thuê Ô Tô",
    description="Hệ thống sàn cho thuê xe tự lái & có tài xế chuẩn DAL + ORM + Transaction + State Machine.",
    version="2.1.0",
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


@app.get("/api/health")
def health_check():
    err = getattr(app.state, "db_init_error", None)
    if err:
        return {"status": "degraded", "brand": "Nhà Xe Chí Tường", "db_error": err}
    return {"status": "ok", "brand": "Nhà Xe Chí Tường"}
