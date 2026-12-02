from enum import Enum


class VehicleStatus(str, Enum):
    AVAILABLE = "AVAILABLE"               # Sẵn sàng đón khách
    RENTED = "RENTED"                     # Đang cho thuê
    MAINTENANCE = "MAINTENANCE"           # Đang bảo dưỡng


class ListingStatus(str, Enum):
    """Trạng thái duyệt đăng tin & hiển thị xe trên sàn (tách biệt với trạng thái vận hành VehicleStatus)."""

    DRAFT = "DRAFT"                       # Bản nháp chủ xe đang soạn
    PENDING_REVIEW = "PENDING_REVIEW"     # Chờ Ban quản trị kiểm duyệt
    APPROVED = "APPROVED"                 # Đã duyệt — đang hiển thị nhận khách
    REJECTED = "REJECTED"                 # Cần chỉnh sửa lại (kèm lý do)
    PAUSED = "PAUSED"                     # Chủ xe tạm ngừng nhận khách


class LicenseVerificationStatus(str, Enum):
    """Trạng thái xác thực Giấy phép lái xe (GPLX) của khách thuê xe tự lái."""

    UNSUBMITTED = "UNSUBMITTED"           # Chưa gửi hồ sơ bằng lái
    PENDING = "PENDING"                   # Đang chờ duyệt
    VERIFIED = "VERIFIED"                 # Đã xác thực hợp lệ
    REJECTED = "REJECTED"                 # Chưa đạt yêu cầu (kèm lý do)


class LicenseClass2024(str, Enum):
    """
    Danh mục hạng GPLX ô tô theo Luật Trật tự, an toàn giao thông đường bộ 2024
    (Luật số 36/2024/QH15, hiệu lực từ 01/01/2025), kèm hỗ trợ tương thích bằng cũ còn hạn.
    """

    B_AUTO = "B_AUTO"     # Hạng B (chỉ lái ô tô số tự động đến 08 chỗ không kể chỗ người lái)
    B = "B"               # Hạng B (số sàn & tự động đến 08 chỗ không kể chỗ người lái; tải <= 3.500kg)
    C1 = "C1"             # Hạng C1 (tải > 3.500 - 7.500kg & các xe hạng B)
    C = "C"               # Hạng C (tải > 7.500kg & các xe hạng B, C1)
    D1 = "D1"             # Hạng D1 (chở người trên 08 đến 16 chỗ không kể chỗ người lái & B, C1, C)
    D2 = "D2"             # Hạng D2 (chở người trên 16 đến 29 chỗ không kể chỗ người lái & B..D1)
    D = "D"               # Hạng D (chở người trên 29 chỗ không kể chỗ người lái & B..D2)
    # Tương thích chuyển tiếp GPLX mẫu cũ còn thời hạn theo điều khoản chuyển tiếp Luật 2024
    B1 = "B1"             # Tương đương B_AUTO
    B2 = "B2"             # Tương đương B
    E = "E"               # Tương đương D2/D


class ExtensionStatus(str, Enum):
    PENDING = "PENDING"                   # Chờ chủ xe phản hồi gia hạn
    APPROVED = "APPROVED"                 # Chủ xe đã đồng ý gia hạn
    REJECTED = "REJECTED"                 # Chủ xe từ chối gia hạn


class RentalType(str, Enum):
    SELF_DRIVE = "SELF_DRIVE"             # Tự lái
    WITH_DRIVER = "WITH_DRIVER"           # Có tài xế


class ChauffeurPackage(str, Enum):
    """Các gói dịch vụ thuê xe có tài xế (Giai đoạn 3)."""

    NONE = "NONE"                         # Áp dụng cho xe tự lái
    CITY_HOURLY = "CITY_HOURLY"           # Nội thành tính theo giờ
    CITY_DAILY = "CITY_DAILY"             # Nội thành trọn gói theo ngày
    INTERCITY_KM = "INTERCITY_KM"         # Liên tỉnh tính theo quãng đường (km)
    INTERCITY_TRIP = "INTERCITY_TRIP"     # Liên tỉnh trọn gói theo chuyến


class IncidentType(str, Enum):
    """Phân loại sự cố & tranh chấp trong chuyến đi."""

    ACCIDENT = "ACCIDENT"                 # Va chạm / hư hỏng thân vỏ
    TRAFFIC_FINE = "TRAFFIC_FINE"         # Vi phạm giao thông / phạt nguội
    VEHICLE_BREAKDOWN = "VEHICLE_BREAKDOWN"  # Trục trặc kỹ thuật trên đường
    BILLING_DISPUTE = "BILLING_DISPUTE"   # Khiếu nại chi phí / tiền cọc
    OTHER = "OTHER"                       # Vấn đề phát sinh khác


class IncidentStatus(str, Enum):
    """Trạng thái xử lý hồ sơ sự cố & tranh chấp."""

    OPEN = "OPEN"                         # Mới gửi — chờ tiếp nhận
    UNDER_REVIEW = "UNDER_REVIEW"         # Ban quản trị đang xác minh
    RESOLVED = "RESOLVED"                 # Đã có quyết định phân xử
    CLOSED = "CLOSED"                     # Đã đóng hồ sơ


class PricingMode(str, Enum):
    DAILY = "DAILY"                       # Thuê theo ngày
    MONTHLY = "MONTHLY"                   # Thuê theo tháng


