from dataclasses import asdict, dataclass
from datetime import datetime, time
from typing import Dict, Optional

from app.core.config import DEFAULT_POLICY_CONFIGS
from app.models.entities import RentalContract
from app.models.enums import ContractStatus


@dataclass
class RefundQuote:
    cancelled_by: str
    policy_tier: str
    paid_deposit: float
    refund_rate: float
    refund_amount: float
    retained_amount: float
    owner_penalty_points: int
    hours_since_booking: float
    hours_before_pickup: float
    explanation: str

    def to_dict(self) -> dict:
        return asdict(self)


def _paid_deposit_of(booking: RentalContract) -> float:
    """
    Xác định số tiền cọc thực tế cần xét hoàn:
    - Nếu đơn đang REQUESTED hoặc AWAITING_DEPOSIT mà chưa nộp/chưa xác nhận cọc -> khách chưa đóng tiền (0đ).
    - Nếu đã gửi bill cọc / đã CONFIRMED / đang thương lượng hủy -> tính trên `booking.deposit_amount`.
    """
    if booking.status == ContractStatus.REQUESTED:
        return 0.0
    if (
        booking.status == ContractStatus.AWAITING_DEPOSIT
        and not booking.deposit_confirmed
        and not booking.deposit_proof_image_url
    ):
        return 0.0
    return float(booking.deposit_amount or 0.0)


