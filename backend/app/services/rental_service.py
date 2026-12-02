from datetime import date, datetime, time, timedelta
import json
from typing import Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import transaction_scope
from app.dal.auth_dal import AuthDAL
from app.dal.contract_dal import ContractDAL, CustomerDAL
from app.dal.notification_dal import NotificationDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import (
    ContractMessage,
    ContractStateLog,
    Customer,
    MaintenanceRecord,
    RentalContract,
    Review,
    TripExtension,
)
from app.models.enums import (
    CONTRACT_STATUS_VI,
    LISTING_STATUS_VI,
    ChauffeurPackage,
    ContractStatus,
    ExtensionStatus,
    ListingStatus,
    RentalType,
    VehicleStatus,
)
from app.schemas.schemas import (
    BookingApprovalRequest,
    BookingRejectionRequest,
    CancelContractRequest,
    ContractCreateRequest,
    ContractMessageCreate,
    ContractReviewCreateRequest,
    DepositConfirmRequest,
    DepositSubmitRequest,
    ExtensionCreateRequest,
    ExtensionPreviewRequest,
    ExtensionResolveRequest,
    ExtraFeePreview,
    HandoverConfirmRequest,
    QuoteRequest,
    ResolveNegotiationRequest,
    ReturnVehicleRequest,
)
from app.services.cancellation import RefundQuote, compute_refund
from app.services.license_service import LicenseService
from app.services.pricing import QuoteOptions, QuoteResult, compute_quote
from app.services.settlement import SettlementResult, compute_settlement
from app.state_machine.booking_sm import (
    SLOT_HOLDING_STATUSES,
    BookingStateMachine,
    BookingTrigger,
    InvalidBookingTransitionError,
)
from app.state_machine.vehicle_sm import (
    InvalidStateTransitionError,
    VehicleStateMachine,
    VehicleTrigger,
)


def _combine_date_time(d: date, hm: str) -> datetime:
    try:
        parts = hm.strip().split(":")
        return datetime.combine(d, time(int(parts[0]), int(parts[1])))
    except Exception:
        return datetime.combine(d, time(8, 0))


