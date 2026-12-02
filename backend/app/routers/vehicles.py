import base64
from datetime import date, datetime
import os
from pathlib import Path
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db, transaction_scope
from app.core.security import (
    Principal,
    assert_can_manage_vehicle,
    get_optional_principal,
    require_principal,
    require_roles,
    sanitize_vehicle_out,
)
from app.dal.auth_dal import AuthDAL
from app.dal.contract_dal import ContractDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import VehicleWaitlist
from app.models.enums import ListingStatus, RentalType, VehicleStatus
from app.schemas.schemas import (
    CarCalendarBulkUpsert,
    CarCalendarEntryOut,
    CarCalendarEntryUpsert,
    DriverProfileOut,
    FinishMaintenanceRequest,
    MaintenanceRequest,
    OwnerMetricsOut,
    ReviewCreate,
    ReviewOut,
    VehicleCreate,
    VehicleDetailOut,
    VehicleListingReviewRequest,
    VehicleListingSettingsUpdate,
    VehicleOut,
    VehicleScheduleSlotOut,
    WaitlistCreate,
    WaitlistOut,
)
from app.services.rental_service import RentalService
from app.services.vehicle_service import VehicleService

router = APIRouter(prefix="/api/vehicles", tags=["Vehicles"])
UPLOAD_DIR = Path("/tmp/uploads") if os.environ.get("VERCEL") else Path("uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


class MediaUploadRequest(BaseModel):
    filename: str
    content_base64: str


@router.post("/upload-media")
def upload_vehicle_media(payload: MediaUploadRequest):
    raw_b64 = payload.content_base64
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        binary = base64.b64decode(raw_b64)
    except Exception:
        raise HTTPException(status_code=400, detail="Tệp hình ảnh hoặc video không hợp lệ.")

    ext = Path(payload.filename).suffix.lower() or ".bin"
    if ext not in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".webm", ".mov"}:
        raise HTTPException(
            status_code=400,
            detail="Chỉ hỗ trợ tệp hình ảnh (JPG, PNG, WEBP) hoặc video (MP4, WEBM, MOV).",
        )

    # Trên môi trường Serverless (Vercel), thư mục /tmp bị xóa sau mỗi phiên lạnh;
    # với ảnh tải qua kênh dự phòng, trả trực tiếp Data URI bền vững để lưu CSDL không bao giờ mất khi F5.
    if os.environ.get("VERCEL") and ext in {".jpg", ".jpeg", ".png", ".webp"}:
        mime_map = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }
        clean_b64 = base64.b64encode(binary).decode("ascii")
        return {"url": f"data:{mime_map[ext]};base64,{clean_b64}"}

    file_name = f"{uuid.uuid4().hex}{ext}"
    dest = UPLOAD_DIR / file_name
    dest.write_bytes(binary)
    return {"url": f"/uploads/{file_name}"}


