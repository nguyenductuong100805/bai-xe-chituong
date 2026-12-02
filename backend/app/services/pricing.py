from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
import math
from typing import Dict, List, Optional

from fastapi import HTTPException, status

from app.core.config import DEFAULT_POLICY_CONFIGS, FIXED_HOLIDAYS_MMDD
from app.models.entities import CarCalendar, PromoCode, Vehicle
from app.models.enums import ChauffeurPackage, PricingMode, RentalType


@dataclass
class QuoteOptions:
    rental_type: RentalType = RentalType.SELF_DRIVE
    pricing_mode: PricingMode = PricingMode.DAILY
    chauffeur_package: ChauffeurPackage = ChauffeurPackage.NONE
    estimated_trip_km: int = 0
    overnight_nights: int = 0
    include_insurance: bool = True
    delivery_distance_km: int = 0
    promo_code: Optional[str] = None


@dataclass
class DailyPriceItem:
    date: str
    day_type: str  # WEEKDAY | WEEKEND | HOLIDAY | CUSTOM
    rate: float


@dataclass
class BreakdownLine:
    code: str
    label: str
    amount: float
    kind: str = "CHARGE"  # CHARGE | DISCOUNT | SUMMARY


@dataclass
class QuoteResult:
    total_hours: float
    billable_days: int
    odd_hours: float
    rounded_odd_hours_to_day: bool
    odd_hour_fee: float
    base_rental_fee: float
    duration_discount: float
    driver_fee: float
    overnight_fee: float
    chauffeur_package: str
    collateral_required: bool
    insurance_fee: float
    delivery_fee: float
    platform_service_fee: float
    promo_code: Optional[str]
    promo_discount: float
    total_amount: float
    deposit_rate: float
    deposit_amount: float
    remaining_amount_on_pickup: float
    daily_items: List[DailyPriceItem] = field(default_factory=list)
    breakdown_lines: List[BreakdownLine] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def _default_policies() -> Dict[str, float]:
    return {k: v for k, (v, _) in DEFAULT_POLICY_CONFIGS.items()}


def _resolve_single_day_rate(
    car: Vehicle,
    d: date,
    calendar_map: Dict[date, CarCalendar],
    policies: Dict[str, float],
) -> tuple[str, float]:
    cal = calendar_map.get(d)
    if cal and cal.custom_daily_rate is not None and cal.custom_daily_rate > 0:
        return "CUSTOM", float(cal.custom_daily_rate)

    mm_dd = d.strftime("%m-%d")
    if mm_dd in FIXED_HOLIDAYS_MMDD:
        if car.holiday_rate is not None and car.holiday_rate > 0:
            return "HOLIDAY", float(car.holiday_rate)
        surcharge = policies.get("holiday_surcharge_rate", 0.25)
        return "HOLIDAY", round(car.daily_rate * (1.0 + surcharge))

    if d.weekday() in (5, 6):  # Thứ 7, Chủ nhật
        if car.weekend_rate is not None and car.weekend_rate > 0:
            return "WEEKEND", float(car.weekend_rate)
        surcharge = policies.get("weekend_surcharge_rate", 0.10)
        return "WEEKEND", round(car.daily_rate * (1.0 + surcharge))

    return "WEEKDAY", float(car.daily_rate)


def _evaluate_promo(
    promo: Optional[PromoCode],
    promo_code_input: Optional[str],
    subtotal: float,
    now: datetime,
) -> tuple[Optional[str], float]:
    if not promo_code_input or not promo_code_input.strip():
        return None, 0.0

    clean = promo_code_input.strip().upper()
    if not promo or not promo.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã khuyến mãi '{clean}' không tồn tại hoặc đã ngừng áp dụng.",
        )

    if promo.valid_from and now < promo.valid_from:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã khuyến mãi '{clean}' chưa đến thời gian mở áp dụng.",
        )
    if promo.valid_until and now > promo.valid_until:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã khuyến mãi '{clean}' đã hết thời hạn sử dụng.",
        )
    if promo.usage_limit is not None and (promo.used_count or 0) >= promo.usage_limit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã khuyến mãi '{clean}' đã hết lượt sử dụng.",
        )
    if promo.min_order_value and subtotal < promo.min_order_value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Mã '{clean}' yêu cầu giá trị đơn tối thiểu "
                f"{int(promo.min_order_value):,}đ (đơn hiện tại là {int(subtotal):,}đ)."
            ),
        )

    dtype = (promo.discount_type or "PERCENT").upper()
    if dtype == "FIXED":
        discount = float(promo.discount_amount_fixed or 0.0)
    else:
        discount = round(subtotal * (float(promo.discount_percent or 0.0) / 100.0))
        if promo.max_discount_amount and promo.max_discount_amount > 0:
            discount = min(discount, float(promo.max_discount_amount))

    discount = min(subtotal, max(0.0, round(discount)))
    return clean, discount


