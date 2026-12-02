from enum import Enum


class VehicleStatus(str, Enum):
    AVAILABLE = "AVAILABLE"               # Rảnh
    RENTED = "RENTED"                     # Đang thuê
    MAINTENANCE = "MAINTENANCE"           # Bảo trì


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
