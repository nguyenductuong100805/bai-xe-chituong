import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
from pathlib import Path
from typing import Dict

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.database import Base, SessionLocal, engine, transaction_scope
from app.dal.license_dal import LicenseRuleDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.routers import auth, chat, contracts, direct_messages, incidents, notifications, reports, vehicles
from app.routers.auth import ensure_admin_account
from app.services.rental_service import RentalService

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("/tmp/uploads") if os.environ.get("VERCEL") else Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Ánh xạ tên trường dữ liệu sang tiếng Việt thân thiện cho thông báo lỗi nhập liệu
FIELD_LABELS_VI: Dict[str, str] = {
    "username": "Tên đăng nhập",
    "password": "Mật khẩu",
    "full_name": "Họ và tên",
    "customer_name": "Họ tên người thuê",
    "phone": "Số điện thoại",
    "customer_phone": "Số điện thoại người thuê",
    "id_card": "Số CCCD / Căn cước",
    "customer_id_card": "Số CCCD người thuê",
    "driver_license": "Số giấy phép lái xe",
    "license_class": "Hạng bằng lái",
    "license_front_url": "Ảnh mặt trước bằng lái",
    "license_plate": "Biển số xe",
    "brand": "Hãng xe",
    "model": "Dòng xe",
    "year": "Năm sản xuất",
    "seats": "Số chỗ ngồi",
    "daily_rate": "Giá thuê theo ngày",
    "monthly_rate": "Giá thuê theo tháng",
    "start_date": "Ngày bắt đầu",
    "expected_end_date": "Ngày kết thúc",
    "requested_end_date": "Ngày gia hạn đến",
    "actual_return_date": "Ngày trả xe thực tế",
    "return_odometer": "Số km lúc trả xe",
    "deposit_proof_image_url": "Ảnh biên lai chuyển cọc",
    "description": "Nội dung mô tả",
    "reason": "Lý do",
    "admin_resolution_note": "Nội dung quyết định xử lý",
    "rating": "Số sao đánh giá",
    "comment": "Nội dung nhận xét",
    "message": "Nội dung tin nhắn",
    "estimated_trip_km": "Quãng đường dự kiến (km)",
    "overnight_nights": "Số đêm lưu trú",
}


def format_validation_errors_vi(exc: RequestValidationError) -> str:
    messages = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if str(p) not in {"body", "query", "path"}]
        raw_field = loc[-1] if loc else ""
        label = FIELD_LABELS_VI.get(raw_field, "Thông tin nhập vào")
        err_type = err.get("type", "")
        ctx = err.get("ctx") or {}

        if err_type == "missing":
            messages.append(f"Vui lòng nhập {label.lower()}.")
        elif err_type == "string_too_short":
            min_len = ctx.get("min_length", "")
            messages.append(f"{label} quá ngắn (cần tối thiểu {min_len} ký tự).")
        elif err_type == "string_too_long":
            max_len = ctx.get("max_length", "")
            messages.append(f"{label} vượt quá độ dài cho phép (tối đa {max_len} ký tự).")
        elif err_type in {"greater_than", "greater_than_equal"}:
            bound = ctx.get("gt", ctx.get("ge", 0))
            messages.append(f"{label} phải lớn hơn hoặc bằng {bound}.")
        elif err_type in {"less_than", "less_than_equal"}:
            bound = ctx.get("lt", ctx.get("le", ""))
            messages.append(f"{label} không được vượt quá {bound}.")
        elif "date" in err_type or "datetime" in err_type:
            messages.append(f"{label} chưa đúng định dạng ngày/giờ hợp lệ.")
        elif "int" in err_type or "float" in err_type:
            messages.append(f"{label} phải là một con số hợp lệ.")
        elif err_type == "enum":
            messages.append(f"Lựa chọn cho mục {label.lower()} không hợp lệ.")
        elif err_type == "value_error":
            raw_msg = str(err.get("msg", "")).replace("Value error, ", "").strip()
            messages.append(raw_msg or f"{label} chưa hợp lệ, vui lòng kiểm tra lại.")
        else:
            messages.append(f"{label} chưa đúng định dạng yêu cầu, vui lòng kiểm tra lại.")

    unique_msgs = []
    for m in messages:
        if m not in unique_msgs:
            unique_msgs.append(m)
    return " ".join(unique_msgs) if unique_msgs else "Thông tin nhập chưa hợp lệ, vui lòng kiểm tra lại."