@router.get("", response_model=List[VehicleOut])
def list_vehicles(
    rental_type: Optional[RentalType] = Query(default=None),
    status: Optional[VehicleStatus] = Query(default=None),
    listing_status: Optional[ListingStatus] = Query(default=None),
    public_only: bool = Query(default=False),
    driver_id: Optional[int] = Query(default=None),
    keyword: Optional[str] = Query(default=None),
    city: Optional[str] = Query(default=None),
    seats: Optional[int] = Query(default=None),
    transmission: Optional[str] = Query(default=None),
    fuel_type: Optional[str] = Query(default=None),
    no_collateral: Optional[bool] = Query(default=None),
    delivery_available: Optional[bool] = Query(default=None),
    instant_book: Optional[bool] = Query(default=None),
    max_price: Optional[float] = Query(default=None),
    sort_by: Optional[str] = Query(default=None),
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    vehicles = VehicleService(db).list_vehicles(
        rental_type=rental_type,
        vehicle_status=status,
        listing_status=listing_status,
        public_only=public_only,
        driver_id=driver_id,
        keyword=keyword,
        city=city,
        seats=seats,
        transmission=transmission,
        fuel_type=fuel_type,
        no_collateral=no_collateral,
        delivery_available=delivery_available,
        instant_book=instant_book,
        max_price=max_price,
        sort_by=sort_by,
        slim_media=True,
    )
    return [sanitize_vehicle_out(v, principal) for v in vehicles]


@router.get("/available", response_model=List[VehicleOut])
def find_available_vehicles(
    start_date: date = Query(...),
    end_date: date = Query(...),
    rental_type: Optional[RentalType] = Query(default=None),
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    vehicles = VehicleDAL(db).find_available_in_date_range(
        start_date, end_date, rental_type, slim_media=True
    )
    return [sanitize_vehicle_out(v, principal) for v in vehicles]


@router.get("/{vehicle_id}", response_model=VehicleDetailOut)
def get_vehicle_detail(
    vehicle_id: int,
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    vehicle = VehicleService(db).get_vehicle_detail(vehicle_id)
    extra = {}
    if vehicle.driver_id:
        metrics = ContractDAL(db).compute_owner_metrics(vehicle.driver_id)
        extra["owner_metrics"] = OwnerMetricsOut(**metrics).model_dump()
    return sanitize_vehicle_out(vehicle, principal, is_detail=True, extra_detail=extra)


@router.post("", response_model=VehicleOut, status_code=201)
def create_vehicle(
    payload: VehicleCreate,
    principal: Principal = Depends(require_roles("ADMIN", "DRIVER")),
    db: Session = Depends(get_db),
):
    if principal.role == "DRIVER":
        payload.driver_id = principal.driver_id
        payload.created_by_role = "DRIVER"
    else:
        payload.created_by_role = "ADMIN"
    created = VehicleService(db).create_vehicle(payload)
    return sanitize_vehicle_out(created, principal)


@router.post("/{vehicle_id}/review-listing", response_model=VehicleOut)
def review_vehicle_listing(
    vehicle_id: int,
    payload: VehicleListingReviewRequest,
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    updated = VehicleService(db).review_vehicle_listing(vehicle_id, payload)
    return sanitize_vehicle_out(updated, principal)


@router.patch("/{vehicle_id}/listing-settings", response_model=VehicleOut)
def update_vehicle_listing_settings(
    vehicle_id: int,
    payload: VehicleListingSettingsUpdate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    vehicle = VehicleDAL(db).get_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin xe.")
    assert_can_manage_vehicle(principal, vehicle)
    updated = VehicleService(db).update_listing_settings(vehicle_id, payload)
    return sanitize_vehicle_out(updated, principal)


@router.post("/{vehicle_id}/reviews", response_model=ReviewOut, status_code=201)
def add_vehicle_review(
    vehicle_id: int,
    payload: ReviewCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    if isinstance(principal, Principal):
        user = AuthDAL(db).get_by_id(principal.user_id)
        if user:
            payload.author_name = user.full_name
            payload.author_username = user.username
            payload.author_avatar_url = user.avatar_url
            if not payload.author_avatar_url and user.customer_id:
                cust = AuthDAL(db).get_customer_by_id(user.customer_id)
                if cust:
                    payload.author_avatar_url = cust.avatar_url
            elif not payload.author_avatar_url and user.driver_id:
                drv = AuthDAL(db).get_driver_by_id(user.driver_id)
                if drv:
                    payload.author_avatar_url = drv.avatar_url
    elif not payload.author_name:
        payload.author_name = "Khách thuê"
    return VehicleService(db).add_review(vehicle_id, payload)


@router.post("/{vehicle_id}/maintenance", response_model=VehicleOut)
def send_to_maintenance(
    vehicle_id: int,
    payload: MaintenanceRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    vehicle = VehicleDAL(db).get_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin xe.")
    assert_can_manage_vehicle(principal, vehicle)
    updated = VehicleService(db).send_to_maintenance(vehicle_id, payload)
    return sanitize_vehicle_out(updated, principal)


@router.post("/{vehicle_id}/finish-maintenance", response_model=VehicleOut)
def finish_maintenance(
    vehicle_id: int,
    payload: FinishMaintenanceRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    vehicle = VehicleDAL(db).get_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin xe.")
    assert_can_manage_vehicle(principal, vehicle)
    updated = VehicleService(db).finish_maintenance(vehicle_id, payload)
    return sanitize_vehicle_out(updated, principal)


@router.get("/{vehicle_id}/payment-info", response_model=Optional[DriverProfileOut])
def get_vehicle_payment_info(vehicle_id: int, db: Session = Depends(get_db)):
    """Chỉ trả thông tin tài khoản ngân hàng & mã QR để khách chuyển cọc; che số điện thoại & CCCD chủ xe."""
    vehicle = VehicleDAL(db).get_by_id(vehicle_id)
    if not vehicle or not vehicle.driver_id:
        return None
    driver = AuthDAL(db).get_driver_by_id(vehicle.driver_id)
    if not driver:
        return None
    out = DriverProfileOut.model_validate(driver).model_dump()
    out["phone"] = f"{driver.phone[:3]}****{driver.phone[-3:]}" if driver.phone and len(driver.phone) > 5 else "***"
    out["id_card"] = "********"
    out["license_image_url"] = None
    return DriverProfileOut(**out)


@router.get("/{vehicle_id}/calendar", response_model=List[CarCalendarEntryOut])
def list_vehicle_calendar(
    vehicle_id: int,
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
):
    cal_map = VehicleDAL(db).get_calendar_map(vehicle_id, start_date, end_date)
    return [cal_map[k] for k in sorted(cal_map.keys())]


@router.put("/{vehicle_id}/calendar", response_model=CarCalendarEntryOut)
def upsert_vehicle_calendar_entry(
    vehicle_id: int,
    payload: CarCalendarEntryUpsert,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    dal = VehicleDAL(db)
    vehicle = dal.get_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin xe.")
    assert_can_manage_vehicle(principal, vehicle)
    with transaction_scope(db):
        return dal.upsert_calendar_entry(
            vehicle_id=vehicle_id,
            calendar_date=payload.calendar_date,
            is_blocked=payload.is_blocked,
            custom_daily_rate=payload.custom_daily_rate,
            note=payload.note,
        )


@router.put("/{vehicle_id}/calendar/bulk", response_model=List[CarCalendarEntryOut])
def upsert_vehicle_calendar_range(
    vehicle_id: int,
    payload: CarCalendarBulkUpsert,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.")
    if (payload.end_date - payload.start_date).days > 90:
        raise HTTPException(status_code=400, detail="Chỉ cho phép thiết lập lịch tối đa 90 ngày mỗi lần.")
    dal = VehicleDAL(db)
    vehicle = dal.get_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin xe.")
    assert_can_manage_vehicle(principal, vehicle)
    with transaction_scope(db):
        return dal.upsert_calendar_range(
            vehicle_id=vehicle_id,
            start_date=payload.start_date,
            end_date=payload.end_date,
            is_blocked=payload.is_blocked,
            custom_daily_rate=payload.custom_daily_rate,
            note=payload.note,
        )


@router.get("/{vehicle_id}/schedule", response_model=List[VehicleScheduleSlotOut])
def get_vehicle_schedule(vehicle_id: int, db: Session = Depends(get_db)):
    RentalService(db).expire_overdue_contracts()
    contracts = ContractDAL(db).get_live_schedule_for_vehicle(vehicle_id)
    result = []
    for c in contracts:
        s_dt = c.start_datetime or datetime.combine(c.start_date, datetime.min.time())
        e_dt = c.expected_end_datetime or datetime.combine(
            c.expected_end_date, datetime.max.time().replace(microsecond=0)
        )
        result.append(
            VehicleScheduleSlotOut(
                contract_id=c.id,
                contract_code=c.contract_code,
                status=c.status,
                start_datetime=s_dt,
                expected_end_datetime=e_dt,
                actual_handover_at=c.actual_handover_at,
            )
        )
    return result


@router.get("/{vehicle_id}/waitlist", response_model=List[WaitlistOut])
def get_vehicle_waitlist(vehicle_id: int, db: Session = Depends(get_db)):
    return ContractDAL(db).list_waitlist(vehicle_id)


@router.post("/{vehicle_id}/waitlist", response_model=WaitlistOut, status_code=201)
def join_vehicle_waitlist(
    vehicle_id: int,
    payload: WaitlistCreate,
    db: Session = Depends(get_db),
):
    vehicle = VehicleDAL(db).get_by_id(vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin xe.")
    with transaction_scope(db):
        item = VehicleWaitlist(
            vehicle_id=vehicle_id,
            customer_id=payload.customer_id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            desired_start_datetime=payload.desired_start_datetime,
            desired_end_datetime=payload.desired_end_datetime,
            note=payload.note,
            status="WAITING",
        )
        return ContractDAL(db).add_waitlist(item)
