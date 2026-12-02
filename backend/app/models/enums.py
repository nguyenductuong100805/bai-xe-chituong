from enum import Enum


class VehicleStatus(str, Enum):
    AVAILABLE = "AVAILABLE"               # Rảnh
    RENTED = "RENTED"                     # Đang thuê
    MAINTENANCE = "MAINTENANCE"           # Bảo trì


class ListingStatus(str, Enum):
    """Trạng thái duyệt đăng tin & hiển thị xe trên sàn (tách biệt với trạng thái vận hành VehicleStatus)."""

    DRAFT = "DRAFT"                       # Bản nháp chủ xe đang soạn
    PENDING_REVIEW = "PENDING_REVIEW"     # Chờ Admin kiểm duyệt hồ sơ xe
    APPROVED = "APPROVED"                 # Đã duyệt — được hiển thị tìm kiếm
    REJECTED = "REJECTED"                 # Bị từ chối (kèm lý do)
    PAUSED = "PAUSED"                     # Chủ xe tạm ẩn không nhận khách mới


class LicenseVerificationStatus(str, Enum):
    """Trạng thái xác thực Giấy phép lái xe (GPLX) của khách thuê xe tự lái."""

    UNSUBMITTED = "UNSUBMITTED"           # Chưa gửi hồ sơ GPLX
    PENDING = "PENDING"                   # Chờ Admin duyệt
    VERIFIED = "VERIFIED"                 # Đã xác thực hợp lệ
    REJECTED = "REJECTED"                 # Bị từ chối (kèm lý do)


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


class PricingMode(str, Enum):
    DAILY = "DAILY"                       # Thuê theo ngày
    MONTHLY = "MONTHLY"                   # Thuê theo tháng


class ContractStatus(str, Enum):
    REQUESTED = "REQUESTED"                     # Chờ chủ xe duyệt (khi xe tắt Đặt xe nhanh)
    AWAITING_DEPOSIT = "AWAITING_DEPOSIT"       # Chờ khách chuyển khoản cọc (có hạn chót)
    DEPOSIT_SUBMITTED = "DEPOSIT_SUBMITTED"     # Khách đã gửi bill cọc, chờ chủ xe xác nhận
    CONFIRMED = "CONFIRMED"                     # Đã xác nhận cọc, giữ lịch cứng, chờ giao xe
    PENDING_HANDOVER = "PENDING_HANDOVER"       # Trạng thái tương thích ngược dữ liệu cũ (~ CONFIRMED)
    NEGOTIATING_CANCEL = "NEGOTIATING_CANCEL"   # Đang thương lượng hủy cuốc
    ACTIVE = "ACTIVE"                           # Đã giao xe, đồng hồ đang chạy
    COMPLETED = "COMPLETED"                     # Đã nghiệm thu trả xe & quyết toán xong
    CANCELLED = "CANCELLED"                     # Đã hủy
    EXPIRED = "EXPIRED"                         # Quá hạn duyệt / quá hạn cọc tự động hết hiệu lực
    REJECTED = "REJECTED"                       # Chủ xe từ chối đơn hoặc từ chối bill cọc
