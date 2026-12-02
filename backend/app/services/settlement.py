from dataclasses import asdict, dataclass, field
import math
from typing import Dict, List, Optional

from fastapi import HTTPException, status

from app.core.config import DEFAULT_POLICY_CONFIGS
from app.models.entities import RentalContract, Vehicle
from app.models.enums import PricingMode
from app.schemas.schemas import ReturnVehicleRequest
from app.services.pricing import BreakdownLine


@dataclass
class SettlementResult:
    rental_days: int
    extra_days: int
    extra_days_charge: float
    late_hours: int
    overtime_rounded_to_day: bool
    overtime_hour_charge: float
    late_fee_charge: float
    driven_km: int
    allowed_km: int
    extra_km: int
    extra_km_charge: float
    fuel_missing_percent: int
    fuel_fee_charge: float
    cleaning_fee_charge: float
    damage_fee_charge: float
    early_return_unused_days: int
    early_return_fee: float
    adjusted_base_rental_fee: float
    total_extra_fee: float
    total_amount: float
    deposit_amount: float
    amount_due_on_return: float
    additional_payment_required: float
    excess_deposit_refund: float
    breakdown_lines: List[BreakdownLine] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def compute_settlement(
    contract: RentalContract,
    vehicle: Vehicle,
    payload: ReturnVehicleRequest,
    policies: Optional[Dict[str, float]] = None,
) -> SettlementResult:
    """
    Bộ công thức quyết toán trả xe thống nhất (Giai đoạn 1.5):
    - Quá giờ: tính theo giờ; nếu vượt ngưỡng `overtime_full_day_threshold_hours` thì tính tròn +1 ngày.
    - Vượt km: `max(0, return_odo - handover_odo - daily_km_limit * km_days) * extra_km_fee`.
    - Xăng thiếu: làm tròn mỗi 10% × đơn giá cấu hình (`fuel_fee_per_10_percent`).
    - Phí vệ sinh/khử mùi & hư hỏng.
    - Trả sớm (gói ngày): số ngày thực tế + `early_return_unused_fee_rate` (20%) × số ngày chưa dùng.
    - Trả về số tiền khách cần trả thêm (`additional_payment_required`) hoặc cọc dư hoàn lại (`excess_deposit_refund`) kèm breakdown.
    """
    if payload.return_odometer < contract.handover_odometer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Số km khi trả xe (ODO trả) không thể nhỏ hơn số km lúc bàn giao (ODO giao).",
        )
    if payload.actual_return_date < contract.start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ngày trả xe thực tế không thể trước ngày bắt đầu hợp đồng.",
        )

    pol = {k: v for k, (v, _) in DEFAULT_POLICY_CONFIGS.items()}
    if policies:
        pol.update(policies)

    planned_days = max(1, (contract.expected_end_date - contract.start_date).days + 1)
    actual_days = max(1, (payload.actual_return_date - contract.start_date).days + 1)

    # 1. Tính quá ngày & quá giờ (quá ngưỡng -> tròn thêm 1 ngày)
    extra_days = max(0, (payload.actual_return_date - contract.expected_end_date).days)
    extra_days_charge = float(extra_days * vehicle.daily_rate)

    overtime_threshold = pol.get("overtime_full_day_threshold_hours", 5.0)
    late_hours = int(payload.late_hours or 0)
    overtime_rounded_to_day = False
    if late_hours <= 0:
        overtime_hour_charge = 0.0
    elif late_hours > overtime_threshold:
        overtime_rounded_to_day = True
        overtime_hour_charge = float(vehicle.daily_rate)
    else:
        raw_hour_charge = float(late_hours * vehicle.late_hour_fee)
        if raw_hour_charge >= vehicle.daily_rate:
            overtime_rounded_to_day = True
            overtime_hour_charge = float(vehicle.daily_rate)
        else:
            overtime_hour_charge = raw_hour_charge

    late_fee_charge = extra_days_charge + overtime_hour_charge

    # 2. Định mức km & phụ phí vượt km
    driven_km = int(payload.return_odometer - contract.handover_odometer)
    if payload.actual_return_date < contract.expected_end_date:
        km_allowance_days = actual_days
    else:
        km_allowance_days = max(planned_days, actual_days) + (1 if overtime_rounded_to_day else 0)

    allowed_km = int(km_allowance_days * vehicle.daily_km_limit)
    extra_km = max(0, driven_km - allowed_km)
    extra_km_charge = float(extra_km * vehicle.extra_km_fee)

    # 3. Nhiên liệu thiếu
    fuel_diff = max(0, int(contract.handover_fuel_percent - payload.return_fuel_percent))
    fuel_unit_fee = pol.get("fuel_fee_per_10_percent", 150000.0)
    fuel_fee_charge = float(math.ceil(fuel_diff / 10.0) * fuel_unit_fee) if fuel_diff > 0 else 0.0

    # 4. Vệ sinh/khử mùi & hư hỏng
    cleaning_fee_charge = float(payload.cleaning_fee or 0.0)
    damage_fee_charge = float(payload.damage_fee or 0.0)

    # 5. Điều chỉnh trả xe sớm (nếu trả trước ngày dự kiến ở gói thuê theo ngày)
    early_unused_days = 0
    early_return_fee = 0.0
    early_rate = pol.get("early_return_unused_fee_rate", 0.20)
    if (
        payload.actual_return_date < contract.expected_end_date
        and contract.pricing_mode == PricingMode.DAILY
    ):
        early_unused_days = (contract.expected_end_date - payload.actual_return_date).days
        actual_base = float(actual_days * vehicle.daily_rate)
        early_return_fee = float(round(early_unused_days * vehicle.daily_rate * early_rate))
        adjusted_base = actual_base + early_return_fee
    else:
        adjusted_base = float(contract.base_rental_fee)

    total_extra_fee = float(
        extra_km_charge
        + late_fee_charge
        + fuel_fee_charge
        + cleaning_fee_charge
        + damage_fee_charge
    )

    duration_disc = float(getattr(contract, "duration_discount", 0.0) or 0.0)
    service_fee = float(getattr(contract, "platform_service_fee", 0.0) or 0.0)

    base_subtotal = (
        adjusted_base
        - duration_disc
        + float(contract.driver_fee or 0.0)
        + float(contract.insurance_fee or 0.0)
        + service_fee
        + float(contract.delivery_fee or 0.0)
        - float(contract.discount_amount or 0.0)
    )
    total_amount = float(max(0.0, round(base_subtotal + total_extra_fee)))
    deposit_amount = float(contract.deposit_amount or 0.0)
    amount_due_on_return = float(round(total_amount - deposit_amount))

    if amount_due_on_return >= 0:
        additional_payment_required = amount_due_on_return
        excess_deposit_refund = 0.0
    else:
        additional_payment_required = 0.0
        excess_deposit_refund = abs(amount_due_on_return)

    # Breakdown chi tiết từng dòng
    lines: List[BreakdownLine] = []
    if early_unused_days > 0:
        lines.append(
            BreakdownLine(
                code="EARLY_RETURN_BASE",
                label=(
                    f"Tiền thuê thực tế ({actual_days} ngày) + phí giữ lịch {int(early_rate * 100)}% "
                    f"của {early_unused_days} ngày trả sớm"
                ),
                amount=adjusted_base,
                kind="CHARGE",
            )
        )
    else:
        lines.append(
            BreakdownLine(
                code="CONTRACT_BASE",
                label="Tiền thuê xe theo hợp đồng",
                amount=adjusted_base,
                kind="CHARGE",
            )
        )

    if duration_disc > 0:
        lines.append(
            BreakdownLine(
                code="DURATION_DISCOUNT",
                label="Chiết khấu thuê dài ngày",
                amount=duration_disc,
                kind="DISCOUNT",
            )
        )
    if contract.driver_fee > 0:
        lines.append(
            BreakdownLine(code="DRIVER_FEE", label="Phí tài xế", amount=contract.driver_fee, kind="CHARGE")
        )
    if contract.insurance_fee > 0:
        lines.append(
            BreakdownLine(
                code="INSURANCE_FEE",
                label="Bảo hiểm chuyến đi",
                amount=contract.insurance_fee,
                kind="CHARGE",
            )
        )
    if service_fee > 0:
        lines.append(
            BreakdownLine(
                code="PLATFORM_SERVICE_FEE",
                label="Phí dịch vụ sàn",
                amount=service_fee,
                kind="CHARGE",
            )
        )
    if contract.delivery_fee > 0:
        lines.append(
            BreakdownLine(
                code="DELIVERY_FEE",
                label="Phí giao xe tận nơi",
                amount=contract.delivery_fee,
                kind="CHARGE",
            )
        )
    if contract.discount_amount > 0:
        lines.append(
            BreakdownLine(
                code="PROMO_DISCOUNT",
                label=f"Mã giảm giá ({contract.promo_code or 'PROMO'})",
                amount=contract.discount_amount,
                kind="DISCOUNT",
            )
        )
    if extra_days_charge > 0:
        lines.append(
            BreakdownLine(
                code="EXTRA_DAYS",
                label=f"Quá hạn ngày trả ({extra_days} ngày)",
                amount=extra_days_charge,
                kind="CHARGE",
            )
        )
    if overtime_hour_charge > 0:
        overtime_label = (
            f"Quá giờ ({late_hours}h > {overtime_threshold:g}h → tính tròn +1 ngày)"
            if overtime_rounded_to_day
            else f"Phụ phí quá giờ ({late_hours} giờ)"
        )
        lines.append(
            BreakdownLine(code="OVERTIME_FEE", label=overtime_label, amount=overtime_hour_charge, kind="CHARGE")
        )
    if extra_km_charge > 0:
        lines.append(
            BreakdownLine(
                code="EXTRA_KM_FEE",
                label=f"Phí vượt định mức km ({extra_km} km × {int(vehicle.extra_km_fee):,}đ)",
                amount=extra_km_charge,
                kind="CHARGE",
            )
        )
    if fuel_fee_charge > 0:
        lines.append(
            BreakdownLine(
                code="FUEL_FEE",
                label=f"Phí bù nhiên liệu thiếu ({fuel_diff}%)",
                amount=fuel_fee_charge,
                kind="CHARGE",
            )
        )
    if cleaning_fee_charge > 0:
        lines.append(
            BreakdownLine(
                code="CLEANING_FEE",
                label="Phí vệ sinh / khử mùi",
                amount=cleaning_fee_charge,
                kind="CHARGE",
            )
        )
    if damage_fee_charge > 0:
        lines.append(
            BreakdownLine(
                code="DAMAGE_FEE",
                label="Phí bồi thường hư hỏng",
                amount=damage_fee_charge,
                kind="CHARGE",
            )
        )

    lines.append(
        BreakdownLine(code="FINAL_TOTAL", label="Tổng quyết toán hợp đồng", amount=total_amount, kind="SUMMARY")
    )
    lines.append(
        BreakdownLine(code="DEPOSIT_PAID", label="Đã đặt cọc trước", amount=deposit_amount, kind="SUMMARY")
    )
    if excess_deposit_refund > 0:
        lines.append(
            BreakdownLine(
                code="REFUND_TO_CUSTOMER",
                label="Số tiền cọc dư hoàn lại cho khách",
                amount=excess_deposit_refund,
                kind="SUMMARY",
            )
        )
    else:
        lines.append(
            BreakdownLine(
                code="AMOUNT_DUE",
                label="Số tiền khách cần thanh toán thêm",
                amount=additional_payment_required,
                kind="SUMMARY",
            )
        )

    display_days = actual_days if early_unused_days > 0 else km_allowance_days
    return SettlementResult(
        rental_days=display_days,
        extra_days=extra_days,
        extra_days_charge=extra_days_charge,
        late_hours=late_hours,
        overtime_rounded_to_day=overtime_rounded_to_day,
        overtime_hour_charge=overtime_hour_charge,
        late_fee_charge=late_fee_charge,
        driven_km=driven_km,
        allowed_km=allowed_km,
        extra_km=extra_km,
        extra_km_charge=extra_km_charge,
        fuel_missing_percent=fuel_diff,
        fuel_fee_charge=fuel_fee_charge,
        cleaning_fee_charge=cleaning_fee_charge,
        damage_fee_charge=damage_fee_charge,
        early_return_unused_days=early_unused_days,
        early_return_fee=early_return_fee,
        adjusted_base_rental_fee=adjusted_base,
        total_extra_fee=total_extra_fee,
        total_amount=total_amount,
        deposit_amount=deposit_amount,
        amount_due_on_return=amount_due_on_return,
        additional_payment_required=additional_payment_required,
        excess_deposit_refund=excess_deposit_refund,
        breakdown_lines=lines,
    )
