from datetime import date, datetime, time, timedelta
import json
from typing import Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import transaction_scope
from app.dal.auth_dal import AuthDAL
from app.dal.contract_dal import ContractDAL, CustomerDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import (
    ContractMessage,
    Customer,
    MaintenanceRecord,
    RentalContract,
)
from app.models.enums import ContractStatus, VehicleStatus
from app.schemas.schemas import (
    BookingApprovalRequest,
    BookingRejectionRequest,
    CancelContractRequest,
    ContractCreateRequest,
    ContractMessageCreate,
    DepositConfirmRequest,
    DepositSubmitRequest,
    ExtraFeePreview,
    HandoverConfirmRequest,
    QuoteRequest,
    ResolveNegotiationRequest,
    ReturnVehicleRequest,
)
from app.services.cancellation import RefundQuote, compute_refund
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
    Tầng dịch vụ điều phối toàn bộ nghiệp vụ đặt xe, duyệt đơn, đặt cọc, bàn giao, hủy đơn & quyết toán:
    - Mọi thao tác ghi nhiều bảng nằm trong duy nhất 1 `transaction_scope` (rollback toàn bộ nếu có lỗi).
    - Chống đặt trùng lịch bằng `BEGIN IMMEDIATE` (SQLite) và `SELECT ... FOR UPDATE` (PostgreSQL).
    - Mọi thay đổi trạng thái đi qua `BookingStateMachine` & `VehicleStateMachine` kèm ghi log chuyển đổi.
    """

    def __init__(self, db: Session):
        self.db = db
        self.vehicle_dal = VehicleDAL(db)
        self.customer_dal = CustomerDAL(db)
        self.contract_dal = ContractDAL(db)
        self.policy_dal = PolicyDAL(db)
        self.promo_dal = PromoDAL(db)
        self.auth_dal = AuthDAL(db)

    # -------------------------------------------------------------------------
    # 1. Tự động hết hạn đơn quá hạn duyệt / quá hạn cọc (Lazy + Periodic Sweep)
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

                if was_holding_slot:
                    self.contract_dal.notify_first_waitlist(
                        contract.vehicle_id,
                        freed_start=contract.start_datetime,
                        freed_end=contract.expected_end_datetime,
                    )
        return expired_count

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
                include_insurance=payload.include_insurance,
                delivery_distance_km=payload.delivery_distance_km,
                promo_code=payload.promo_code,
            ),
            policies=policies,
            calendar_map=cal_map,
            promo=promo,
        )

    # -------------------------------------------------------------------------
    # 3. Tạo đơn đặt xe + Chống đặt trùng lịch trong CÙNG 1 transaction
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

        # Dọn các đơn quá hạn trước khi mở transaction khóa ghi
        self.expire_overdue_contracts()

        # Bước kiểm tra trùng lịch + tính giá + INSERT đơn + ghi log nằm trọn trong 1 transaction khóa ghi
        with transaction_scope(self.db, immediate=True):
            vehicle = self.vehicle_dal.get_for_update(payload.vehicle_id)
            if not vehicle:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")

            if vehicle.status == VehicleStatus.MAINTENANCE:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Xe đang bảo trì, không thể đặt thuê.",
                )

            # Kiểm tra ngày chủ xe chủ động chặn trên CarCalendar
            blocked_dates = self.vehicle_dal.list_blocked_dates(
                vehicle.id, payload.start_date, payload.expected_end_date
            )
            if blocked_dates:
                blocked_str = ", ".join(d.strftime("%d/%m/%Y") for d in blocked_dates[:3])
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Chủ xe đã chặn lịch bận vào ngày {blocked_str}. Vui lòng chọn khung giờ khác.",
                )

            # Kiểm tra chồng lấn với các đơn đang giữ lịch cứng
            if self.contract_dal.has_overlapping_active_contract(vehicle.id, start_dt, end_dt):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        "Xe đã có đơn giữ lịch trùng khoảng ngày giờ này. "
                        "Bạn có thể chọn khung giờ nối tiếp hoặc đăng ký vào Hàng chờ."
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

            customer = self.customer_dal.get_by_phone(payload.customer_phone)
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

            # Xác định trạng thái khởi tạo theo cấu hình xe & người tạo
            if payload.auto_handover:
                # Admin lập hợp đồng giao xe trực tiếp tại bãi: đi đúng qua CONFIRMED -> ACTIVE + AVAILABLE -> RENTED
                initial_status = ContractStatus.CONFIRMED
                approval_deadline = None
                deposit_deadline = None
            elif not vehicle.instant_book:
                # Xe tắt "Đặt xe nhanh": vào REQUESTED chờ chủ xe duyệt (chưa thu cọc, chưa khóa cứng lịch)
                initial_status = ContractStatus.REQUESTED
                approval_deadline = now + timedelta(minutes=approval_timeout_min)
                deposit_deadline = None
            elif has_proof:
                # Xe bật "Đặt xe nhanh" và khách đã đính kèm ảnh biên lai chuyển khoản cọc
                initial_status = ContractStatus.DEPOSIT_SUBMITTED
                approval_deadline = None
                deposit_deadline = None
            else:
                # Xe bật "Đặt xe nhanh", khách giữ chỗ trước và chuyển cọc trong thời hạn quy định
                initial_status = ContractStatus.AWAITING_DEPOSIT
                approval_deadline = None
                deposit_deadline = now + timedelta(minutes=deposit_timeout_min)

            contract = RentalContract(
                contract_code=code,
                vehicle_id=vehicle.id,
                customer_id=customer.id,
                rental_type=payload.rental_type,
                pricing_mode=payload.pricing_mode,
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
                collateral_type=payload.collateral_type,
                deposit_amount=quote.deposit_amount,
                remaining_amount_on_pickup=quote.remaining_amount_on_pickup,
                deposit_proof_image_url=payload.deposit_proof_image_url if vehicle.instant_book else None,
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

            # Nếu Admin giao xe ngay tại bãi (`auto_handover=True`): đồng bộ CONFIRMED -> ACTIVE & AVAILABLE -> RENTED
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

            contract_id = contract.id

        return self.contract_dal.get_detailed(contract_id)

    # -------------------------------------------------------------------------
    # 4. Chủ xe duyệt / từ chối đơn REQUESTED (khi xe tắt Đặt xe nhanh)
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
                    detail="Khung giờ này đã có đơn khác giữ lịch. Không thể duyệt đơn này.",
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

            # Tự động từ chối các đơn REQUESTED khác bị chồng lấn cùng khung giờ trên cùng xe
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

            if was_holding:
                self.contract_dal.notify_first_waitlist(
                    contract.vehicle_id,
                    freed_start=contract.start_datetime,
                    freed_end=contract.expected_end_datetime,
                )

        return self.contract_dal.get_detailed(contract_id)

    # -------------------------------------------------------------------------
    # 5. Khách gửi bill cọc (`AWAITING_DEPOSIT -> DEPOSIT_SUBMITTED`) & Chủ xe xác nhận (`-> CONFIRMED`)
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

        return self.contract_dal.get_detailed(contract_id)

    def confirm_deposit(
        self, contract_id: int, payload: Optional[DepositConfirmRequest] = None
    ) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        actor_role = payload.actor_role if payload else "DRIVER"
        actor_name = payload.actor_name if payload else None
        note = (payload.note if payload else None) or "Chủ xe xác nhận đã nhận đủ tiền cọc giữ chỗ."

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

        return self.contract_dal.get_detailed(contract.id)

    # -------------------------------------------------------------------------
    # 6. Bàn giao xe tại chỗ: chỉ `CONFIRMED -> ACTIVE` mới kéo xe `AVAILABLE -> RENTED`
    # -------------------------------------------------------------------------
    def confirm_handover(self, contract_id: int, payload: HandoverConfirmRequest) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")

        if not BookingStateMachine.can_transition(contract.status, BookingTrigger.START_TRIP):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Không thể bàn giao xe khi đơn đang ở trạng thái '{contract.status.value}'. "
                    "Đơn phải được xác nhận cọc (CONFIRMED) trước khi bàn giao xe."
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

            # Khi đủ xác nhận 2 bên (hoặc Admin chốt): đồng bộ nguyên tử CONFIRMED -> ACTIVE & AVAILABLE -> RENTED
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

            self.contract_dal.update(contract)
        return self.contract_dal.get_detailed(contract.id)

    # -------------------------------------------------------------------------
    # 7. Chính sách hủy theo mốc thời gian & Thương lượng hủy song song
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

                if was_holding:
                    self.contract_dal.notify_first_waitlist(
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
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Chế độ hủy phải là IMMEDIATE hoặc NEGOTIATE.",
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
                self.contract_dal.notify_first_waitlist(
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
        return self.contract_dal.get_detailed(contract.id)

    def post_contract_message(
        self, contract_id: int, payload: ContractMessageCreate
    ) -> ContractMessage:
        contract = self.contract_dal.get_by_id(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        with transaction_scope(self.db):
            return self.contract_dal.add_message(
                ContractMessage(
                    contract_id=contract_id,
                    sender_role=payload.sender_role.upper(),
                    sender_name=payload.sender_name,
                    message=payload.message,
                    proposed_refund_amount=payload.proposed_refund_amount,
                )
            )

    # -------------------------------------------------------------------------
    # 8. Quyết toán & Nghiệm thu trả xe (`ACTIVE -> COMPLETED` + `RENTED -> AVAILABLE | MAINTENANCE`)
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
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Không thể nghiệm thu trả xe khi đơn đang ở trạng thái '{contract.status.value}'.",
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

            contract.actual_return_date = payload.actual_return_date
            contract.actual_return_at = datetime.now()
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

            # Nếu trả xe sớm giải phóng ngày còn lại -> thông báo Hàng chờ
            if settlement.early_return_unused_days > 0:
                self.contract_dal.notify_first_waitlist(
                    vehicle.id,
                    freed_start=contract.actual_return_at,
                    freed_end=contract.expected_end_datetime,
                )

        return self.contract_dal.get_detailed(contract.id)
