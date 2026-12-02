from datetime import date, datetime, time
import json
import math
from typing import Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import transaction_scope
from app.dal.contract_dal import ContractDAL, CustomerDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import (
    ContractMessage,
    Customer,
    MaintenanceRecord,
    PromoCode,
    RentalContract,
    Vehicle,
    VehicleStateLog,
)
from app.models.enums import ContractStatus, PricingMode, RentalType, VehicleStatus
from app.schemas.schemas import (
    CancelContractRequest,
    ContractCreateRequest,
    ContractMessageCreate,
    ExtraFeePreview,
    HandoverConfirmRequest,
    ResolveNegotiationRequest,
    ReturnVehicleRequest,
)
from app.state_machine.vehicle_sm import (
    InvalidStateTransitionError,
    VehicleStateMachine,
    VehicleTrigger,
)

FUEL_PENALTY_PER_10_PERCENT = 150000.0


def _combine_date_time(d: date, hm: str) -> datetime:
    try:
        parts = hm.strip().split(":")
        return datetime.combine(d, time(int(parts[0]), int(parts[1])))
    except Exception:
        return datetime.combine(d, time(8, 0))


class RentalService:
    def __init__(self, db: Session):
        self.db = db
        self.vehicle_dal = VehicleDAL(db)
        self.customer_dal = CustomerDAL(db)
        self.contract_dal = ContractDAL(db)

    @staticmethod
    def calculate_base_fees(
        vehicle: Vehicle,
        rental_type: RentalType,
        pricing_mode: PricingMode,
        start_date: date,
        expected_end_date: date,
        include_insurance: bool = True,
        delivery_distance_km: int = 0,
    ) -> Tuple[float, float, float, float, int]:
        rental_days = max(1, (expected_end_date - start_date).days + 1)

        if pricing_mode == PricingMode.MONTHLY:
            months = max(1, math.ceil(rental_days / 30))
            base_rental_fee = vehicle.monthly_rate * months
        else:
            base_rental_fee = vehicle.daily_rate * rental_days

        driver_fee = 0.0
        if rental_type == RentalType.WITH_DRIVER:
            daily_driver = vehicle.driver_daily_fee if vehicle.driver_daily_fee > 0 else 500000.0
            driver_fee = daily_driver * rental_days

        insurance_fee = (vehicle.insurance_daily_fee * rental_days) if include_insurance else 0.0

        delivery_fee = 0.0
        if delivery_distance_km > vehicle.delivery_free_km and vehicle.delivery_available:
            billable_km = delivery_distance_km - vehicle.delivery_free_km
            delivery_fee = billable_km * vehicle.delivery_fee_per_km

        return base_rental_fee, driver_fee, insurance_fee, delivery_fee, rental_days

    @staticmethod
    def calculate_extra_fees(
        contract: RentalContract,
        vehicle: Vehicle,
        payload: ReturnVehicleRequest,
    ) -> ExtraFeePreview:
        planned_days = max(1, (contract.expected_end_date - contract.start_date).days + 1)
        actual_days = max(1, (payload.actual_return_date - contract.start_date).days + 1)

        extra_days = max(0, (payload.actual_return_date - contract.expected_end_date).days)
        extra_days_charge = extra_days * vehicle.daily_rate
        late_fee_charge = extra_days_charge + (payload.late_hours * vehicle.late_hour_fee)

        if payload.return_odometer < contract.handover_odometer:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Số km khi trả xe không thể nhỏ hơn số km lúc giao xe.",
            )
        driven_km = payload.return_odometer - contract.handover_odometer
        effective_days = max(planned_days, actual_days)
        allowed_km = effective_days * vehicle.daily_km_limit
        extra_km = max(0, driven_km - allowed_km)
        extra_km_charge = extra_km * vehicle.extra_km_fee

        fuel_diff = max(0, contract.handover_fuel_percent - payload.return_fuel_percent)
        fuel_fee_charge = math.ceil(fuel_diff / 10) * FUEL_PENALTY_PER_10_PERCENT if fuel_diff > 0 else 0.0

        damage_fee_charge = payload.damage_fee
        cleaning_fee_charge = payload.cleaning_fee

        # Hỗ trợ tính tiền nếu trả xe SỚM hơn dự kiến
        if payload.actual_return_date < contract.expected_end_date and contract.pricing_mode == PricingMode.DAILY:
            unused_days = (contract.expected_end_date - payload.actual_return_date).days
            actual_base = actual_days * vehicle.daily_rate
            early_return_fee = unused_days * vehicle.daily_rate * 0.2  # phụ phí 20% số ngày chưa dùng
            adjusted_base = actual_base + early_return_fee
        else:
            adjusted_base = contract.base_rental_fee

        total_extra_fee = (
            extra_km_charge
            + late_fee_charge
            + fuel_fee_charge
            + damage_fee_charge
            + cleaning_fee_charge
        )
        base_subtotal = (
            adjusted_base
            + contract.driver_fee
            + contract.insurance_fee
            + contract.delivery_fee
            - contract.discount_amount
        )
        total_amount = max(0.0, base_subtotal) + total_extra_fee
        amount_due_on_return = total_amount - contract.deposit_amount

        return ExtraFeePreview(
            rental_days=actual_days if payload.actual_return_date < contract.expected_end_date else effective_days,
            extra_days_charge=extra_days_charge,
            driven_km=driven_km,
            allowed_km=allowed_km,
            extra_km=extra_km,
            extra_km_charge=extra_km_charge,
            late_fee_charge=late_fee_charge,
            fuel_fee_charge=fuel_fee_charge,
            damage_fee_charge=damage_fee_charge,
            cleaning_fee_charge=cleaning_fee_charge,
            total_extra_fee=total_extra_fee,
            total_amount=total_amount,
            deposit_amount=contract.deposit_amount,
            amount_due_on_return=amount_due_on_return,
        )

    def _resolve_promo_discount(self, promo_code_str: str | None, subtotal: float) -> Tuple[str | None, float]:
        if not promo_code_str or not promo_code_str.strip():
            return None, 0.0
        code_clean = promo_code_str.strip().upper()
        promo = self.db.execute(
            select(PromoCode).where(PromoCode.code == code_clean, PromoCode.is_active.is_(True))
        ).scalar_one_or_none()
        if not promo:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Mã giảm giá '{code_clean}' không hợp lệ hoặc đã hết hạn.",
            )
        discount = subtotal * (promo.discount_percent / 100.0)
        if promo.max_discount_amount > 0:
            discount = min(discount, promo.max_discount_amount)
        return code_clean, discount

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

        vehicle = self.vehicle_dal.get_by_id(payload.vehicle_id)
        if not vehicle:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy xe.")

        if vehicle.status == VehicleStatus.MAINTENANCE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Xe đang bảo trì, không thể đặt thuê.",
            )

        if self.contract_dal.has_overlapping_active_contract(vehicle.id, start_dt, end_dt):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Xe đã có người đặt/thuê trùng khoảng ngày giờ này. Bạn có thể chọn khung giờ nối tiếp hoặc đăng ký vào Hàng chờ.",
            )

        base_rental_fee, driver_fee, insurance_fee, delivery_fee, _ = self.calculate_base_fees(
            vehicle=vehicle,
            rental_type=payload.rental_type,
            pricing_mode=payload.pricing_mode,
            start_date=payload.start_date,
            expected_end_date=payload.expected_end_date,
            include_insurance=payload.include_insurance,
            delivery_distance_km=payload.delivery_distance_km,
        )

        subtotal = base_rental_fee + driver_fee + insurance_fee + delivery_fee
        promo_code, discount_amount = self._resolve_promo_discount(payload.promo_code, subtotal)
        total_amount = max(0.0, subtotal - discount_amount)
        deposit_amount = payload.deposit_amount if payload.deposit_amount > 0 else round(total_amount * 0.3)

        # Nếu Admin gọi auto_handover=True và xe đang AVAILABLE -> chuyển luôn ACTIVE + RENTED
        if payload.auto_handover:
            try:
                next_vehicle_status = VehicleStateMachine.transition(
                    vehicle.status, VehicleTrigger.START_RENTAL
                )
            except InvalidStateTransitionError as exc:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        with transaction_scope(self.db):
            customer = self.customer_dal.get_by_phone(payload.customer_phone)
            if not customer:
                customer = Customer(
                    full_name=payload.customer_name,
                    phone=payload.customer_phone,
                    id_card=payload.customer_id_card,
                    driver_license=payload.customer_driver_license,
                )
                self.customer_dal.create(customer)

            handover_odo = (
                payload.handover_odometer
                if payload.handover_odometer is not None
                else vehicle.current_odometer
            )
            code = f"HD-{datetime.now().strftime('%Y%m%d%H%M%S')}-{vehicle.id}"
            now = datetime.now()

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
                actual_handover_at=now if payload.auto_handover else None,
                base_rental_fee=base_rental_fee,
                driver_fee=driver_fee,
                insurance_fee=insurance_fee,
                delivery_address=payload.delivery_address,
                delivery_distance_km=payload.delivery_distance_km,
                delivery_fee=delivery_fee,
                promo_code=promo_code,
                discount_amount=discount_amount,
                collateral_type=payload.collateral_type,
                deposit_amount=deposit_amount,
                deposit_proof_image_url=payload.deposit_proof_image_url,
                deposit_confirmed=bool(payload.auto_handover),
                handover_odometer=handover_odo,
                handover_fuel_percent=payload.handover_fuel_percent,
                handover_notes=payload.handover_notes,
                customer_handover_confirmed=bool(payload.auto_handover),
                owner_handover_confirmed=bool(payload.auto_handover),
                total_extra_fee=0.0,
                total_amount=total_amount,
                amount_due_on_return=total_amount - deposit_amount,
                status=ContractStatus.ACTIVE if payload.auto_handover else ContractStatus.PENDING_HANDOVER,
            )
            self.contract_dal.create(contract)

            if payload.auto_handover:
                prev_status = vehicle.status
                vehicle.status = next_vehicle_status
                vehicle.current_odometer = handover_odo
                self.vehicle_dal.update(vehicle)
                self.vehicle_dal.add_state_log(
                    VehicleStateLog(
                        vehicle_id=vehicle.id,
                        from_status=prev_status,
                        to_status=next_vehicle_status,
                        trigger=VehicleTrigger.START_RENTAL.value,
                        note=f"Giao xe ngay theo hợp đồng {code} ({customer.full_name})",
                    )
                )

        return self.contract_dal.get_detailed(contract.id)

    def confirm_deposit(self, contract_id: int) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        with transaction_scope(self.db):
            contract.deposit_confirmed = True
            self.contract_dal.update(contract)
        return self.contract_dal.get_detailed(contract.id)

    def confirm_handover(self, contract_id: int, payload: HandoverConfirmRequest) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        is_unstarted_active = (
            contract.status == ContractStatus.ACTIVE and contract.actual_handover_at is None
        )
        if contract.status not in (
            ContractStatus.PENDING_HANDOVER,
            ContractStatus.NEGOTIATING_CANCEL,
        ) and not is_unstarted_active:
            raise HTTPException(status_code=400, detail="Hợp đồng không ở trạng thái chờ nhận xe.")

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

            # Khi 2 bên cùng xác nhận tại chỗ (hoặc Admin chốt) -> bắt đầu chạy đồng hồ & State Machine RENTED
            if contract.customer_handover_confirmed and contract.owner_handover_confirmed:
                vehicle = contract.vehicle
                prev_status = vehicle.status
                if vehicle.status == VehicleStatus.AVAILABLE:
                    next_status = VehicleStateMachine.transition(
                        vehicle.status, VehicleTrigger.START_RENTAL
                    )
                    vehicle.status = next_status
                    self.vehicle_dal.add_state_log(
                        VehicleStateLog(
                            vehicle_id=vehicle.id,
                            from_status=prev_status,
                            to_status=next_status,
                            trigger=VehicleTrigger.START_RENTAL.value,
                            note=f"2 bên xác nhận nhận xe tại chỗ — HĐ {contract.contract_code}",
                        )
                    )
                contract.status = ContractStatus.ACTIVE
                contract.actual_handover_at = datetime.now()
                vehicle.current_odometer = contract.handover_odometer
                self.vehicle_dal.update(vehicle)

            self.contract_dal.update(contract)
        return self.contract_dal.get_detailed(contract.id)

    def cancel_contract(self, contract_id: int, payload: CancelContractRequest) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        is_unstarted_active = (
            contract.status == ContractStatus.ACTIVE and contract.actual_handover_at is None
        )
        if contract.status not in (
            ContractStatus.PENDING_HANDOVER,
            ContractStatus.NEGOTIATING_CANCEL,
        ) and not is_unstarted_active:
            raise HTTPException(
                status_code=400,
                detail="Xe đã bàn giao và đang chạy, không thể hủy cuốc. Vui lòng thực hiện quy trình Trả xe & Quyết toán.",
            )

        mode = payload.mode.upper()
        with transaction_scope(self.db):
            if mode == "IMMEDIATE":
                contract.status = ContractStatus.CANCELLED
                contract.cancel_mode = "IMMEDIATE"
                contract.cancel_reason = payload.reason
                contract.refund_amount = 0.0  # Hủy ngay mất 100% cọc
                contract.cancelled_at = datetime.now()
                if contract.vehicle and contract.vehicle.status == VehicleStatus.RENTED:
                    contract.vehicle.status = VehicleStatus.AVAILABLE
                    self.vehicle_dal.update(contract.vehicle)
                self.contract_dal.update(contract)
                self.contract_dal.notify_first_waitlist(contract.vehicle_id)
            elif mode == "NEGOTIATE":
                contract.status = ContractStatus.NEGOTIATING_CANCEL
                contract.cancel_mode = "NEGOTIATED"
                contract.cancel_reason = payload.reason
                self.contract_dal.update(contract)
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
                raise HTTPException(status_code=400, detail="Chế độ hủy phải là IMMEDIATE hoặc NEGOTIATE.")

        return self.contract_dal.get_detailed(contract.id)

    def resolve_negotiation(self, contract_id: int, payload: ResolveNegotiationRequest) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Không tìm thấy hợp đồng.")
        if contract.status != ContractStatus.NEGOTIATING_CANCEL:
            raise HTTPException(status_code=400, detail="Hợp đồng không ở trạng thái đang thương lượng hủy.")

        with transaction_scope(self.db):
            if payload.accept:
                contract.status = ContractStatus.CANCELLED
                contract.refund_amount = min(contract.deposit_amount, payload.refund_amount)
                contract.cancelled_at = datetime.now()
                if contract.vehicle and contract.vehicle.status == VehicleStatus.RENTED:
                    contract.vehicle.status = VehicleStatus.AVAILABLE
                    self.vehicle_dal.update(contract.vehicle)
                self.contract_dal.notify_first_waitlist(contract.vehicle_id)
                msg_text = (
                    f"[Đã đồng ý hủy cuốc] Mức hoàn cọc chốt: {int(contract.refund_amount):,}đ. "
                    f"{payload.note}"
                )
            else:
                contract.status = ContractStatus.PENDING_HANDOVER
                msg_text = f"[Từ chối hủy cuốc] {payload.note or 'Giữ nguyên lịch hẹn nhận xe.'}"

            self.contract_dal.update(contract)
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

    def post_contract_message(self, contract_id: int, payload: ContractMessageCreate) -> ContractMessage:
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

    def preview_return_fees(self, contract_id: int, payload: ReturnVehicleRequest) -> ExtraFeePreview:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hợp đồng.")
        if contract.status != ContractStatus.ACTIVE:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Hợp đồng này chưa giao xe hoặc đã kết thúc.")
        return self.calculate_extra_fees(contract, contract.vehicle, payload)

    def return_vehicle_and_checkout(
        self, contract_id: int, payload: ReturnVehicleRequest
    ) -> RentalContract:
        contract = self.contract_dal.get_detailed(contract_id)
        if not contract:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy hợp đồng.")
        if contract.status != ContractStatus.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Hợp đồng chưa bàn giao xe hoặc đã quyết toán trước đó.",
            )

        vehicle = contract.vehicle
        trigger = (
            VehicleTrigger.RETURN_NEED_MAINTENANCE
            if payload.need_maintenance
            else VehicleTrigger.RETURN_GOOD
        )
        try:
            next_status = VehicleStateMachine.transition(vehicle.status, trigger)
        except InvalidStateTransitionError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        fee_summary = self.calculate_extra_fees(contract, vehicle, payload)

        with transaction_scope(self.db):
            contract.actual_return_date = payload.actual_return_date
            contract.actual_return_at = datetime.now()
            contract.return_odometer = payload.return_odometer
            contract.return_fuel_percent = payload.return_fuel_percent
            contract.return_notes = payload.return_notes
            if payload.return_photos:
                contract.return_photos = json.dumps(payload.return_photos)
            contract.late_hours = payload.late_hours
            contract.extra_km_charge = fee_summary.extra_km_charge
            contract.late_fee_charge = fee_summary.late_fee_charge
            contract.fuel_fee_charge = fee_summary.fuel_fee_charge
            contract.damage_fee_charge = fee_summary.damage_fee_charge
            contract.cleaning_fee_charge = fee_summary.cleaning_fee_charge
            contract.total_extra_fee = fee_summary.total_extra_fee
            contract.total_amount = fee_summary.total_amount
            contract.amount_due_on_return = fee_summary.amount_due_on_return
            contract.status = ContractStatus.COMPLETED
            self.contract_dal.update(contract)

            prev_status = vehicle.status
            vehicle.status = next_status
            vehicle.current_odometer = payload.return_odometer
            vehicle.trips_count += 1
            self.vehicle_dal.update(vehicle)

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

            self.vehicle_dal.add_state_log(
                VehicleStateLog(
                    vehicle_id=vehicle.id,
                    from_status=prev_status,
                    to_status=next_status,
                    trigger=trigger.value,
                    note=f"Trả xe & thanh toán hợp đồng {contract.contract_code}",
                )
            )

        return self.contract_dal.get_detailed(contract.id)