def compute_quote(
    car: Vehicle,
    start: datetime,
    end: datetime,
    options: Optional[QuoteOptions] = None,
    *,
    policies: Optional[Dict[str, float]] = None,
    calendar_map: Optional[Dict[date, CarCalendar]] = None,
    promo: Optional[PromoCode] = None,
    now: Optional[datetime] = None,
) -> QuoteResult:
    """
    Bộ tính giá thống nhất dùng chung cho API tạm tính (`POST /api/contracts/quote`),
    lúc tạo đơn đặt xe và lúc tính tiền gia hạn chuyến.
    Hỗ trợ đầy đủ xe tự lái & các gói xe có tài xế (nội thành giờ/ngày, liên tỉnh km/chuyến, qua đêm).
    """
    if end <= start:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Thời điểm trả xe phải sau thời điểm nhận xe.",
        )

    opts = options or QuoteOptions(rental_type=car.rental_type)
    pol = _default_policies()
    if policies:
        pol.update(policies)
    cal_map = calendar_map or {}
    eval_now = now or datetime.now()

    total_hours = round((end - start).total_seconds() / 3600.0, 2)
    odd_threshold = pol.get("odd_hour_full_day_threshold", 5.0)

    # Quy tắc tính số ngày & làm tròn giờ lẻ
    if total_hours <= 24.0:
        billable_days = 1
        odd_hours = 0.0
        rounded_to_day = False
        odd_hour_fee = 0.0
    else:
        full_days = int(total_hours // 24)
        rem_hours = round(total_hours - (full_days * 24), 2)
        if rem_hours <= 0:
            billable_days = full_days
            odd_hours = 0.0
            rounded_to_day = False
            odd_hour_fee = 0.0
        elif rem_hours > odd_threshold:
            billable_days = full_days + 1
            odd_hours = rem_hours
            rounded_to_day = True
            odd_hour_fee = 0.0
        else:
            next_day_date = start.date() + timedelta(days=full_days)
            _, next_day_rate = _resolve_single_day_rate(car, next_day_date, cal_map, pol)
            raw_odd_fee = math.ceil(rem_hours) * float(car.late_hour_fee or 100000.0)
            if raw_odd_fee >= next_day_rate:
                billable_days = full_days + 1
                odd_hours = rem_hours
                rounded_to_day = True
                odd_hour_fee = 0.0
            else:
                billable_days = full_days
                odd_hours = rem_hours
                rounded_to_day = False
                odd_hour_fee = float(raw_odd_fee)

    daily_items: List[DailyPriceItem] = []
    breakdown: List[BreakdownLine] = []
    driver_fee = 0.0
    overnight_fee = 0.0
    duration_discount = 0.0

    is_with_driver = opts.rental_type == RentalType.WITH_DRIVER
    effective_pkg = (
        (opts.chauffeur_package if opts.chauffeur_package != ChauffeurPackage.NONE else ChauffeurPackage.CITY_DAILY)
        if is_with_driver
        else ChauffeurPackage.NONE
    )
    collateral_required = False if is_with_driver else (not bool(car.no_collateral))

    # --- Nhánh 1: Gói có tài xế tính riêng (Nội thành theo giờ / Liên tỉnh theo km) ---
    if is_with_driver and effective_pkg == ChauffeurPackage.CITY_HOURLY:
        billed_hours = max(4, math.ceil(total_hours))
        hourly_car_rate = round(float(car.daily_rate) / 10.0)
        hourly_driver_rate = (
            float(car.chauffeur_hourly_rate)
            if (car.chauffeur_hourly_rate and car.chauffeur_hourly_rate > 0)
            else float(pol.get("default_chauffeur_hourly_rate", 150000.0))
        )
        base_rental_fee = float(billed_hours * hourly_car_rate)
        driver_fee = float(billed_hours * hourly_driver_rate)
        breakdown.append(
            BreakdownLine(
                code="CHAUFFEUR_CITY_HOURLY_CAR",
                label=f"Gói xe nội thành theo giờ ({billed_hours} giờ × {int(hourly_car_rate):,}đ)",
                amount=base_rental_fee,
                kind="CHARGE",
            )
        )
        breakdown.append(
            BreakdownLine(
                code="DRIVER_FEE",
                label=f"Phí tài xế phục vụ theo giờ ({billed_hours} giờ × {int(hourly_driver_rate):,}đ)",
                amount=driver_fee,
                kind="CHARGE",
            )
        )

    elif is_with_driver and effective_pkg == ChauffeurPackage.INTERCITY_KM:
        est_km = int(opts.estimated_trip_km or 0)
        if est_km <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Vui lòng nhập quãng đường dự kiến (km) khi chọn gói Liên tỉnh tính theo km.",
            )
        per_km_rate = (
            float(car.chauffeur_intercity_per_km)
            if (car.chauffeur_intercity_per_km and car.chauffeur_intercity_per_km > 0)
            else float(pol.get("default_chauffeur_intercity_per_km", 12000.0))
        )
        daily_driver = float(car.driver_daily_fee) if car.driver_daily_fee > 0 else 500000.0
        base_rental_fee = float(est_km * per_km_rate)
        driver_fee = float(daily_driver * billable_days)
        breakdown.append(
            BreakdownLine(
                code="CHAUFFEUR_INTERCITY_KM",
                label=f"Cước xe liên tỉnh theo quãng đường ({est_km} km × {int(per_km_rate):,}đ/km)",
                amount=base_rental_fee,
                kind="CHARGE",
            )
        )
        breakdown.append(
            BreakdownLine(
                code="DRIVER_FEE",
                label=f"Phí tài xế đường dài ({billable_days} ngày)",
                amount=driver_fee,
                kind="CHARGE",
            )
        )

    # --- Nhánh 2: Thuê theo tháng ---
    elif opts.pricing_mode == PricingMode.MONTHLY:
        months = max(1, math.ceil(billable_days / 30))
        base_rental_fee = float(car.monthly_rate * months)
        breakdown.append(
            BreakdownLine(
                code="BASE_MONTHLY",
                label=f"Giá thuê theo tháng ({months} tháng)",
                amount=base_rental_fee,
                kind="CHARGE",
            )
        )
        if is_with_driver:
            daily_driver = float(car.driver_daily_fee) if car.driver_daily_fee > 0 else 500000.0
            driver_fee = float(daily_driver * billable_days)
            breakdown.append(
                BreakdownLine(
                    code="DRIVER_FEE",
                    label=f"Phí tài xế phục vụ ({billable_days} ngày)",
                    amount=driver_fee,
                    kind="CHARGE",
                )
            )

    # --- Nhánh 3: Thuê theo ngày (Tự lái / Nội thành theo ngày / Liên tỉnh trọn gói chuyến) ---
    else:
        day_sum = 0.0
        for idx in range(billable_days):
            cur_date = start.date() + timedelta(days=idx)
            day_type, day_rate = _resolve_single_day_rate(car, cur_date, cal_map, pol)
            daily_items.append(
                DailyPriceItem(date=cur_date.isoformat(), day_type=day_type, rate=day_rate)
            )
            day_sum += day_rate

        base_rental_fee = float(day_sum + odd_hour_fee)
        breakdown.append(
            BreakdownLine(
                code="BASE_DAILY",
                label=f"Tiền thuê xe theo lịch ({billable_days} ngày)",
                amount=day_sum,
                kind="CHARGE",
            )
        )
        if odd_hour_fee > 0:
            breakdown.append(
                BreakdownLine(
                    code="ODD_HOURS",
                    label=f"Phụ phí giờ lẻ ({math.ceil(odd_hours)} giờ)",
                    amount=odd_hour_fee,
                    kind="CHARGE",
                )
            )

        # Chiết khấu thuê dài ngày (tuần / tháng)
        monthly_min = int(pol.get("monthly_discount_min_days", 30.0))
        weekly_min = int(pol.get("weekly_discount_min_days", 7.0))
        if billable_days >= monthly_min:
            rate = pol.get("monthly_discount_rate", 0.15)
            duration_discount = round(base_rental_fee * rate)
            if duration_discount > 0:
                breakdown.append(
                    BreakdownLine(
                        code="MONTHLY_DISCOUNT",
                        label=f"Giảm giá thuê dài hạn từ {monthly_min} ngày ({int(rate * 100)}%)",
                        amount=duration_discount,
                        kind="DISCOUNT",
                    )
                )
        elif billable_days >= weekly_min:
            rate = pol.get("weekly_discount_rate", 0.05)
            duration_discount = round(base_rental_fee * rate)
            if duration_discount > 0:
                breakdown.append(
                    BreakdownLine(
                        code="WEEKLY_DISCOUNT",
                        label=f"Giảm giá thuê theo tuần từ {weekly_min} ngày ({int(rate * 100)}%)",
                        amount=duration_discount,
                        kind="DISCOUNT",
                    )
                )

        if is_with_driver:
            daily_driver = float(car.driver_daily_fee) if car.driver_daily_fee > 0 else 500000.0
            if effective_pkg == ChauffeurPackage.INTERCITY_TRIP:
                trip_driver_rate = daily_driver + 150000.0
                driver_fee = float(trip_driver_rate * billable_days)
                breakdown.append(
                    BreakdownLine(
                        code="DRIVER_FEE",
                        label=f"Phí tài xế trọn gói liên tỉnh ({billable_days} ngày)",
                        amount=driver_fee,
                        kind="CHARGE",
                    )
                )
            else:
                driver_fee = float(daily_driver * billable_days)
                breakdown.append(
                    BreakdownLine(
                        code="DRIVER_FEE",
                        label=f"Phí tài xế phục vụ ({billable_days} ngày)",
                        amount=driver_fee,
                        kind="CHARGE",
                    )
                )

    # Phụ phí tài xế lưu trú qua đêm (chỉ áp dụng khi thuê có tài xế)
    if is_with_driver and int(opts.overnight_nights or 0) > 0:
        nights = int(opts.overnight_nights)
        per_night_fee = (
            float(car.driver_overnight_fee)
            if (car.driver_overnight_fee and car.driver_overnight_fee > 0)
            else float(pol.get("default_driver_overnight_fee", 350000.0))
        )
        overnight_fee = float(nights * per_night_fee)
        breakdown.append(
            BreakdownLine(
                code="DRIVER_OVERNIGHT",
                label=f"Phụ phí tài xế lưu trú qua đêm ({nights} đêm × {int(per_night_fee):,}đ)",
                amount=overnight_fee,
                kind="CHARGE",
            )
        )

    # Bảo hiểm chuyến đi
    insurance_fee = 0.0
    if opts.include_insurance:
        insurance_fee = float((car.insurance_daily_fee or 0.0) * billable_days)
        if insurance_fee > 0:
            breakdown.append(
                BreakdownLine(
                    code="TRIP_INSURANCE",
                    label=f"Bảo hiểm chuyến đi ({billable_days} ngày)",
                    amount=insurance_fee,
                    kind="CHARGE",
                )
            )

    # Phí giao xe tận nơi
    delivery_fee = 0.0
    dist_km = int(opts.delivery_distance_km or 0)
    if dist_km > 0:
        if not car.delivery_available:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Xe này chỉ hỗ trợ nhận tại bãi, không hỗ trợ giao xe tận nơi.",
            )
        free_km = int(car.delivery_free_km or 0)
        if dist_km > free_km:
            billable_km = dist_km - free_km
            delivery_fee = float(billable_km * (car.delivery_fee_per_km or 0.0))
            breakdown.append(
                BreakdownLine(
                    code="DELIVERY_FEE",
                    label=f"Phí giao xe tận nơi ({dist_km}km, miễn phí {free_km}km đầu)",
                    amount=delivery_fee,
                    kind="CHARGE",
                )
            )
        else:
            breakdown.append(
                BreakdownLine(
                    code="DELIVERY_FREE",
                    label=f"Giao xe tận nơi ({dist_km}km trong bán kính miễn phí {free_km}km)",
                    amount=0.0,
                    kind="CHARGE",
                )
            )

    # Phí dịch vụ sàn
    net_rental = max(0.0, base_rental_fee - duration_discount)
    service_fee_rate = pol.get("platform_service_fee_rate", 0.05)
    platform_service_fee = float(round(net_rental * service_fee_rate))
    if platform_service_fee > 0:
        breakdown.append(
            BreakdownLine(
                code="PLATFORM_SERVICE_FEE",
                label=f"Phí dịch vụ nền tảng ({int(service_fee_rate * 100)}%)",
                amount=platform_service_fee,
                kind="CHARGE",
            )
        )

    subtotal_before_promo = (
        net_rental + driver_fee + overnight_fee + insurance_fee + delivery_fee + platform_service_fee
    )

    # Mã khuyến mãi
    applied_promo_code, promo_discount = _evaluate_promo(
        promo, opts.promo_code, subtotal_before_promo, eval_now
    )
    if promo_discount > 0 and applied_promo_code:
        breakdown.append(
            BreakdownLine(
                code="PROMO_DISCOUNT",
                label=f"Mã khuyến mãi ({applied_promo_code})",
                amount=promo_discount,
                kind="DISCOUNT",
            )
        )

    total_amount = float(max(0.0, round(subtotal_before_promo - promo_discount)))
    deposit_rate = pol.get("deposit_rate", 0.30)
    deposit_amount = float(round(total_amount * deposit_rate))
    remaining_amount = float(max(0.0, total_amount - deposit_amount))

    if is_with_driver:
        breakdown.append(
            BreakdownLine(
                code="NO_COLLATERAL_CHAUFFEUR",
                label="Miễn thế chấp tài sản (Chuyến xe có tài xế đưa đón)",
                amount=0.0,
                kind="SUMMARY",
            )
        )

    breakdown.append(
        BreakdownLine(
            code="TOTAL_AMOUNT",
            label="Tổng cộng tiền chuyến đi",
            amount=total_amount,
            kind="SUMMARY",
        )
    )
    breakdown.append(
        BreakdownLine(
            code="DEPOSIT_AMOUNT",
            label=f"Tiền cọc giữ lịch ({int(deposit_rate * 100)}%)",
            amount=deposit_amount,
            kind="SUMMARY",
        )
    )
    breakdown.append(
        BreakdownLine(
            code="REMAINING_ON_PICKUP",
            label="Thanh toán phần còn lại khi bắt đầu chuyến",
            amount=remaining_amount,
            kind="SUMMARY",
        )
    )

    return QuoteResult(
        total_hours=total_hours,
        billable_days=billable_days,
        odd_hours=odd_hours,
        rounded_odd_hours_to_day=rounded_to_day,
        odd_hour_fee=odd_hour_fee,
        base_rental_fee=base_rental_fee,
        duration_discount=duration_discount,
        driver_fee=driver_fee,
        overnight_fee=overnight_fee,
        chauffeur_package=effective_pkg.value,
        collateral_required=collateral_required,
        insurance_fee=insurance_fee,
        delivery_fee=delivery_fee,
        platform_service_fee=platform_service_fee,
        promo_code=applied_promo_code,
        promo_discount=promo_discount,
        total_amount=total_amount,
        deposit_rate=deposit_rate,
        deposit_amount=deposit_amount,
        remaining_amount_on_pickup=remaining_amount,
        daily_items=daily_items,
        breakdown_lines=breakdown,
    )
