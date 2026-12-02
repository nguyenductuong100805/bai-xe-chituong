from datetime import datetime
from typing import Dict, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import transaction_scope
from app.dal.auth_dal import AuthDAL
from app.dal.license_dal import LicenseRuleDAL
from app.dal.notification_dal import NotificationDAL
from app.models.entities import Customer, Vehicle
from app.models.enums import LICENSE_STATUS_VI, LicenseVerificationStatus

# Thứ bậc hạng GPLX theo Điều 57 Luật Trật tự, an toàn giao thông đường bộ 2024 (hiệu lực 01/01/2025)
# Kèm điều khoản chuyển tiếp cho GPLX mẫu cũ còn thời hạn (B1 -> B_AUTO, B2 -> B, E -> D2)
LICENSE_RANK_MAP: Dict[str, Tuple[int, bool, str]] = {
    "B_AUTO": (15, True, "Hạng B (Chỉ lái số tự động)"),
    "B1": (15, True, "Hạng B1 cũ (Tương đương B số tự động)"),
    "B": (20, False, "Hạng B (Số sàn & số tự động, đến 08 chỗ không kể ghế lái)"),
    "B2": (20, False, "Hạng B2 cũ (Tương đương hạng B)"),
    "C1": (30, False, "Hạng C1 (Tải > 3.5–7.5 tấn & các xe hạng B)"),
    "C": (40, False, "Hạng C (Tải > 7.5 tấn & các xe hạng B, C1)"),
    "D1": (50, False, "Hạng D1 (Chở người trên 08 đến 16 chỗ & B, C1, C)"),
    "D2": (60, False, "Hạng D2 (Chở người trên 16 đến 29 chỗ & B..D1)"),
    "E": (60, False, "Hạng E cũ (Tương đương hạng D2)"),
    "D": (70, False, "Hạng D (Chở người trên 29 chỗ & B..D2)"),
}


