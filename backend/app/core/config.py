import hashlib
import hmac
import os
from pathlib import Path
import secrets
from typing import Dict, Tuple

# Tự động nạp file .env nếu có (hỗ trợ python-dotenv hoặc fallback thuần Python)
_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_PROJECT_ROOT = _BACKEND_ROOT.parent


def _load_env_files() -> None:
    try:
        from dotenv import load_dotenv

        for candidate in (_PROJECT_ROOT / ".env", _BACKEND_ROOT / ".env"):
            if candidate.exists():
                load_dotenv(dotenv_path=candidate, override=False)
    except ImportError:
        for candidate in (_PROJECT_ROOT / ".env", _BACKEND_ROOT / ".env"):
            if not candidate.exists():
                continue
            for raw_line in candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_env_files()

ADMIN_USERNAME: str = os.environ.get("ADMIN_USERNAME", "").strip()
ADMIN_PASSWORD: str = os.environ.get("ADMIN_PASSWORD", "").strip()
ADMIN_FULL_NAME: str = os.environ.get(
    "ADMIN_FULL_NAME", "Quản trị viên (Nhà Xe Chí Tường)"
).strip()

PBKDF2_PREFIX = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 260_000


def hash_password(password: str) -> str:
    """Hash mật khẩu bằng PBKDF2-HMAC-SHA256 kèm salt ngẫu nhiên."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"{PBKDF2_PREFIX}${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """
    Kiểm tra mật khẩu:
    - Hỗ trợ chuẩn mới PBKDF2-HMAC-SHA256 có salt.
    - Tương thích ngược với SHA-256 cũ trên DB đang chạy để không làm gián đoạn tài khoản hiện hữu.
    """
    if not stored_hash:
        return False
    if stored_hash.startswith(f"{PBKDF2_PREFIX}$"):
        try:
            _, iter_str, salt, hex_digest = stored_hash.split("$", 3)
            dk = hashlib.pbkdf2_hmac(
                "sha256",
                plain_password.encode("utf-8"),
                salt.encode("utf-8"),
                int(iter_str),
            )
            return hmac.compare_digest(dk.hex(), hex_digest)
        except Exception:
            return False
    legacy_digest = hashlib.sha256(plain_password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy_digest, stored_hash)


# Giá trị mặc định cho bảng cấu hình chính sách (policy_configs) — tham khảo Mioto, có thể sửa qua DB/API
DEFAULT_POLICY_CONFIGS: Dict[str, Tuple[float, str]] = {
    "deposit_rate": (0.30, "Tỷ lệ đặt cọc giữ chỗ mặc định (30% tổng tiền đơn)"),
    "platform_service_fee_rate": (0.05, "Tỷ lệ phí dịch vụ sàn tính trên giá thuê cơ bản (5%)"),
    "weekend_surcharge_rate": (0.10, "Tỷ lệ phụ thu cuối tuần Thứ 7/CN khi chủ xe chưa đặt giá riêng (10%)"),
    "holiday_surcharge_rate": (0.25, "Tỷ lệ phụ thu ngày lễ lớn khi chủ xe chưa đặt giá riêng (25%)"),
    "odd_hour_full_day_threshold": (5.0, "Số giờ lẻ vượt quá ngưỡng này được làm tròn thành 1 ngày thuê"),
    "weekly_discount_min_days": (7.0, "Số ngày thuê tối thiểu để hưởng chiết khấu tuần"),
    "weekly_discount_rate": (0.05, "Tỷ lệ giảm giá thuê theo tuần (5%)"),
    "monthly_discount_min_days": (30.0, "Số ngày thuê tối thiểu để hưởng chiết khấu tháng"),
    "monthly_discount_rate": (0.15, "Tỷ lệ giảm giá thuê theo tháng khi chọn gói ngày (15%)"),
    "request_approval_timeout_minutes": (120.0, "Thời hạn chờ chủ xe duyệt đơn REQUESTED (phút)"),
    "deposit_payment_timeout_minutes": (60.0, "Thời hạn chờ khách chuyển khoản cọc AWAITING_DEPOSIT (phút)"),
    "free_cancel_grace_hours": (1.0, "Số giờ ân hạn sau khi đặt được hủy miễn phí hoàn 100% cọc"),
    "partial_refund_min_days": (2.0, "Số ngày tối thiểu trước giờ nhận xe để được hoàn một phần cọc"),
    "partial_refund_rate": (0.70, "Tỷ lệ hoàn cọc khi khách hủy trước M ngày (70%)"),
    "owner_cancel_penalty_points": (10.0, "Điểm phạt ghi nhận cho chủ xe khi tự ý hủy đơn đã CONFIRMED"),
    "overtime_full_day_threshold_hours": (5.0, "Số giờ trả xe trễ vượt ngưỡng này sẽ tính tròn thêm 1 ngày thuê"),
    "early_return_unused_fee_rate": (0.20, "Tỷ lệ phí giữ lịch trên phần ngày chưa sử dụng khi trả xe sớm (20%)"),
    "fuel_fee_per_10_percent": (150000.0, "Đơn giá bù nhiên liệu thiếu cho mỗi 10% bình xăng/pin (VNĐ)"),
    "review_window_days": (14.0, "Số ngày tối đa sau khi hoàn tất chuyến đi được phép gửi đánh giá 2 chiều"),
    "pickup_return_reminder_hours": (3.0, "Số giờ trước lúc nhận/trả xe hệ thống gửi thông báo nhắc lịch"),
}

# Danh sách ngày lễ cố định theo dương lịch (MM-DD) để tính giá ngày lễ mặc định
FIXED_HOLIDAYS_MMDD = {
    "01-01",  # Tết Dương lịch
    "04-30",  # Ngày Giải phóng miền Nam
    "05-01",  # Quốc tế Lao động
    "09-02",  # Quốc khánh
    "09-03",  # Nghỉ lễ Quốc khánh
}