class ContractStatus(str, Enum):
    REQUESTED = "REQUESTED"                     # Chờ chủ xe duyệt
    AWAITING_DEPOSIT = "AWAITING_DEPOSIT"       # Chờ khách chuyển tiền cọc
    DEPOSIT_SUBMITTED = "DEPOSIT_SUBMITTED"     # Đã gửi biên lai cọc, chờ chủ xe xác nhận
    CONFIRMED = "CONFIRMED"                     # Đã xác nhận cọc, giữ lịch chờ giao xe
    PENDING_HANDOVER = "PENDING_HANDOVER"       # Đã giữ lịch chờ giao xe (tương thích dữ liệu cũ)
    NEGOTIATING_CANCEL = "NEGOTIATING_CANCEL"   # Đang thương lượng hủy chuyến
    ACTIVE = "ACTIVE"                           # Đang trong chuyến đi
    COMPLETED = "COMPLETED"                     # Đã trả xe & tất toán xong
    CANCELLED = "CANCELLED"                     # Đã hủy chuyến
    EXPIRED = "EXPIRED"                         # Hết thời hạn giữ đơn
    REJECTED = "REJECTED"                       # Chủ xe từ chối nhận chuyến


# ==============================================================================
# BẢNG TỪ ĐIỂN VIỆT HÓA DỄ HIỂU (Dùng cho thông báo, lịch sử và thông điệp lỗi)
# ==============================================================================

VEHICLE_STATUS_VI = {
    VehicleStatus.AVAILABLE.value: "Sẵn sàng đón khách",
    VehicleStatus.RENTED.value: "Đang cho thuê",
    VehicleStatus.MAINTENANCE.value: "Đang bảo dưỡng",
}

LISTING_STATUS_VI = {
    ListingStatus.DRAFT.value: "Bản nháp",
    ListingStatus.PENDING_REVIEW.value: "Chờ duyệt đăng xe",
    ListingStatus.APPROVED.value: "Đang mở nhận khách",
    ListingStatus.REJECTED.value: "Cần bổ sung thông tin",
    ListingStatus.PAUSED.value: "Tạm ngừng nhận khách",
}

LICENSE_STATUS_VI = {
    LicenseVerificationStatus.UNSUBMITTED.value: "Chưa gửi ảnh bằng lái",
    LicenseVerificationStatus.PENDING.value: "Đang chờ duyệt bằng lái",
    LicenseVerificationStatus.VERIFIED.value: "Đã xác thực bằng lái",
    LicenseVerificationStatus.REJECTED.value: "Hồ sơ bằng lái cần gửi lại",
}

CONTRACT_STATUS_VI = {
    ContractStatus.REQUESTED.value: "Chờ chủ xe duyệt",
    ContractStatus.AWAITING_DEPOSIT.value: "Chờ chuyển tiền cọc",
    ContractStatus.DEPOSIT_SUBMITTED.value: "Chờ xác nhận tiền cọc",
    ContractStatus.CONFIRMED.value: "Đã giữ lịch — chờ nhận xe",
    ContractStatus.PENDING_HANDOVER.value: "Đã giữ lịch — chờ nhận xe",
    ContractStatus.NEGOTIATING_CANCEL.value: "Đang thương lượng hủy chuyến",
    ContractStatus.ACTIVE.value: "Đang trong chuyến đi",
    ContractStatus.COMPLETED.value: "Đã hoàn thành chuyến",
    ContractStatus.CANCELLED.value: "Đã hủy chuyến",
    ContractStatus.EXPIRED.value: "Quá thời hạn thanh toán/duyệt",
    ContractStatus.REJECTED.value: "Chủ xe từ chối chuyến",
}

CHAUFFEUR_PACKAGE_VI = {
    ChauffeurPackage.NONE.value: "Tự lái",
    ChauffeurPackage.CITY_HOURLY.value: "Nội thành tính theo giờ",
    ChauffeurPackage.CITY_DAILY.value: "Nội thành trọn gói ngày",
    ChauffeurPackage.INTERCITY_KM.value: "Liên tỉnh tính theo km",
    ChauffeurPackage.INTERCITY_TRIP.value: "Liên tỉnh trọn gói chuyến",
}

INCIDENT_TYPE_VI = {
    IncidentType.ACCIDENT.value: "Va chạm / trầy xước xe",
    IncidentType.TRAFFIC_FINE.value: "Vi phạm giao thông / phạt nguội",
    IncidentType.VEHICLE_BREAKDOWN.value: "Xe gặp sự cố kỹ thuật",
    IncidentType.BILLING_DISPUTE.value: "Khiếu nại chi phí / tiền cọc",
    IncidentType.OTHER.value: "Vấn đề phát sinh khác",
}

INCIDENT_STATUS_VI = {
    IncidentStatus.OPEN.value: "Mới gửi báo cáo",
    IncidentStatus.UNDER_REVIEW.value: "Đang xác minh",
    IncidentStatus.RESOLVED.value: "Đã có kết quả phân xử",
    IncidentStatus.CLOSED.value: "Đã đóng hồ sơ",
}

ROLE_VI = {
    "CUSTOMER": "Khách thuê",
    "DRIVER": "Chủ xe / Tài xế",
    "OWNER": "Chủ xe",
    "ADMIN": "Quản trị viên",
    "SYSTEM": "Hệ thống tự động",
}