def compute_refund(
    booking: RentalContract,
    cancelled_by: str,
    at: Optional[datetime] = None,
    policies: Optional[Dict[str, float]] = None,
) -> RefundQuote:
    """
    Tính tiền hoàn cọc và điểm phạt theo chính sách hủy nhiều mốc thời gian (Giai đoạn 1.4):
    - Khách hủy trong N giờ đầu sau khi đặt (và trước giờ nhận xe): hoàn 100% cọc.
    - Khách hủy trước giờ nhận xe >= M ngày: hoàn P% cọc (mặc định 70%).
    - Khách hủy sát giờ (< M ngày trước giờ nhận xe): mất 100% cọc (hoàn 0%).
    - Chủ xe hủy đơn đã CONFIRMED: hoàn 100% cọc cho khách + ghi điểm phạt uy tín cho chủ xe.
    """
    pol = {k: v for k, (v, _) in DEFAULT_POLICY_CONFIGS.items()}
    if policies:
        pol.update(policies)

    eval_at = at or datetime.now()
    actor = (cancelled_by or "CUSTOMER").strip().upper()
    if actor == "DRIVER":
        actor_norm = "OWNER"
    else:
        actor_norm = actor

    booked_at = booking.created_at or eval_at
    pickup_dt = booking.start_datetime or datetime.combine(booking.start_date, time(8, 0))

    hours_since_booking = round((eval_at - booked_at).total_seconds() / 3600.0, 2)
    hours_before_pickup = round((pickup_dt - eval_at).total_seconds() / 3600.0, 2)
    paid_deposit = _paid_deposit_of(booking)

    # Trường hợp đơn chưa phát sinh tiền cọc (REQUESTED / AWAITING_DEPOSIT chưa chuyển khoản)
    if paid_deposit <= 0:
        penalty = 0
        if actor_norm == "OWNER" and booking.status in (
            ContractStatus.CONFIRMED,
            ContractStatus.PENDING_HANDOVER,
        ):
            penalty = int(pol.get("owner_cancel_penalty_points", 10.0))
        return RefundQuote(
            cancelled_by=actor,
            policy_tier="NO_DEPOSIT_COLLECTED",
            paid_deposit=0.0,
            refund_rate=1.0,
            refund_amount=0.0,
            retained_amount=0.0,
            owner_penalty_points=penalty,
            hours_since_booking=hours_since_booking,
            hours_before_pickup=hours_before_pickup,
            explanation="Đơn chưa thu tiền cọc — hủy miễn phí (0đ).",
        )

    # 1. Chủ xe / Tài xế hủy đơn
    if actor_norm == "OWNER":
        is_confirmed = booking.status in (
            ContractStatus.CONFIRMED,
            ContractStatus.PENDING_HANDOVER,
            ContractStatus.NEGOTIATING_CANCEL,
        ) or bool(booking.deposit_confirmed)
        penalty = int(pol.get("owner_cancel_penalty_points", 10.0)) if is_confirmed else 0
        return RefundQuote(
            cancelled_by=actor,
            policy_tier="OWNER_CANCEL_CONFIRMED" if is_confirmed else "OWNER_CANCEL_PRE_CONFIRM",
            paid_deposit=paid_deposit,
            refund_rate=1.0,
            refund_amount=paid_deposit,
            retained_amount=0.0,
            owner_penalty_points=penalty,
            hours_since_booking=hours_since_booking,
            hours_before_pickup=hours_before_pickup,
            explanation=(
                f"Chủ xe hủy đơn đã xác nhận: hoàn 100% cọc ({int(paid_deposit):,}đ) cho khách "
                f"và ghi {penalty} điểm phạt cho chủ xe."
                if is_confirmed
                else f"Chủ xe hủy đơn trước khi xác nhận: hoàn 100% tiền cọc ({int(paid_deposit):,}đ) cho khách."
            ),
        )

    # 2. Admin can thiệp hủy
    if actor_norm == "ADMIN":
        return RefundQuote(
            cancelled_by=actor,
            policy_tier="ADMIN_CANCEL_FULL_REFUND",
            paid_deposit=paid_deposit,
            refund_rate=1.0,
            refund_amount=paid_deposit,
            retained_amount=0.0,
            owner_penalty_points=0,
            hours_since_booking=hours_since_pickup_safe(hours_since_booking),
            hours_before_pickup=hours_before_pickup,
            explanation=f"Admin hủy đơn trên hệ thống: hoàn 100% tiền cọc ({int(paid_deposit):,}đ).",
        )

    # 3. Khách hàng hủy theo mốc thời gian cấu hình
    grace_hours = pol.get("free_cancel_grace_hours", 1.0)
    min_days = pol.get("partial_refund_min_days", 2.0)
    partial_rate = pol.get("partial_refund_rate", 0.70)

    if hours_since_booking <= grace_hours and hours_before_pickup > 0:
        return RefundQuote(
            cancelled_by="CUSTOMER",
            policy_tier="GRACE_PERIOD_100",
            paid_deposit=paid_deposit,
            refund_rate=1.0,
            refund_amount=paid_deposit,
            retained_amount=0.0,
            owner_penalty_points=0,
            hours_since_booking=hours_since_booking,
            hours_before_pickup=hours_before_pickup,
            explanation=(
                f"Khách hủy trong {grace_hours:g} giờ đầu sau khi đặt: được hoàn 100% cọc ({int(paid_deposit):,}đ)."
            ),
        )

    if hours_before_pickup >= (min_days * 24.0):
        refund_amt = float(round(paid_deposit * partial_rate))
        retained = float(max(0.0, paid_deposit - refund_amt))
        return RefundQuote(
            cancelled_by="CUSTOMER",
            policy_tier="EARLY_CANCEL_PARTIAL",
            paid_deposit=paid_deposit,
            refund_rate=partial_rate,
            refund_amount=refund_amt,
            retained_amount=retained,
            owner_penalty_points=0,
            hours_since_booking=hours_since_booking,
            hours_before_pickup=hours_before_pickup,
            explanation=(
                f"Khách hủy trước giờ nhận xe ≥ {min_days:g} ngày: hoàn {int(partial_rate * 100)}% cọc "
                f"({int(refund_amt):,}đ), phí hủy giữ lại {int(retained):,}đ."
            ),
        )

    return RefundQuote(
        cancelled_by="CUSTOMER",
        policy_tier="LATE_CANCEL_NO_REFUND",
        paid_deposit=paid_deposit,
        refund_rate=0.0,
        refund_amount=0.0,
        retained_amount=paid_deposit,
        owner_penalty_points=0,
        hours_since_booking=hours_since_booking,
        hours_before_pickup=hours_before_pickup,
        explanation=(
            f"Khách hủy sát giờ nhận xe (< {min_days:g} ngày): không hoàn cọc (mất 100% cọc = {int(paid_deposit):,}đ)."
        ),
    )


def hours_since_pickup_safe(val: float) -> float:
    return val