async def _periodic_background_worker(interval_seconds: int = 60) -> None:
    """
    Tác vụ chạy nền mỗi 60 giây:
    1. Quét tự động hết hạn đơn quá thời gian chờ duyệt / chờ chuyển cọc & báo Hàng chờ.
    2. Quét nhắc lịch sắp đến giờ nhận xe / trả xe.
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
    app.state.db_ready = False
    worker_task = None
    try:
        is_vercel_pg = bool(
            os.environ.get("VERCEL")
            and not str(engine.url).startswith("sqlite")
        )
        if not is_vercel_pg:
            Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            if not is_vercel_pg:
                with transaction_scope(db):
                    PolicyDAL(db).ensure_default_policies()
                    PromoDAL(db).ensure_sample_promos()
                    LicenseRuleDAL(db).ensure_default_rules()
            ensure_admin_account(db)
            if not is_vercel_pg:
                svc = RentalService(db)
                svc.expire_overdue_contracts()
                svc.scan_upcoming_reminders()
        finally:
            db.close()

        app.state.db_ready = True
        if not os.environ.get("VERCEL"):
            worker_task = asyncio.create_task(_periodic_background_worker(60))
    except Exception as exc:
        logger.error("Database startup initialization failed: %s", exc)
        app.state.db_ready = False

    yield

    if worker_task is not None:
        worker_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task


app = FastAPI(
    title="Bãi Xe Chí Tường — Hệ Thống Đặt Xe Tự Lái & Có Tài Xế",
    description="Nền tảng cho thuê ô tô tự lái và có tài xế an toàn, minh bạch.",
    version="3.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=800)


@app.exception_handler(RequestValidationError)
def handle_validation_error(_request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": format_validation_errors_vi(exc)},
    )


@app.exception_handler(IntegrityError)
def handle_db_integrity_error(_request: Request, exc: IntegrityError):
    logger.warning("Database integrity constraint triggered: %s", exc)
    return JSONResponse(
        status_code=409,
        content={
            "detail": (
                "Thông tin bạn vừa nhập bị trùng với dữ liệu đã có trên hệ thống "
                "(ví dụ: số điện thoại, tên đăng nhập hoặc biển số xe). Vui lòng kiểm tra lại."
            )
        },
    )


@app.exception_handler(SQLAlchemyError)
def handle_sqlalchemy_error(_request: Request, exc: SQLAlchemyError):
    logger.error("Database operation failed: %s", exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Hệ thống đang bận xử lý dữ liệu, vui lòng thử lại sau giây lát."
        },
    )


@app.exception_handler(Exception)
def handle_unexpected_error(_request: Request, exc: Exception):
    logger.exception("Unhandled server exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Đã xảy ra sự cố ngoài ý muốn trong lúc xử lý yêu cầu. Vui lòng thử lại sau."
        },
    )


app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(vehicles.router)
app.include_router(contracts.router)
app.include_router(notifications.router)
app.include_router(incidents.router)
app.include_router(reports.router)
app.include_router(direct_messages.router)


@app.get("/api/health")
def health_check():
    if not getattr(app.state, "db_ready", True):
        return {
            "status": "degraded",
            "brand": "Bãi Xe Chí Tường",
            "message": "Kết nối dữ liệu đang khởi động lại, vui lòng chờ giây lát.",
        }
    return {"status": "ok", "brand": "Bãi Xe Chí Tường"}
