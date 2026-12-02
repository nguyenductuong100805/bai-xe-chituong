from datetime import date
import json
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import transaction_scope
from app.dal.notification_dal import NotificationDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import MaintenanceRecord, Review, Vehicle, VehicleStateLog
from app.models.enums import LISTING_STATUS_VI, ListingStatus, RentalType, VehicleStatus
from app.schemas.schemas import (
    FinishMaintenanceRequest,
    MaintenanceRequest,
    ReviewCreate,
    VehicleCreate,
    VehicleListingReviewRequest,
    VehicleListingSettingsUpdate,
)
from app.state_machine.vehicle_sm import (
    InvalidStateTransitionError,
    VehicleStateMachine,
    VehicleTrigger,
)


class VehicleService:
    def __init__(self, db: Session):
        self.db = db
        self.vehicle_dal = VehicleDAL(db)
        self.notif_dal = NotificationDAL(db)

    def list_vehicles(
        self,
        rental_type: Optional[RentalType] = None,
        vehicle_status: Optional[VehicleStatus] = None,
        listing_status: Optional[ListingStatus] = None,
        public_only: bool = False,
        driver_id: Optional[int] = None,
        keyword: Optional[str] = None,
        city: Optional[str] = None,
        seats: Optional[int] = None,
        transmission: Optional[str] = None,
        fuel_type: Optional[str] = None,
        no_collateral: Optional[bool] = None,
        delivery_available: Optional[bool] = None,
        instant_book: Optional[bool] = None,
        max_price: Optional[float] = None,
        sort_by: Optional[str] = None,
        slim_media: bool = False,
    ) -> List[Vehicle]:
        return self.vehicle_dal.filter_vehicles(
            rental_type=rental_type,
            status=vehicle_status,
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
            slim_media=slim_media,
        )

    def get_vehicle_detail(self, vehicle_id: int) -> Vehicle:
        vehicle = self.vehicle_dal.get_with_logs(vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")
        return vehicle

    def create_vehicle(self, payload: VehicleCreate) -> Vehicle:
        if self.vehicle_dal.get_by_license_plate(payload.license_plate):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Biển số '{payload.license_plate}' đã tồn tại trong hệ thống.",
            )
        with transaction_scope(self.db):
            data = payload.model_dump()
            gallery = data.pop("gallery_images", []) or []
            save_as_draft = bool(data.pop("save_as_draft", False))
            created_by_role = (data.pop("created_by_role", None) or "").upper()

            # Tránh ghép trùng hãng xe vào dòng xe (VD: brand="Mazda", model="Mazda 3" -> model="3")
            clean_brand = (data.get("brand") or "").strip()
            clean_model = (data.get("model") or "").strip()
            if clean_brand and clean_model.lower().startswith(clean_brand.lower() + " "):
                stripped = clean_model[len(clean_brand) :].strip()
                if stripped:
                    clean_model = stripped
            data["brand"] = clean_brand
            data["model"] = clean_model

            data["gallery_images"] = json.dumps(gallery)
            if not data.get("image_url") and gallery:
                data["image_url"] = gallery[0]

            # Nếu chủ xe/đối tác đăng mới -> DRAFT hoặc PENDING_REVIEW chờ Admin duyệt;
            # nếu Admin tạo nội bộ -> APPROVED ngay.
            is_partner_submission = bool(data.get("driver_id")) or created_by_role == "DRIVER"
            if save_as_draft:
                init_listing = ListingStatus.DRAFT
            elif is_partner_submission:
                init_listing = ListingStatus.PENDING_REVIEW
            else:
                init_listing = ListingStatus.APPROVED

            vehicle = Vehicle(
                **data,
                status=VehicleStatus.AVAILABLE,
                listing_status=init_listing,
            )
            self.vehicle_dal.create(vehicle)
            self.vehicle_dal.add_state_log(
                VehicleStateLog(
                    vehicle_id=vehicle.id,
                    from_status=VehicleStatus.AVAILABLE,
                    to_status=VehicleStatus.AVAILABLE,
                    trigger="INITIAL_REGISTER",
                    note=f"Đăng ký xe mới lên hệ thống ({LISTING_STATUS_VI.get(init_listing.value, 'Mới tạo')})",
                )
            )

            if init_listing == ListingStatus.PENDING_REVIEW:
                self.notif_dal.push(
                    recipient_role="ADMIN",
                    category="VEHICLE_APPROVAL",
                    vehicle_id=vehicle.id,
                    title="Xe đối tác mới chờ kiểm duyệt",
                    message=(
                        f"Chủ xe {vehicle.owner_name or vehicle.driver_name or 'Đối tác'} vừa đăng ký xe "
                        f"{vehicle.brand} {vehicle.model} ({vehicle.license_plate}) chờ Admin phê duyệt."
                    ),
                )
            return vehicle

    def review_vehicle_listing(
        self, vehicle_id: int, payload: VehicleListingReviewRequest
    ) -> Vehicle:
        vehicle = self.vehicle_dal.get_by_id(vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=404, detail="Không tìm thấy xe.")

        with transaction_scope(self.db):
            if payload.approve:
                vehicle.listing_status = ListingStatus.APPROVED
                vehicle.listing_reject_reason = None
                if vehicle.driver_id:
                    self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=vehicle.driver_id,
                        category="VEHICLE_APPROVAL",
                        vehicle_id=vehicle.id,
                        title="Xe của bạn đã được duyệt hiển thị!",
                        message=(
                            f"Xe {vehicle.brand} {vehicle.model} ({vehicle.license_plate}) đã được Admin phê duyệt "
                            "và đang hiển thị công khai trên sàn tìm kiếm."
                        ),
                    )
            else:
                if not payload.reject_reason or len(payload.reject_reason.strip()) < 3:
                    raise HTTPException(
                        status_code=400,
                        detail="Vui lòng nhập lý do từ chối duyệt xe (tối thiểu 3 ký tự).",
                    )
                vehicle.listing_status = ListingStatus.REJECTED
                vehicle.listing_reject_reason = payload.reject_reason.strip()
                if vehicle.driver_id:
                    self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=vehicle.driver_id,
                        category="VEHICLE_APPROVAL",
                        vehicle_id=vehicle.id,
                        title="Hồ sơ xe bị từ chối duyệt",
                        message=(
                            f"Xe {vehicle.brand} {vehicle.model} ({vehicle.license_plate}) chưa đạt yêu cầu duyệt. "
                            f"Lý do: {vehicle.listing_reject_reason}"
                        ),
                    )
            return self.vehicle_dal.update(vehicle)

    def update_listing_settings(
        self, vehicle_id: int, payload: VehicleListingSettingsUpdate
    ) -> Vehicle:
        vehicle = self.vehicle_dal.get_by_id(vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=404, detail="Không tìm thấy xe.")

        with transaction_scope(self.db):
            if payload.instant_book is not None:
                vehicle.instant_book = payload.instant_book

            if payload.action:
                act = payload.action.upper()
                if act == "PAUSE":
                    if vehicle.listing_status != ListingStatus.APPROVED:
                        raise HTTPException(
                            status_code=409,
                            detail="Chỉ những xe đã được duyệt mở cho thuê mới có thể tạm ngừng nhận khách.",
                        )
                    vehicle.listing_status = ListingStatus.PAUSED
                elif act == "RESUME":
                    if vehicle.listing_status != ListingStatus.PAUSED:
                        raise HTTPException(
                            status_code=409,
                            detail="Chỉ những xe đang tạm ngừng mới có thể bật nhận khách trở lại.",
                        )
                    vehicle.listing_status = ListingStatus.APPROVED
                elif act == "SUBMIT_REVIEW":
                    if vehicle.listing_status not in (ListingStatus.DRAFT, ListingStatus.REJECTED):
                        raise HTTPException(
                            status_code=409,
                            detail="Chỉ xe đang lưu nháp hoặc cần chỉnh sửa lại mới cần gửi duyệt.",
                        )
                    vehicle.listing_status = ListingStatus.PENDING_REVIEW
                    vehicle.listing_reject_reason = None
                    self.notif_dal.push(
                        recipient_role="ADMIN",
                        category="VEHICLE_APPROVAL",
                        vehicle_id=vehicle.id,
                        title="Chủ xe gửi duyệt lại phương tiện",
                        message=f"Xe {vehicle.brand} {vehicle.model} ({vehicle.license_plate}) vừa gửi duyệt lại.",
                    )
                else:
                    raise HTTPException(
                        status_code=400,
                        detail="Thao tác cập nhật trạng thái nhận khách không hợp lệ.",
                    )

            return self.vehicle_dal.update(vehicle)

    def add_review(self, vehicle_id: int, payload: ReviewCreate) -> Review:
        vehicle = self.vehicle_dal.get_by_id(vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")
        with transaction_scope(self.db):
            review = Review(
                vehicle_id=vehicle_id,
                reviewer_role="CUSTOMER",
                author_name=payload.author_name or "Khách hàng",
                author_username=payload.author_username,
                author_avatar_url=payload.author_avatar_url,
                rating=payload.rating,
                comment=payload.comment,
            )
            self.vehicle_dal.add_review(review)
            vehicle.rating = self.vehicle_dal.compute_average_rating(vehicle_id)
            self.vehicle_dal.update(vehicle)
            return review

    def send_to_maintenance(self, vehicle_id: int, payload: MaintenanceRequest) -> Vehicle:
        vehicle = self.vehicle_dal.get_by_id(vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")

        with transaction_scope(self.db):
            try:
                log = VehicleStateMachine.apply_transition(
                    vehicle, VehicleTrigger.SEND_TO_MAINTENANCE, note=payload.description
                )
            except InvalidStateTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            self.vehicle_dal.update(vehicle)
            self.vehicle_dal.add_maintenance_record(
                MaintenanceRecord(
                    vehicle_id=vehicle.id,
                    description=payload.description,
                    cost=payload.estimated_cost,
                    start_date=date.today(),
                    is_completed=False,
                )
            )
            self.vehicle_dal.add_state_log(log)
            return vehicle

    def finish_maintenance(self, vehicle_id: int, payload: FinishMaintenanceRequest) -> Vehicle:
        vehicle = self.vehicle_dal.get_by_id(vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")

        with transaction_scope(self.db):
            try:
                log = VehicleStateMachine.apply_transition(
                    vehicle,
                    VehicleTrigger.FINISH_MAINTENANCE,
                    note=payload.note or "Hoàn tất bảo trì, xe sẵn sàng cho thuê",
                )
            except InvalidStateTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            self.vehicle_dal.update(vehicle)
            self.vehicle_dal.complete_open_maintenance(
                vehicle_id=vehicle.id,
                end_date=date.today(),
                cost=payload.final_cost,
            )
            self.vehicle_dal.add_state_log(log)
            return vehicle
