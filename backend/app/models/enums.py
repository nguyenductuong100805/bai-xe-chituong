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
    PENDING_HANDOVER = "PENDING_HANDOVER"       # Đã đặt & cọc / Chờ nhận xe
    NEGOTIATING_CANCEL = "NEGOTIATING_CANCEL"   # Đang thương lượng hủy cuốc
    ACTIVE = "ACTIVE"                           # Đang chạy (đã nhận xe, đếm giờ)
    COMPLETED = "COMPLETED"                     # Đã trả xe & Quyết toán
    CANCELLED = "CANCELLED"                     # Đã hủy