class RentalService:
    """
    Tầng dịch vụ điều phối toàn bộ nghiệp vụ đặt xe, kiểm tra GPLX Luật 2024,
    duyệt đơn, đặt cọc, bàn giao, gia hạn chuyến, hủy đơn, quyết toán, đánh giá 2 chiều & thông báo in-app.
    """

    def __init__(self, db: Session):
        self.db = db
        self.vehicle_dal = VehicleDAL(db)
        self.customer_dal = CustomerDAL(db)
        self.contract_dal = ContractDAL(db)
        self.policy_dal = PolicyDAL(db)
        self.promo_dal = PromoDAL(db)
        self.auth_dal = AuthDAL(db)
        self.notif_dal = NotificationDAL(db)
        self.license_service = LicenseService(db)

    def _notify_waitlist_if_freed(
        self,
        vehicle_id: int,
        freed_start: Optional[datetime],
        freed_end: Optional[datetime],
    ) -> None:
        wait_item = self.contract_dal.notify_first_waitlist(
            vehicle_id, freed_start=freed_start, freed_end=freed_end
        )
        if not wait_item:
            return
        vehicle = self.vehicle_dal.get_by_id(vehicle_id)
        car_label = f"{vehicle.brand} {vehicle.model} ({vehicle.license_plate})" if vehicle else f"Xe #{vehicle_id}"
        target_cid = wait_item.customer_id
        if target_cid is None and wait_item.customer_phone:
            cust = self.customer_dal.get_by_phone(wait_item.customer_phone)
            target_cid = cust.id if cust else None
        if target_cid:
            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=target_cid,
                category="WAITLIST",
                vehicle_id=vehicle_id,
                title="Xe trong Hàng chờ đã trống lịch!",
                message=f"{car_label} vừa giải phóng khung giờ bạn đăng ký chờ. Hãy vào đặt ngay!",
            )

    # -------------------------------------------------------------------------
    # 1. Tự động hết hạn đơn quá hạn & Quét nhắc lịch sắp nhận/trả xe
    # -------------------------------------------------------------------------
    def expire_overdue_contracts(self, now: Optional[datetime] = None) -> int:
        eval_now = now or datetime.now()
        overdue_list = self.contract_dal.list_overdue_contracts(eval_now)
        if not overdue_list:
            return 0

        expired_count = 0
        with transaction_scope(self.db):
            for contract in overdue_list:
                was_holding_slot = contract.status in SLOT_HOLDING_STATUSES
                trigger = (
                    BookingTrigger.EXPIRE_REQUEST
                    if contract.status == ContractStatus.REQUESTED
                    else BookingTrigger.EXPIRE_DEPOSIT
                )
                reason = (
                    "Quá thời hạn chờ chủ xe phản hồi duyệt đơn."
                    if trigger == BookingTrigger.EXPIRE_REQUEST
                    else "Quá thời hạn thanh toán tiền cọc giữ chỗ."
                )
                try:
                    _, _, log = BookingStateMachine.apply_transition(
                        contract,
                        trigger,
                        actor_role="SYSTEM",
                        actor_name="AutoExpiryJob",
                        reason=reason,
                    )
                except InvalidBookingTransitionError:
                    continue

                contract.cancelled_by = "SYSTEM"
                contract.cancel_reason = reason
                contract.cancelled_at = eval_now
                self.contract_dal.update(contract)
                self.contract_dal.add_state_log(log)
                expired_count += 1

                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=contract.customer_id,
                    category="BOOKING_STATE",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Đơn {contract.contract_code} đã hết hạn tự động",
                    message=reason,
                )

                if was_holding_slot:
                    self._notify_waitlist_if_freed(
                        contract.vehicle_id,
                        freed_start=contract.start_datetime,
                        freed_end=contract.expected_end_datetime,
                    )
        return expired_count

    def scan_upcoming_reminders(self, now: Optional[datetime] = None) -> int:
        eval_now = now or datetime.now()
        lead_hours = self.policy_dal.get_float("pickup_return_reminder_hours") or 3.0
        horizon = timedelta(hours=lead_hours)
        pickups, returns = self.contract_dal.list_upcoming_reminder_candidates(eval_now, horizon)
        if not pickups and not returns:
            return 0

        created = 0
        with transaction_scope(self.db):
            for c in pickups:
                p_str = c.start_datetime.strftime("%H:%M %d/%m/%Y") if c.start_datetime else ""
                n1 = self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=c.customer_id,
                    category="REMINDER",
                    contract_id=c.id,
                    vehicle_id=c.vehicle_id,
                    dedupe_key=f"REMIND_PICKUP_CUST_{c.id}_{c.start_date.isoformat()}",
                    title="Sắp đến giờ nhận xe",
                    message=f"Đơn {c.contract_code} có lịch nhận xe lúc {p_str}. Vui lòng mang theo CCCD & GPLX gốc.",
                )
                if n1:
                    created += 1
                if c.vehicle and c.vehicle.driver_id:
                    n2 = self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=c.vehicle.driver_id,
                        category="REMINDER",
                        contract_id=c.id,
                        vehicle_id=c.vehicle_id,
                        dedupe_key=f"REMIND_PICKUP_DRV_{c.id}_{c.start_date.isoformat()}",
                        title="Chuẩn bị bàn giao xe cho khách",
                        message=f"Đơn {c.contract_code} sắp đến giờ giao xe lúc {p_str}.",
                    )
                    if n2:
                        created += 1

            for c in returns:
                r_str = c.expected_end_datetime.strftime("%H:%M %d/%m/%Y") if c.expected_end_datetime else ""
                n3 = self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=c.customer_id,
                    category="REMINDER",
                    contract_id=c.id,
                    vehicle_id=c.vehicle_id,
                    dedupe_key=f"REMIND_RETURN_CUST_{c.id}_{c.expected_end_date.isoformat()}",
                    title="Sắp đến giờ trả xe",
                    message=(
                        f"Đơn {c.contract_code} dự kiến kết thúc lúc {r_str}. "
                        "Bạn có thể trả xe đúng giờ hoặc gửi Yêu cầu gia hạn chuyến nếu muốn đi tiếp."
                    ),
                )
                if n3:
                    created += 1
                if c.vehicle and c.vehicle.driver_id:
                    n4 = self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=c.vehicle.driver_id,
                        category="REMINDER",
                        contract_id=c.id,
                        vehicle_id=c.vehicle_id,
                        dedupe_key=f"REMIND_RETURN_DRV_{c.id}_{c.expected_end_date.isoformat()}",
                        title="Sắp đến giờ nhận lại xe",
                        message=f"Đơn {c.contract_code} dự kiến trả xe lúc {r_str}.",
                    )
                    if n4:
                        created += 1
        return created

    # -------------------------------------------------------------------------
    # 2. Tạm tính giá thống nhất (`compute_quote`)
    # -------------------------------------------------------------------------
    def calculate_quote(self, payload: QuoteRequest) -> QuoteResult:
        if payload.expected_end_date < payload.start_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ngày kết thúc dự kiến phải lớn hơn hoặc bằng ngày bắt đầu.",
            )
        start_dt = _combine_date_time(payload.start_date, payload.start_time)
        end_dt = _combine_date_time(payload.expected_end_date, payload.end_time)

        vehicle = self.vehicle_dal.get_by_id(payload.vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")

        policies = self.policy_dal.get_policy_map()
        cal_map = self.vehicle_dal.get_calendar_map(
            vehicle.id, payload.start_date, payload.expected_end_date
        )
        promo = (
            self.promo_dal.get_by_code(payload.promo_code)
            if payload.promo_code and payload.promo_code.strip()
            else None
        )

        return compute_quote(
            car=vehicle,
            start=start_dt,
            end=end_dt,
            options=QuoteOptions(
                rental_type=payload.rental_type or vehicle.rental_type,
                pricing_mode=payload.pricing_mode,
                chauffeur_package=payload.chauffeur_package,
                estimated_trip_km=payload.estimated_trip_km,
                overnight_nights=payload.overnight_nights,
                include_insurance=payload.include_insurance,
                delivery_distance_km=payload.delivery_distance_km,
                promo_code=payload.promo_code,
            ),
            policies=policies,
            calendar_map=cal_map,
            promo=promo,
        )

    # -------------------------------------------------------------------------
    # 3. Tạo đơn đặt xe + Kiểm tra GPLX 2024 + Chống đặt trùng lịch trong 1 transaction
    # -------------------------------------------------------------------------
    def create_contract_and_handover(self, payload: ContractCreateRequest) -> RentalContract:
        if payload.expected_end_date < payload.start_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Ngày kết thúc dự kiến phải lớn hơn hoặc bằng ngày bắt đầu.",
            )

        start_dt = _combine_date_time(payload.start_date, payload.start_time)
        end_dt = _combine_date_time(payload.expected_end_date, payload.end_time)
        if end_dt <= start_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Thời điểm trả xe phải sau thời điểm nhận xe.",
            )

        self.expire_overdue_contracts()

        with transaction_scope(self.db, immediate=True):
            vehicle = self.vehicle_dal.get_for_update(payload.vehicle_id)
            if not vehicle:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")

            # Kiểm tra trạng thái duyệt tin đăng (listing_status) cho luồng khách đặt online
            if not payload.auto_handover and vehicle.listing_status != ListingStatus.APPROVED:
                listing_vi = LISTING_STATUS_VI.get(vehicle.listing_status.value, "chưa sẵn sàng")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Xe hiện chưa mở nhận khách trên sàn ({listing_vi}).",
                )

            if vehicle.status == VehicleStatus.MAINTENANCE:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Xe đang bảo dưỡng định kỳ, tạm thời chưa thể nhận chuyến mới.",
                )

            # Kiểm tra yêu cầu điểm đón - điểm đến khi chọn gói xe có tài xế
            if (
                payload.rental_type == RentalType.WITH_DRIVER
                and payload.chauffeur_package != ChauffeurPackage.NONE
                and not payload.auto_handover
            ):
                if not (payload.pickup_location and payload.pickup_location.strip()) or not (
                    payload.dropoff_location and payload.dropoff_location.strip()
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Vui lòng nhập đầy đủ Điểm đón và Điểm đến cho chuyến thuê xe có tài xế.",
                    )

            customer = self.customer_dal.get_by_phone(payload.customer_phone)

            # Kiểm tra bắt buộc GPLX đã xác thực & hạng bằng lái theo Luật 2024 khi đặt Tự lái (SELF_DRIVE)
            if payload.rental_type == RentalType.SELF_DRIVE and not payload.auto_handover:
                self.license_service.validate_self_drive_eligibility(customer, vehicle)

            blocked_dates = self.vehicle_dal.list_blocked_dates(
                vehicle.id, payload.start_date, payload.expected_end_date
            )
            if blocked_dates:
                blocked_str = ", ".join(d.strftime("%d/%m/%Y") for d in blocked_dates[:3])
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Chủ xe đã chặn lịch bận vào ngày {blocked_str}. Vui lòng chọn khung giờ khác.",
                )

            overlap_car = self.contract_dal.find_overlapping_active_contract(
                vehicle.id, start_dt, end_dt
            )
            if overlap_car:
                busy_from = (
                    overlap_car.start_datetime.strftime("%H:%M %d/%m/%Y")
                    if overlap_car.start_datetime
                    else overlap_car.start_date.strftime("%d/%m/%Y")
                )
                busy_to = (
                    overlap_car.expected_end_datetime.strftime("%H:%M %d/%m/%Y")
                    if overlap_car.expected_end_datetime
                    else overlap_car.expected_end_date.strftime("%d/%m/%Y")
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Xe đã kín lịch từ {busy_from} đến {busy_to} (đơn {overlap_car.contract_code}). "
                        "Vui lòng chọn ngày giờ khác hoặc đăng ký vào Hàng chờ."
                    ),
                )

            if payload.rental_type == RentalType.WITH_DRIVER:
                unfinished_chauffeur = self.contract_dal.find_unfinished_customer_chauffeur_contract(
                    customer_phone=payload.customer_phone,
                    customer_id=customer.id if customer else None,
                )
                if unfinished_chauffeur:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Tài khoản của bạn đang có đơn xe Có tài xế {unfinished_chauffeur.contract_code} "
                            f"({unfinished_chauffeur.start_date.strftime('%d/%m/%Y')} → "
                            f"{unfinished_chauffeur.expected_end_date.strftime('%d/%m/%Y')}) chưa hoàn thành. "
                            "Với dịch vụ Có tài xế, mỗi tài khoản chỉ được đặt 1 xe cho đến khi xong đơn hiện tại "
                            "(riêng xe Tự lái bạn có thể đặt nhiều xe tùy nhu cầu)."
                        ),
                    )

            if payload.rental_type == RentalType.WITH_DRIVER and vehicle.driver_id:
                overlap_drv = self.contract_dal.find_overlapping_driver_chauffeur_contract(
                    driver_id=vehicle.driver_id,
                    start_dt=start_dt,
                    end_dt=end_dt,
                )
                if overlap_drv:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Tài xế phụ trách xe này đang có lịch lái chuyến {overlap_drv.contract_code} "
                            "trùng thời gian bạn chọn. Vui lòng chọn khung giờ khác hoặc xe khác."
                        ),
                    )

            policies = self.policy_dal.get_policy_map()
            cal_map = self.vehicle_dal.get_calendar_map(
                vehicle.id, payload.start_date, payload.expected_end_date
            )
            promo = (
                self.promo_dal.get_by_code(payload.promo_code, for_update=True)
                if payload.promo_code and payload.promo_code.strip()
                else None
            )

            now = datetime.now()
            quote = compute_quote(
                car=vehicle,
                start=start_dt,
                end=end_dt,
                options=QuoteOptions(
                    rental_type=payload.rental_type,
                    pricing_mode=payload.pricing_mode,
                    chauffeur_package=payload.chauffeur_package,
                    estimated_trip_km=payload.estimated_trip_km,
                    overnight_nights=payload.overnight_nights,
                    include_insurance=payload.include_insurance,
                    delivery_distance_km=payload.delivery_distance_km,
                    promo_code=payload.promo_code,
                ),
                policies=policies,
                calendar_map=cal_map,
                promo=promo,
                now=now,
            )

            if promo and quote.promo_code:
                self.promo_dal.increment_usage(promo)

            if not customer:
                customer = Customer(
                    full_name=payload.customer_name,
                    phone=payload.customer_phone.strip(),
                    id_card=payload.customer_id_card,
                    driver_license=payload.customer_driver_license,
                )
                self.customer_dal.create(customer)

            handover_odo = (
                payload.handover_odometer
                if payload.handover_odometer is not None
                else vehicle.current_odometer
            )
            short_suffix = uuid.uuid4().hex[:4].upper()
            code = f"HD-{now.strftime('%Y%m%d%H%M%S')}-{vehicle.id}-{short_suffix}"

            approval_timeout_min = int(policies.get("request_approval_timeout_minutes", 120.0))
            deposit_timeout_min = int(policies.get("deposit_payment_timeout_minutes", 60.0))
            has_proof = bool(payload.deposit_proof_image_url and payload.deposit_proof_image_url.strip())

            # Quy trình chuẩn toàn sàn:
            # Mọi đơn khách đặt trực tuyến (require_owner_approval_first=True hoặc xe mặc định instant_book=False)
            # luôn vào bước REQUESTED để chủ xe kiểm tra giờ lấy xe & chốt lịch trước, sau đó khách mới chuyển cọc!
            if payload.auto_handover:
                initial_status = ContractStatus.CONFIRMED
                approval_deadline = None
                deposit_deadline = None
            elif payload.require_owner_approval_first or not vehicle.instant_book:
                initial_status = ContractStatus.REQUESTED
                approval_deadline = now + timedelta(minutes=approval_timeout_min)
                deposit_deadline = None
            elif has_proof:
                initial_status = ContractStatus.DEPOSIT_SUBMITTED
                approval_deadline = None
                deposit_deadline = None
            else:
                initial_status = ContractStatus.AWAITING_DEPOSIT
                approval_deadline = None
                deposit_deadline = now + timedelta(minutes=deposit_timeout_min)

            effective_collateral = (
                "NONE"
                if payload.rental_type == RentalType.WITH_DRIVER
                else ("NONE" if vehicle.no_collateral else payload.collateral_type)
            )
            effective_chauffeur_pkg = (
                ChauffeurPackage(quote.chauffeur_package)
                if payload.rental_type == RentalType.WITH_DRIVER
                else ChauffeurPackage.NONE
            )

            contract = RentalContract(
                contract_code=code,
                vehicle_id=vehicle.id,
                customer_id=customer.id,
                rental_type=payload.rental_type,
                pricing_mode=payload.pricing_mode,
                chauffeur_package=effective_chauffeur_pkg,
                pickup_location=payload.pickup_location.strip() if payload.pickup_location else None,
                dropoff_location=payload.dropoff_location.strip() if payload.dropoff_location else None,
                estimated_trip_km=payload.estimated_trip_km if payload.rental_type == RentalType.WITH_DRIVER else 0,
                overnight_nights=payload.overnight_nights if payload.rental_type == RentalType.WITH_DRIVER else 0,
                overnight_fee=quote.overnight_fee,
                start_date=payload.start_date,
                expected_end_date=payload.expected_end_date,
                start_datetime=start_dt,
                expected_end_datetime=end_dt,
                actual_handover_at=None,
                approval_deadline_at=approval_deadline,
                deposit_deadline_at=deposit_deadline,
                base_rental_fee=quote.base_rental_fee,
                duration_discount=quote.duration_discount,
                driver_fee=quote.driver_fee,
                insurance_fee=quote.insurance_fee,
                platform_service_fee=quote.platform_service_fee,
                delivery_address=payload.delivery_address,
                delivery_distance_km=payload.delivery_distance_km,
                delivery_fee=quote.delivery_fee,
                promo_code=quote.promo_code,
                discount_amount=quote.promo_discount,
                collateral_type=effective_collateral,
                deposit_amount=quote.deposit_amount,
                remaining_amount_on_pickup=quote.remaining_amount_on_pickup,
                deposit_proof_image_url=None,
                deposit_confirmed=bool(payload.auto_handover),
                pricing_breakdown_json=json.dumps(quote.to_dict(), ensure_ascii=False),
                handover_odometer=handover_odo,
                handover_fuel_percent=payload.handover_fuel_percent,
                handover_notes=payload.handover_notes,
                customer_handover_confirmed=bool(payload.auto_handover),
                owner_handover_confirmed=bool(payload.auto_handover),
                total_extra_fee=0.0,
                total_amount=quote.total_amount,
                amount_due_on_return=quote.remaining_amount_on_pickup,
                status=initial_status,
            )
            self.contract_dal.create(contract)

            init_log = BookingStateMachine.create_initial_log(
                contract=contract,
                initial_status=initial_status,
                trigger_name="CREATE_BOOKING",
                actor_role="ADMIN" if payload.auto_handover else "CUSTOMER",
                actor_name=customer.full_name,
                reason="Khởi tạo đơn đặt xe mới trên hệ thống",
            )
            self.contract_dal.add_state_log(init_log)

            if payload.auto_handover:
                try:
                    v_log = VehicleStateMachine.apply_transition(
                        vehicle,
                        VehicleTrigger.START_RENTAL,
                        note=f"Giao xe trực tiếp theo hợp đồng {code} ({customer.full_name})",
                    )
                    _, _, c_log = BookingStateMachine.apply_transition(
                        contract,
                        BookingTrigger.START_TRIP,
                        actor_role="ADMIN",
                        actor_name="Admin",
                        reason="Bàn giao xe trực tiếp tại bãi",
                    )
                except (InvalidStateTransitionError, InvalidBookingTransitionError) as exc:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

                contract.actual_handover_at = now
                vehicle.current_odometer = handover_odo
                self.vehicle_dal.update(vehicle)
                self.vehicle_dal.add_state_log(v_log)
                self.contract_dal.update(contract)
                self.contract_dal.add_state_log(c_log)

            # Thông báo in-app cho Chủ xe & Khách hàng kèm rõ lịch hẹn lấy xe / đón khách
            pickup_time_str = start_dt.strftime("%H:%M ngày %d/%m/%Y")
            if vehicle.driver_id:
                self.notif_dal.push(
                    recipient_role="DRIVER",
                    recipient_id=vehicle.driver_id,
                    category="BOOKING_STATE",
                    contract_id=contract.id,
                    vehicle_id=vehicle.id,
                    title=f"Yêu cầu đặt xe mới ({code})",
                    message=(
                        f"Khách {customer.full_name} đặt xe {vehicle.license_plate}, "
                        f"hẹn lấy xe / đón khách lúc {pickup_time_str}. Vui lòng kiểm tra và chốt lịch!"
                    ),
                )
            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=customer.id,
                category="BOOKING_STATE",
                contract_id=contract.id,
                vehicle_id=vehicle.id,
                title=f"Đã gửi yêu cầu đặt xe {code}",
                message=(
                    f"Lịch hẹn lấy xe / đón khách lúc {pickup_time_str} đã gửi tới chủ xe. "
                    "Sau khi chủ xe chốt lịch duyệt đơn, bạn mới cần chuyển khoản tiền cọc."
                ),
            )

            contract_id = contract.id

        return self.contract_dal.get_detailed(contract_id)

    # -------------------------------------------------------------------------
    # 4. Chủ xe duyệt / từ chối đơn REQUESTED
    # -------------------------------------------------------------------------
    def approve_booking_request(
        self, contract_id: int, payload: BookingApprovalRequest
    ) -> RentalContract:
        self.expire_overdue_contracts()

        with transaction_scope(self.db, immediate=True):
            contract = self.contract_dal.get_detailed(contract_id)
            if not contract:
                raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

            self.vehicle_dal.get_for_update(contract.vehicle_id)
            start_dt = contract.start_datetime or _combine_date_time(contract.start_date, "08:00")
            end_dt = contract.expected_end_datetime or _combine_date_time(contract.expected_end_date, "20:00")

            if self.contract_dal.has_overlapping_active_contract(
                contract.vehicle_id, start_dt, end_dt, exclude_contract_id=contract.id
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Khung giờ này xe đã kín lịch bởi đơn khác. Không thể duyệt đơn này.",
                )

            if contract.rental_type == RentalType.WITH_DRIVER and contract.vehicle and contract.vehicle.driver_id:
                if self.contract_dal.find_overlapping_driver_chauffeur_contract(
                    driver_id=contract.vehicle.driver_id,
                    start_dt=start_dt,
                    end_dt=end_dt,
                    exclude_contract_id=contract.id,
                ):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Bạn đang có một chuyến lái xe khác trùng khung giờ này, không thể nhận chạy 2 xe cùng lúc.",
                    )

            try:
                _, _, approve_log = BookingStateMachine.apply_transition(
                    contract,
                    BookingTrigger.APPROVE_REQUEST,
                    actor_role=payload.actor_role,
                    actor_name=payload.actor_name,
                    reason=payload.note or "Chủ xe đồng ý cho thuê, chờ khách chuyển cọc.",
                )
            except InvalidBookingTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            deposit_timeout_min = int(
                self.policy_dal.get_float("deposit_payment_timeout_minutes") or 60
            )
            now = datetime.now()
            contract.deposit_deadline_at = now + timedelta(minutes=deposit_timeout_min)
            self.contract_dal.update(contract)
            self.contract_dal.add_state_log(approve_log)

            pickup_str = start_dt.strftime("%H:%M ngày %d/%m/%Y")
            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=contract.customer_id,
                category="BOOKING_STATE",
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                title=f"Chủ xe đã chốt lịch đơn {contract.contract_code}!",
                message=(
                    f"Chủ xe đã đồng ý chốt lịch giao xe / đón khách lúc {pickup_str}. "
                    f"Bây giờ bạn có thể chuyển khoản cọc {int(contract.deposit_amount):,}đ trong vòng "
                    f"{deposit_timeout_min} phút để giữ xe chính thức."
                ),
            )

            other_requests = self.contract_dal.list_overlapping_requested_contracts(
                contract.vehicle_id, start_dt, end_dt, exclude_contract_id=contract.id
            )
            for other in other_requests:
                try:
                    _, _, rej_log = BookingStateMachine.apply_transition(
                        other,
                        BookingTrigger.REJECT_REQUEST,
                        actor_role="SYSTEM",
                        actor_name="AutoSlotLock",
                        reason=f"Chủ xe đã duyệt một yêu cầu khác ({contract.contract_code}) trùng khung giờ.",
                    )
                    other.cancelled_by = "OWNER"
                    other.cancel_reason = rej_log.reason
                    other.cancelled_at = now
                    self.contract_dal.update(other)
                    self.contract_dal.add_state_log(rej_log)
                    self.notif_dal.push(
                        recipient_role="CUSTOMER",
                        recipient_id=other.customer_id,
                        category="BOOKING_STATE",
                        contract_id=other.id,
                        vehicle_id=other.vehicle_id,
                        title=f"Yêu cầu {other.contract_code} không còn trống lịch",
                        message=rej_log.reason or "",
                    )
                except InvalidBookingTransitionError:
                    continue

        return self.contract_dal.get_detailed(contract_id)

    def reject_booking_request(
        self, contract_id: int, payload: BookingRejectionRequest
    ) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        trigger = (
            BookingTrigger.REJECT_DEPOSIT
            if contract.status == ContractStatus.DEPOSIT_SUBMITTED
            else BookingTrigger.REJECT_REQUEST
        )
        was_holding = contract.status in SLOT_HOLDING_STATUSES

        with transaction_scope(self.db):
            try:
                _, _, log = BookingStateMachine.apply_transition(
                    contract,
                    trigger,
                    actor_role=payload.actor_role,
                    actor_name=payload.actor_name,
                    reason=payload.reason,
                )
            except InvalidBookingTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            contract.cancelled_by = payload.actor_role.upper()
            contract.cancel_reason = payload.reason
            contract.cancelled_at = datetime.now()
            self.contract_dal.update(contract)
            self.contract_dal.add_state_log(log)

            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=contract.customer_id,
                category="BOOKING_STATE",
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                title=f"Đơn {contract.contract_code} bị từ chối",
                message=f"Lý do từ chủ xe: {payload.reason}",
            )

            if was_holding:
                self._notify_waitlist_if_freed(
                    contract.vehicle_id,
                    freed_start=contract.start_datetime,
                    freed_end=contract.expected_end_datetime,
                )

        return self.contract_dal.get_detailed(contract_id)

    # -------------------------------------------------------------------------
    # 5. Khách gửi bill cọc & Chủ xe xác nhận cọc
    # -------------------------------------------------------------------------
    def submit_deposit_proof(
        self, contract_id: int, payload: DepositSubmitRequest
    ) -> RentalContract:
        self.expire_overdue_contracts()
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        with transaction_scope(self.db):
            try:
                _, _, log = BookingStateMachine.apply_transition(
                    contract,
                    BookingTrigger.SUBMIT_DEPOSIT,
                    actor_role="CUSTOMER",
                    actor_name=payload.actor_name or (contract.customer.full_name if contract.customer else None),
                    reason=payload.note or "Khách hàng tải lên ảnh biên lai chuyển khoản đặt cọc.",
                )
            except InvalidBookingTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            contract.deposit_proof_image_url = payload.deposit_proof_image_url
            self.contract_dal.update(contract)
            self.contract_dal.add_state_log(log)

            if contract.vehicle and contract.vehicle.driver_id:
                self.notif_dal.push(
                    recipient_role="DRIVER",
                    recipient_id=contract.vehicle.driver_id,
                    category="BOOKING_STATE",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Khách đã gửi biên lai cọc ({contract.contract_code})",
                    message="Vui lòng kiểm tra tài khoản ngân hàng và bấm Xác nhận cọc.",
                )

        return self.contract_dal.get_detailed(contract_id)

    def confirm_deposit(
        self, contract_id: int, payload: Optional[DepositConfirmRequest] = None
    ) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        # Idempotent guard: nếu đơn đã được duyệt nhận cọc rồi thì trả về luôn, không báo lỗi trùng thao tác
        if contract.status == ContractStatus.CONFIRMED and contract.deposit_confirmed:
            return contract

        actor_role = payload.actor_role if payload else "DRIVER"
        actor_name = payload.actor_name if payload else None
        note = (payload.note if payload else None) or "Chủ xe đã kiểm tra biên lai cọc và duyệt chính thức cho khách thuê xe."

        with transaction_scope(self.db):
            try:
                _, _, log = BookingStateMachine.apply_transition(
                    contract,
                    BookingTrigger.CONFIRM_DEPOSIT,
                    actor_role=actor_role,
                    actor_name=actor_name,
                    reason=note,
                )
            except InvalidBookingTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            contract.deposit_confirmed = True
            self.contract_dal.update(contract)
            self.contract_dal.add_state_log(log)

            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=contract.customer_id,
                category="BOOKING_STATE",
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                title=f"Đã xác nhận cọc — Giữ lịch thành công ({contract.contract_code})",
                message="Chủ xe đã xác nhận tiền cọc. Chuyến xe của bạn đã được giữ lịch chính thức!",
            )

        return self.contract_dal.get_detailed(contract.id)

    # -------------------------------------------------------------------------
    # 6. Bàn giao xe tại chỗ: chỉ `CONFIRMED -> ACTIVE` mới kéo xe `AVAILABLE -> RENTED`
    # -------------------------------------------------------------------------
    def confirm_handover(self, contract_id: int, payload: HandoverConfirmRequest) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        if contract.status == ContractStatus.ACTIVE:
            return contract

        if not BookingStateMachine.can_transition(contract.status, BookingTrigger.START_TRIP):
            cur_vi = CONTRACT_STATUS_VI.get(contract.status.value, "hiện tại")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Chưa thể bàn giao xe khi đơn đang ở bước '{cur_vi}'. "
                    "Đơn cần được xác nhận tiền cọc giữ lịch trước khi giao xe."
                ),
            )

        role = payload.actor_role.upper()
        with transaction_scope(self.db):
            if payload.handover_odometer is not None:
                contract.handover_odometer = payload.handover_odometer
            if payload.handover_fuel_percent is not None:
                contract.handover_fuel_percent = payload.handover_fuel_percent
            if payload.handover_notes:
                contract.handover_notes = payload.handover_notes
            if payload.handover_photos:
                existing = []
                if contract.handover_photos:
                    try:
                        existing = json.loads(contract.handover_photos)
                    except Exception:
                        existing = []
                merged = existing + [p for p in payload.handover_photos if p not in existing]
                contract.handover_photos = json.dumps(merged)

            if role == "CUSTOMER":
                contract.customer_handover_confirmed = True
            elif role in ("DRIVER", "OWNER"):
                contract.owner_handover_confirmed = True
            elif role == "ADMIN":
                contract.customer_handover_confirmed = True
                contract.owner_handover_confirmed = True

            if contract.customer_handover_confirmed and contract.owner_handover_confirmed:
                vehicle = self.vehicle_dal.get_for_update(contract.vehicle_id)
                try:
                    v_log = VehicleStateMachine.apply_transition(
                        vehicle,
                        VehicleTrigger.START_RENTAL,
                        note=f"2 bên xác nhận nhận xe tại chỗ — HĐ {contract.contract_code}",
                    )
                    _, _, c_log = BookingStateMachine.apply_transition(
                        contract,
                        BookingTrigger.START_TRIP,
                        actor_role=role,
                        actor_name=payload.actor_name,
                        reason="2 bên hoàn tất biên bản bàn giao xe tại chỗ",
                    )
                except (InvalidStateTransitionError, InvalidBookingTransitionError) as exc:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

                contract.actual_handover_at = datetime.now()
                contract.deposit_confirmed = True
                vehicle.current_odometer = contract.handover_odometer
                self.vehicle_dal.update(vehicle)
                self.vehicle_dal.add_state_log(v_log)
                self.contract_dal.add_state_log(c_log)

                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=contract.customer_id,
                    category="BOOKING_STATE",
                    contract_id=contract.id,
                    vehicle_id=vehicle.id,
                    title=f"Bàn giao hoàn tất — Chúc bạn thượng lộ bình an! ({contract.contract_code})",
                    message=f"Đồng hồ chuyến xe {vehicle.license_plate} đã bắt đầu chạy.",
                )
                if vehicle.driver_id:
                    self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=vehicle.driver_id,
                        category="BOOKING_STATE",
                        contract_id=contract.id,
                        vehicle_id=vehicle.id,
                        title=f"Xe {vehicle.license_plate} đã xuất bến ({contract.contract_code})",
                        message="2 bên đã xác nhận bàn giao xe thành công.",
                    )

            self.contract_dal.update(contract)
        return self.contract_dal.get_detailed(contract.id)

    # -------------------------------------------------------------------------
    # 7. Gia hạn chuyến đi khi đơn đang ACTIVE (Giai đoạn 2.6)
    # -------------------------------------------------------------------------
    def _compute_extension_quote(
        self,
        contract: RentalContract,
        requested_end_date: date,
        requested_end_time: str,
    ) -> tuple[datetime, datetime, QuoteResult]:
        if contract.status != ContractStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Chỉ có thể yêu cầu gia hạn thêm ngày khi xe đang trong chuyến đi.",
            )

        prev_end_dt = contract.expected_end_datetime or _combine_date_time(
            contract.expected_end_date, "20:00"
        )
        req_end_dt = _combine_date_time(requested_end_date, requested_end_time)
        if req_end_dt <= prev_end_dt:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Thời điểm trả xe mới phải sau thời điểm kết thúc hiện tại của hợp đồng.",
            )

        vehicle = contract.vehicle or self.vehicle_dal.get_by_id(contract.vehicle_id)
        blocked_dates = self.vehicle_dal.list_blocked_dates(
            vehicle.id, prev_end_dt.date() + timedelta(days=1), requested_end_date
        )
        if blocked_dates:
            b_str = ", ".join(d.strftime("%d/%m/%Y") for d in blocked_dates[:3])
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Không thể gia hạn: Chủ xe đã chặn lịch bận vào ngày {b_str}.",
            )

        if self.contract_dal.has_overlapping_active_contract(
            vehicle.id, prev_end_dt, req_end_dt, exclude_contract_id=contract.id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Không thể gia hạn: Xe đã có khách khác đặt nối tiếp trong khung giờ này.",
            )

        policies = self.policy_dal.get_policy_map()
        cal_map = self.vehicle_dal.get_calendar_map(
            vehicle.id, prev_end_dt.date(), requested_end_date
        )
        quote = compute_quote(
            car=vehicle,
            start=prev_end_dt,
            end=req_end_dt,
            options=QuoteOptions(
                rental_type=contract.rental_type,
                pricing_mode=contract.pricing_mode,
                include_insurance=bool(contract.insurance_fee > 0),
                delivery_distance_km=0,
                promo_code=None,
            ),
            policies=policies,
            calendar_map=cal_map,
        )
        return prev_end_dt, req_end_dt, quote

    def preview_extension(
        self, contract_id: int, payload: ExtensionPreviewRequest
    ) -> QuoteResult:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        _, _, quote = self._compute_extension_quote(
            contract, payload.requested_end_date, payload.requested_end_time
        )
        return quote

    def request_extension(
        self, contract_id: int, payload: ExtensionCreateRequest
    ) -> TripExtension:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        if self.contract_dal.get_pending_extension_for_contract(contract_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Hợp đồng này đang có một yêu cầu gia hạn chờ chủ xe duyệt.",
            )

        prev_end_dt, req_end_dt, quote = self._compute_extension_quote(
            contract, payload.requested_end_date, payload.requested_end_time
        )

        with transaction_scope(self.db):
            ext = self.contract_dal.add_extension(
                TripExtension(
                    contract_id=contract.id,
                    previous_end_date=contract.expected_end_date,
                    previous_end_datetime=prev_end_dt,
                    requested_end_date=payload.requested_end_date,
                    requested_end_datetime=req_end_dt,
                    extra_days=quote.billable_days,
                    additional_amount=quote.total_amount,
                    pricing_breakdown_json=json.dumps(quote.to_dict(), ensure_ascii=False),
                    customer_note=payload.note,
                    status=ExtensionStatus.PENDING,
                )
            )
            if contract.vehicle and contract.vehicle.driver_id:
                self.notif_dal.push(
                    recipient_role="DRIVER",
                    recipient_id=contract.vehicle.driver_id,
                    category="EXTENSION",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Yêu cầu gia hạn chuyến ({contract.contract_code})",
                    message=(
                        f"Khách {contract.customer.full_name} xin gia hạn thêm {quote.billable_days} ngày "
                        f"(đến {req_end_dt.strftime('%H:%M %d/%m/%Y')}), phụ thu {int(quote.total_amount):,}đ."
                    ),
                )
            return ext

    def resolve_extension(
        self, contract_id: int, extension_id: int, payload: ExtensionResolveRequest
    ) -> RentalContract:
        with transaction_scope(self.db, immediate=True):
            contract = self.contract_dal.get_detailed(contract_id)
            if not contract:
                raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

            ext = self.contract_dal.get_extension_by_id(extension_id)
            if not ext or ext.contract_id != contract.id:
                raise HTTPException(status_code=404, detail="Không tìm thấy yêu cầu gia hạn.")
            if ext.status != ExtensionStatus.PENDING:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Yêu cầu gia hạn này đã được xử lý trước đó.",
                )

            now = datetime.now()
            if not payload.approve:
                ext.status = ExtensionStatus.REJECTED
                ext.owner_note = payload.note or "Chủ xe không thể gia hạn thêm lịch này."
                ext.resolved_at = now
                self.contract_dal.update_extension(ext)
                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=contract.customer_id,
                    category="EXTENSION",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Từ chối gia hạn chuyến ({contract.contract_code})",
                    message=f"Chủ xe từ chối gia hạn: {ext.owner_note}",
                )
                return self.contract_dal.get_detailed(contract.id)

            # Khóa dòng xe & kiểm tra lại chồng lấn trong CÙNG transaction trước khi chốt gia hạn
            self.vehicle_dal.get_for_update(contract.vehicle_id)
            req_hm = ext.requested_end_datetime.strftime("%H:%M")
            _, req_end_dt, quote = self._compute_extension_quote(
                contract, ext.requested_end_date, req_hm
            )

            contract.expected_end_date = ext.requested_end_date
            contract.expected_end_datetime = req_end_dt
            contract.base_rental_fee += quote.base_rental_fee
            contract.duration_discount += quote.duration_discount
            contract.driver_fee += quote.driver_fee
            contract.insurance_fee += quote.insurance_fee
            contract.platform_service_fee += quote.platform_service_fee
            contract.total_amount += quote.total_amount
            contract.remaining_amount_on_pickup += quote.total_amount
            contract.amount_due_on_return = contract.total_amount - contract.deposit_amount

            ext.additional_amount = quote.total_amount
            ext.pricing_breakdown_json = json.dumps(quote.to_dict(), ensure_ascii=False)
            ext.status = ExtensionStatus.APPROVED
            ext.owner_note = payload.note or "Đã đồng ý gia hạn chuyến xe."
            ext.resolved_at = now
            self.contract_dal.update_extension(ext)
            self.contract_dal.update(contract)

            self.contract_dal.add_state_log(
                ContractStateLog(
                    contract_id=contract.id,
                    from_status=ContractStatus.ACTIVE,
                    to_status=ContractStatus.ACTIVE,
                    trigger="EXTEND_TRIP",
                    actor_role="DRIVER",
                    actor_name=payload.actor_name,
                    reason=(
                        f"Đồng ý gia hạn đến {req_end_dt.strftime('%H:%M %d/%m/%Y')} "
                        f"(+{int(quote.total_amount):,}đ)"
                    ),
                )
            )
            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=contract.customer_id,
                category="EXTENSION",
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                title=f"Gia hạn chuyến thành công ({contract.contract_code})",
                message=(
                    f"Hạn trả xe mới: {req_end_dt.strftime('%H:%M %d/%m/%Y')}. "
                    f"Tiền thuê cộng thêm: {int(quote.total_amount):,}đ."
                ),
            )

        return self.contract_dal.get_detailed(contract_id)

    # -------------------------------------------------------------------------
    # 8. Chính sách hủy theo mốc thời gian & Thương lượng hủy song song
    # -------------------------------------------------------------------------
    def preview_cancellation(
        self, contract_id: int, cancelled_by: str = "CUSTOMER"
    ) -> RefundQuote:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        policies = self.policy_dal.get_policy_map()
        return compute_refund(contract, cancelled_by=cancelled_by, at=datetime.now(), policies=policies)

    def cancel_contract(self, contract_id: int, payload: CancelContractRequest) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        mode = payload.mode.upper()
        actor_role = (payload.cancelled_by or "CUSTOMER").upper()
        policies = self.policy_dal.get_policy_map()
        now = datetime.now()
        was_holding = contract.status in SLOT_HOLDING_STATUSES

        with transaction_scope(self.db):
            if mode == "IMMEDIATE":
                refund_quote = compute_refund(
                    contract, cancelled_by=actor_role, at=now, policies=policies
                )
                try:
                    _, _, c_log = BookingStateMachine.apply_transition(
                        contract,
                        BookingTrigger.CANCEL_IMMEDIATE,
                        actor_role=actor_role,
                        actor_name=payload.sender_name,
                        reason=payload.reason,
                    )
                except InvalidBookingTransitionError as exc:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

                contract.cancel_mode = refund_quote.policy_tier
                contract.cancelled_by = actor_role
                contract.cancel_reason = payload.reason
                contract.refund_amount = refund_quote.refund_amount
                contract.owner_penalty_points_applied = refund_quote.owner_penalty_points
                contract.cancelled_at = now

                if refund_quote.owner_penalty_points > 0 and contract.vehicle and contract.vehicle.driver_id:
                    self.auth_dal.add_driver_penalty_points(
                        contract.vehicle.driver_id, refund_quote.owner_penalty_points
                    )

                self.contract_dal.update(contract)
                self.contract_dal.add_state_log(c_log)

                # Thông báo cho bên đối ứng
                if actor_role == "CUSTOMER" and contract.vehicle and contract.vehicle.driver_id:
                    self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=contract.vehicle.driver_id,
                        category="BOOKING_STATE",
                        contract_id=contract.id,
                        vehicle_id=contract.vehicle_id,
                        title=f"Khách đã hủy đơn {contract.contract_code}",
                        message=f"Lý do: {payload.reason}. Hoàn cọc theo chính sách: {int(refund_quote.refund_amount):,}đ.",
                    )
                else:
                    self.notif_dal.push(
                        recipient_role="CUSTOMER",
                        recipient_id=contract.customer_id,
                        category="BOOKING_STATE",
                        contract_id=contract.id,
                        vehicle_id=contract.vehicle_id,
                        title=f"Đơn {contract.contract_code} đã bị hủy",
                        message=f"{refund_quote.explanation} Lý do: {payload.reason}",
                    )

                if was_holding:
                    self._notify_waitlist_if_freed(
                        contract.vehicle_id,
                        freed_start=contract.start_datetime,
                        freed_end=contract.expected_end_datetime,
                    )

            elif mode == "NEGOTIATE":
                try:
                    _, _, c_log = BookingStateMachine.apply_transition(
                        contract,
                        BookingTrigger.REQUEST_NEGOTIATION,
                        actor_role=actor_role,
                        actor_name=payload.sender_name or (contract.customer.full_name if contract.customer else None),
                        reason=payload.reason,
                    )
                except InvalidBookingTransitionError as exc:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

                contract.cancel_mode = "NEGOTIATED"
                contract.cancel_reason = payload.reason
                self.contract_dal.update(contract)
                self.contract_dal.add_state_log(c_log)
                self.contract_dal.add_message(
                    ContractMessage(
                        contract_id=contract.id,
                        sender_role="CUSTOMER",
                        sender_name=payload.sender_name or contract.customer.full_name,
                        message=f"[Yêu cầu thương lượng hủy cuốc] Lý do: {payload.reason}",
                        proposed_refund_amount=payload.proposed_refund_amount,
                    )
                )
                if contract.vehicle and contract.vehicle.driver_id:
                    self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=contract.vehicle.driver_id,
                        category="BOOKING_STATE",
                        contract_id=contract.id,
                        vehicle_id=contract.vehicle_id,
                        title=f"Khách gửi thương lượng hủy ({contract.contract_code})",
                        message=f"Lý do: {payload.reason}",
                    )
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Vui lòng chọn hình thức hủy chuyến hợp lệ (hủy ngay hoặc gửi thương lượng hoàn cọc).",
                )

        return self.contract_dal.get_detailed(contract.id)

    def resolve_negotiation(
        self, contract_id: int, payload: ResolveNegotiationRequest
    ) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        trigger = (
            BookingTrigger.ACCEPT_NEGOTIATION
            if payload.accept
            else BookingTrigger.REJECT_NEGOTIATION
        )

        with transaction_scope(self.db):
            try:
                _, _, c_log = BookingStateMachine.apply_transition(
                    contract,
                    trigger,
                    actor_role="DRIVER",
                    actor_name=payload.actor_name or (contract.vehicle.driver_name if contract.vehicle else None),
                    reason=payload.note or ("Đồng ý thương lượng hủy" if payload.accept else "Từ chối thương lượng hủy"),
                )
            except InvalidBookingTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            if payload.accept:
                contract.refund_amount = min(contract.deposit_amount, payload.refund_amount)
                contract.cancelled_by = "CUSTOMER"
                contract.cancelled_at = datetime.now()
                self._notify_waitlist_if_freed(
                    contract.vehicle_id,
                    freed_start=contract.start_datetime,
                    freed_end=contract.expected_end_datetime,
                )
                msg_text = (
                    f"[Đã đồng ý hủy cuốc] Mức hoàn cọc chốt: {int(contract.refund_amount):,}đ. "
                    f"{payload.note}"
                )
            else:
                msg_text = f"[Từ chối hủy cuốc] {payload.note or 'Giữ nguyên lịch hẹn nhận xe.'}"

            self.contract_dal.update(contract)
            self.contract_dal.add_state_log(c_log)
            self.contract_dal.add_message(
                ContractMessage(
                    contract_id=contract.id,
                    sender_role="DRIVER",
                    sender_name=payload.actor_name or contract.vehicle.driver_name or "Chủ xe / Tài xế",
                    message=msg_text,
                    proposed_refund_amount=payload.refund_amount if payload.accept else None,
                )
            )
            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=contract.customer_id,
                category="BOOKING_STATE",
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                title=f"Phản hồi thương lượng hủy ({contract.contract_code})",
                message=msg_text,
            )
        return self.contract_dal.get_detailed(contract.id)

    def post_contract_message(
        self, contract_id: int, payload: ContractMessageCreate
    ) -> ContractMessage:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        role_up = payload.sender_role.upper()
        with transaction_scope(self.db):
            msg = self.contract_dal.add_message(
                ContractMessage(
                    contract_id=contract_id,
                    sender_role=role_up,
                    sender_name=payload.sender_name,
                    message=payload.message,
                    proposed_refund_amount=payload.proposed_refund_amount,
                )
            )
            # Thông báo tin nhắn mới cho phía còn lại
            if role_up == "CUSTOMER" and contract.vehicle and contract.vehicle.driver_id:
                self.notif_dal.push(
                    recipient_role="DRIVER",
                    recipient_id=contract.vehicle.driver_id,
                    category="MESSAGE",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Tin nhắn mới từ khách ({contract.contract_code})",
                    message=f"{payload.sender_name}: {payload.message[:120]}",
                )
            elif role_up in ("DRIVER", "ADMIN"):
                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=contract.customer_id,
                    category="MESSAGE",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Tin nhắn mới từ {payload.sender_name} ({contract.contract_code})",
                    message=payload.message[:120],
                )
            return msg

    # -------------------------------------------------------------------------
    # 9. Quyết toán & Nghiệm thu trả xe (`ACTIVE -> COMPLETED`)
    # -------------------------------------------------------------------------
    def _to_extra_fee_preview(self, settlement: SettlementResult) -> ExtraFeePreview:
        return ExtraFeePreview(
            rental_days=settlement.rental_days,
            extra_days=settlement.extra_days,
            extra_days_charge=settlement.extra_days_charge,
            late_hours=settlement.late_hours,
            overtime_rounded_to_day=settlement.overtime_rounded_to_day,
            overtime_hour_charge=settlement.overtime_hour_charge,
            driven_km=settlement.driven_km,
            allowed_km=settlement.allowed_km,
            extra_km=settlement.extra_km,
            extra_km_charge=settlement.extra_km_charge,
            late_fee_charge=settlement.late_fee_charge,
            fuel_missing_percent=settlement.fuel_missing_percent,
            fuel_fee_charge=settlement.fuel_fee_charge,
            damage_fee_charge=settlement.damage_fee_charge,
            cleaning_fee_charge=settlement.cleaning_fee_charge,
            early_return_unused_days=settlement.early_return_unused_days,
            early_return_fee=settlement.early_return_fee,
            total_extra_fee=settlement.total_extra_fee,
            total_amount=settlement.total_amount,
            deposit_amount=settlement.deposit_amount,
            amount_due_on_return=settlement.amount_due_on_return,
            additional_payment_required=settlement.additional_payment_required,
            excess_deposit_refund=settlement.excess_deposit_refund,
            breakdown_lines=[
                {"code": b.code, "label": b.label, "amount": b.amount, "kind": b.kind}
                for b in settlement.breakdown_lines
            ],
        )

    def preview_return_fees(
        self, contract_id: int, payload: ReturnVehicleRequest
    ) -> ExtraFeePreview:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hợp đồng.")
        if contract.status != ContractStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Hợp đồng này chưa giao xe hoặc đã kết thúc.",
            )
        policies = self.policy_dal.get_policy_map()
        settlement = compute_settlement(contract, contract.vehicle, payload, policies=policies)
        return self._to_extra_fee_preview(settlement)

    def return_vehicle_and_checkout(
        self, contract_id: int, payload: ReturnVehicleRequest
    ) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hợp đồng.")
        if not BookingStateMachine.can_transition(contract.status, BookingTrigger.COMPLETE_TRIP):
            cur_vi = CONTRACT_STATUS_VI.get(contract.status.value, "hiện tại")
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Không thể nghiệm thu trả xe khi đơn đang ở bước '{cur_vi}'.",
            )

        policies = self.policy_dal.get_policy_map()
        settlement = compute_settlement(contract, contract.vehicle, payload, policies=policies)

        v_trigger = (
            VehicleTrigger.RETURN_NEED_MAINTENANCE
            if payload.need_maintenance
            else VehicleTrigger.RETURN_GOOD
        )

        with transaction_scope(self.db):
            vehicle = self.vehicle_dal.get_for_update(contract.vehicle_id)
            try:
                v_log = VehicleStateMachine.apply_transition(
                    vehicle,
                    v_trigger,
                    note=f"Trả xe & quyết toán hợp đồng {contract.contract_code}",
                )
                _, _, c_log = BookingStateMachine.apply_transition(
                    contract,
                    BookingTrigger.COMPLETE_TRIP,
                    actor_role="DRIVER",
                    reason=payload.return_notes or "Hoàn tất nghiệm thu trả xe & quyết toán",
                )
            except (InvalidStateTransitionError, InvalidBookingTransitionError) as exc:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))

            now = datetime.now()
            contract.actual_return_date = payload.actual_return_date
            contract.actual_return_at = now
            contract.return_odometer = payload.return_odometer
            contract.return_fuel_percent = payload.return_fuel_percent
            contract.return_notes = payload.return_notes
            if payload.return_photos:
                contract.return_photos = json.dumps(payload.return_photos)

            contract.late_hours = settlement.late_hours
            contract.extra_km_charge = settlement.extra_km_charge
            contract.late_fee_charge = settlement.late_fee_charge
            contract.fuel_fee_charge = settlement.fuel_fee_charge
            contract.damage_fee_charge = settlement.damage_fee_charge
            contract.cleaning_fee_charge = settlement.cleaning_fee_charge
            contract.total_extra_fee = settlement.total_extra_fee
            contract.total_amount = settlement.total_amount
            contract.amount_due_on_return = settlement.amount_due_on_return
            contract.settlement_breakdown_json = json.dumps(settlement.to_dict(), ensure_ascii=False)

            self.contract_dal.update(contract)
            self.contract_dal.add_state_log(c_log)

            vehicle.current_odometer = payload.return_odometer
            vehicle.trips_count += 1
            self.vehicle_dal.update(vehicle)
            self.vehicle_dal.add_state_log(v_log)

            if payload.need_maintenance:
                self.vehicle_dal.add_maintenance_record(
                    MaintenanceRecord(
                        vehicle_id=vehicle.id,
                        description=payload.maintenance_description or "Bảo trì sau khi trả xe",
                        cost=payload.damage_fee,
                        start_date=payload.actual_return_date,
                        is_completed=False,
                    )
                )

            self.notif_dal.push(
                recipient_role="CUSTOMER",
                recipient_id=contract.customer_id,
                category="BOOKING_STATE",
                contract_id=contract.id,
                vehicle_id=vehicle.id,
                title=f"Quyết toán hoàn tất ({contract.contract_code})",
                message="Chuyến xe đã kết thúc. Hãy để lại đánh giá trải nghiệm chuyến đi của bạn!",
            )

            if settlement.early_return_unused_days > 0:
                self._notify_waitlist_if_freed(
                    vehicle.id,
                    freed_start=now,
                    freed_end=contract.expected_end_datetime,
                )

        return self.contract_dal.get_detailed(contract.id)

    # -------------------------------------------------------------------------
    # 10. Đánh giá 2 chiều sau COMPLETED (mỗi bên 1 lần, có hạn thời gian - Giai đoạn 2.7)
    # -------------------------------------------------------------------------
    def submit_two_way_review(
        self,
        contract_id: int,
        payload: ContractReviewCreateRequest,
        now: Optional[datetime] = None,
    ) -> Review:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        if contract.status != ContractStatus.COMPLETED:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Chỉ được gửi đánh giá sau khi chuyến đi đã trả xe và hoàn tất quyết toán.",
            )

        role = payload.reviewer_role.strip().upper()
        if role == "DRIVER":
            role = "OWNER"
        if role not in ("CUSTOMER", "OWNER"):
            raise HTTPException(status_code=400, detail="Vai trò người đánh giá không hợp lệ.")

        eval_now = now or datetime.now()
        window_days = int(self.policy_dal.get_float("review_window_days") or 14)
        completed_at = contract.actual_return_at or contract.created_at
        if eval_now > completed_at + timedelta(days=window_days):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Đã quá thời hạn {window_days} ngày để gửi đánh giá cho chuyến đi này.",
            )

        if self.vehicle_dal.get_review_by_contract_and_role(contract.id, role):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bạn đã gửi đánh giá cho hợp đồng này rồi (mỗi bên chỉ đánh giá 1 lần).",
            )

        with transaction_scope(self.db):
            target_cid = contract.customer_id if role == "OWNER" else None
            author_uname = payload.author_username
            author_avt = payload.author_avatar_url
            if not author_uname:
                if role == "CUSTOMER":
                    acc = self.auth_dal.get_account_by_customer_id(contract.customer_id)
                    if acc:
                        author_uname = acc.username
                        author_avt = author_avt or acc.avatar_url
                elif contract.vehicle and contract.vehicle.driver_id:
                    acc = self.auth_dal.get_account_by_driver_id(contract.vehicle.driver_id)
                    if acc:
                        author_uname = acc.username
                        author_avt = author_avt or acc.avatar_url

            review = Review(
                vehicle_id=contract.vehicle_id,
                contract_id=contract.id,
                reviewer_role=role,
                target_customer_id=target_cid,
                author_name=payload.author_name,
                author_username=author_uname,
                author_avatar_url=author_avt,
                rating=payload.rating,
                comment=payload.comment,
                created_at=eval_now,
            )
            self.vehicle_dal.add_review(review)

            if role == "CUSTOMER":
                vehicle = self.vehicle_dal.get_by_id(contract.vehicle_id)
                if vehicle:
                    vehicle.rating = self.vehicle_dal.compute_average_rating(vehicle.id)
                    self.vehicle_dal.update(vehicle)
                    if vehicle.driver_id:
                        self.notif_dal.push(
                            recipient_role="DRIVER",
                            recipient_id=vehicle.driver_id,
                            category="BOOKING_STATE",
                            contract_id=contract.id,
                            vehicle_id=vehicle.id,
                            title=f"Khách hàng vừa đánh giá {payload.rating}★ ({contract.contract_code})",
                            message=payload.comment[:140],
                        )
            else:
                customer = self.auth_dal.get_customer_by_id(contract.customer_id)
                if customer:
                    customer.rating_as_renter = self.vehicle_dal.compute_customer_average_rating(
                        customer.id
                    )
                    self.auth_dal.update_customer(customer)
                    self.notif_dal.push(
                        recipient_role="CUSTOMER",
                        recipient_id=customer.id,
                        category="BOOKING_STATE",
                        contract_id=contract.id,
                        vehicle_id=contract.vehicle_id,
                        title=f"Chủ xe vừa đánh giá bạn {payload.rating}★ ({contract.contract_code})",
                        message=payload.comment[:140],
                    )
            return review