class LicenseService:
    """
    Nghiệp vụ xác thực GPLX của khách hàng & kiểm tra hạng GPLX tối thiểu khi đặt xe tự lái.
    """

    def __init__(self, db: Session):
        self.db = db
        self.auth_dal = AuthDAL(db)
        self.rule_dal = LicenseRuleDAL(db)
        self.notif_dal = NotificationDAL(db)

    @staticmethod
    def normalize_license_class(raw_class: Optional[str]) -> str:
        if not raw_class:
            return ""
        clean = raw_class.strip().upper().replace(" ", "_")
        if clean not in LICENSE_RANK_MAP:
            valid_list = "B (số tự động), B, C1, C, D1, D2, D"
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Hạng bằng lái '{raw_class}' không hợp lệ theo quy định hiện hành. Các hạng được hỗ trợ: {valid_list}.",
            )
        return clean

    def submit_license_for_verification(
        self,
        customer_id: int,
        driver_license_number: str,
        license_class: str,
        license_front_url: str,
        license_back_url: Optional[str] = None,
    ) -> Customer:
        customer = self.auth_dal.get_customer_by_id(customer_id)
        if not customer:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ khách hàng.")

        norm_cls = self.normalize_license_class(license_class)
        with transaction_scope(self.db):
            customer.driver_license = driver_license_number.strip()
            customer.license_class = norm_cls
            customer.license_front_url = license_front_url.strip()
            if license_back_url is not None:
                customer.license_back_url = license_back_url.strip() or None
            customer.license_status = LicenseVerificationStatus.PENDING
            customer.license_reject_reason = None
            customer.license_verified_at = None
            self.auth_dal.update_customer(customer)

            self.notif_dal.push(
                recipient_role="ADMIN",
                category="LICENSE",
                title="Yêu cầu duyệt GPLX mới",
                message=(
                    f"Khách hàng {customer.full_name} ({customer.phone}) vừa gửi hồ sơ GPLX "
                    f"số {customer.driver_license} (hạng {norm_cls}) chờ xác thực."
                ),
            )
        return customer

    def review_customer_license(
        self,
        customer_id: int,
        approve: bool,
        license_class: Optional[str] = None,
        reject_reason: Optional[str] = None,
    ) -> Customer:
        customer = self.auth_dal.get_customer_by_id(customer_id)
        if not customer:
            raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ khách hàng.")

        with transaction_scope(self.db):
            if approve:
                if license_class:
                    customer.license_class = self.normalize_license_class(license_class)
                elif not customer.license_class:
                    customer.license_class = "B"
                customer.license_status = LicenseVerificationStatus.VERIFIED
                customer.license_reject_reason = None
                customer.license_verified_at = datetime.now()
                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=customer.id,
                    category="LICENSE",
                    title="GPLX đã được xác thực thành công",
                    message=(
                        f"Giấy phép lái xe hạng {customer.license_class} của bạn đã được Admin xác thực. "
                        "Bạn đã có thể đặt xe tự lái trên toàn hệ thống!"
                    ),
                )
            else:
                if not reject_reason or len(reject_reason.strip()) < 3:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Vui lòng nhập lý do từ chối GPLX (tối thiểu 3 ký tự).",
                    )
                customer.license_status = LicenseVerificationStatus.REJECTED
                customer.license_reject_reason = reject_reason.strip()
                customer.license_verified_at = None
                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=customer.id,
                    category="LICENSE",
                    title="Hồ sơ GPLX bị từ chối",
                    message=(
                        f"Hồ sơ GPLX của bạn chưa được duyệt. Lý do: {customer.license_reject_reason}. "
                        "Vui lòng kiểm tra và gửi lại ảnh rõ nét."
                    ),
                )
            self.auth_dal.update_customer(customer)
        return customer

    def validate_self_drive_eligibility(
        self, customer: Optional[Customer], vehicle: Vehicle
    ) -> None:
        """
        Kiểm tra bắt buộc ở Backend trước khi cho đặt xe tự lái (`SELF_DRIVE`):
        1. Khách hàng phải có `license_status == VERIFIED`.
        2. Hạng GPLX của khách phải đạt hạng tối thiểu cho số chỗ ngồi & loại hộp số của xe theo Luật 2024.
        """
        if not customer or customer.license_status != LicenseVerificationStatus.VERIFIED:
            cur_st = customer.license_status.value if customer else "UNSUBMITTED"
            cur_vi = LICENSE_STATUS_VI.get(cur_st, "chưa được xác thực")
            reason_note = (
                f" (Lý do cần bổ sung: {customer.license_reject_reason})"
                if customer and customer.license_status == LicenseVerificationStatus.REJECTED and customer.license_reject_reason
                else ""
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Bạn chưa thể đặt xe tự lái vì bằng lái xe hiện ở trạng thái '{cur_vi}'{reason_note}. "
                    "Vui lòng gửi ảnh bằng lái trong mục Hồ sơ cá nhân để Ban quản trị xác thực, hoặc chọn hình thức Thuê xe có tài xế."
                ),
            )

        cls_key = (customer.license_class or "").strip().upper()
        if cls_key not in LICENSE_RANK_MAP:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Hồ sơ GPLX chưa cập nhật hạng bằng lái hợp lệ theo Luật TTATGTĐB 2024.",
            )

        user_rank, is_auto_only, user_label = LICENSE_RANK_MAP[cls_key]

        # Kiểm tra hộp số: bằng B chỉ số tự động không được lái xe số sàn
        is_manual_car = "sàn" in (vehicle.transmission or "").lower()
        if is_auto_only and is_manual_car:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"{user_label} chỉ được phép điều khiển xe số tự động, không đủ điều kiện "
                    f"thuê xe {vehicle.brand} {vehicle.model} ({vehicle.transmission})."
                ),
            )

        # Kiểm tra bảng ánh xạ số chỗ ngồi -> hạng GPLX tối thiểu từ DB
        self.rule_dal.ensure_default_rules()
        rule = self.rule_dal.find_rule_for_seats(vehicle.seats)
        if not rule:
            if vehicle.seats > 9 and user_rank < 50:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Xe {vehicle.seats} chỗ yêu cầu GPLX tối thiểu hạng D1 theo Luật TTATGTĐB 2024.",
                )
            return

        if is_auto_only and rule.allow_auto_restricted_for_automatic_car and not is_manual_car:
            return

        if user_rank < rule.min_rank_order:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Xe {vehicle.seats} chỗ yêu cầu tối thiểu GPLX hạng {rule.min_license_class} "
                    f"theo Luật TTATGTĐB 2024 (hiện tại bạn đang dùng {user_label})."
                ),
            )
