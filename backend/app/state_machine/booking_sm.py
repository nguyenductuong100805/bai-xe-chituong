from enum import Enum
from typing import Dict, Optional, Set, Tuple

from app.models.entities import ContractStateLog, RentalContract
from app.models.enums import CONTRACT_STATUS_VI, ContractStatus


class BookingTrigger(str, Enum):
    APPROVE_REQUEST = "APPROVE_REQUEST"           # Chủ xe duyệt yêu cầu: REQUESTED -> AWAITING_DEPOSIT
    REJECT_REQUEST = "REJECT_REQUEST"             # Chủ xe từ chối yêu cầu: REQUESTED -> REJECTED
    EXPIRE_REQUEST = "EXPIRE_REQUEST"             # Quá hạn chờ duyệt: REQUESTED -> EXPIRED
    SUBMIT_DEPOSIT = "SUBMIT_DEPOSIT"             # Khách gửi biên lai cọc: AWAITING_DEPOSIT -> DEPOSIT_SUBMITTED
    EXPIRE_DEPOSIT = "EXPIRE_DEPOSIT"             # Quá hạn thanh toán cọc: AWAITING_DEPOSIT -> EXPIRED
    CONFIRM_DEPOSIT = "CONFIRM_DEPOSIT"           # Chủ xe xác nhận cọc: DEPOSIT_SUBMITTED / AWAITING_DEPOSIT -> CONFIRMED
    REJECT_DEPOSIT = "REJECT_DEPOSIT"             # Chủ xe từ chối bill cọc sai: DEPOSIT_SUBMITTED -> REJECTED
    REQUEST_NEGOTIATION = "REQUEST_NEGOTIATION"   # Khách yêu cầu thương lượng hủy: CONFIRMED -> NEGOTIATING_CANCEL
    REJECT_NEGOTIATION = "REJECT_NEGOTIATION"     # Chủ xe từ chối thương lượng hủy: NEGOTIATING_CANCEL -> CONFIRMED
    ACCEPT_NEGOTIATION = "ACCEPT_NEGOTIATION"     # Chủ xe chốt hoàn cọc hủy: NEGOTIATING_CANCEL -> CANCELLED
    CANCEL_IMMEDIATE = "CANCEL_IMMEDIATE"         # Hủy trực tiếp theo chính sách mốc thời gian -> CANCELLED
    START_TRIP = "START_TRIP"                     # Bàn giao xe 2 bên: CONFIRMED -> ACTIVE (đồng bộ AVAILABLE -> RENTED)
    COMPLETE_TRIP = "COMPLETE_TRIP"               # Nghiệm thu trả xe & quyết toán: ACTIVE -> COMPLETED


# Các trạng thái đang giữ lịch cứng (chặn người khác đặt trùng khung giờ)
SLOT_HOLDING_STATUSES: Set[ContractStatus] = {
    ContractStatus.AWAITING_DEPOSIT,
    ContractStatus.DEPOSIT_SUBMITTED,
    ContractStatus.CONFIRMED,
    ContractStatus.PENDING_HANDOVER,
    ContractStatus.NEGOTIATING_CANCEL,
    ContractStatus.ACTIVE,
}

# Các trạng thái kết thúc vòng đời đơn
TERMINAL_STATUSES: Set[ContractStatus] = {
    ContractStatus.COMPLETED,
    ContractStatus.CANCELLED,
    ContractStatus.EXPIRED,
    ContractStatus.REJECTED,
}


BOOKING_TRIGGER_VI: Dict[BookingTrigger, str] = {
    BookingTrigger.APPROVE_REQUEST: "Duyệt yêu cầu thuê xe",
    BookingTrigger.REJECT_REQUEST: "Từ chối yêu cầu thuê xe",
    BookingTrigger.EXPIRE_REQUEST: "Hết hạn chờ duyệt",
    BookingTrigger.SUBMIT_DEPOSIT: "Gửi biên lai chuyển cọc",
    BookingTrigger.EXPIRE_DEPOSIT: "Hết hạn chuyển tiền cọc",
    BookingTrigger.CONFIRM_DEPOSIT: "Xác nhận đã nhận tiền cọc",
    BookingTrigger.REJECT_DEPOSIT: "Từ chối biên lai cọc",
    BookingTrigger.REQUEST_NEGOTIATION: "Gửi thương lượng hủy chuyến",
    BookingTrigger.REJECT_NEGOTIATION: "Từ chối thương lượng hủy",
    BookingTrigger.ACCEPT_NEGOTIATION: "Đồng ý thương lượng hoàn cọc",
    BookingTrigger.CANCEL_IMMEDIATE: "Hủy chuyến",
    BookingTrigger.START_TRIP: "Xác nhận bàn giao xe",
    BookingTrigger.COMPLETE_TRIP: "Nghiệm thu trả xe",
}


class InvalidBookingTransitionError(ValueError):
    """Lỗi nghiệp vụ khi chuyển trạng thái đơn đặt xe sai quy tắc (map ra HTTP 409 Conflict)."""

    def __init__(self, current_state: ContractStatus, trigger: BookingTrigger):
        allowed = BookingStateMachine.get_allowed_triggers(current_state)
        cur_vi = CONTRACT_STATUS_VI.get(current_state.value, current_state.value)
        trig_vi = BOOKING_TRIGGER_VI.get(trigger, trigger.value)
        allowed_str = (
            ", ".join(BOOKING_TRIGGER_VI.get(t, t.value) for t in allowed)
            if allowed
            else "Không còn thao tác tiếp theo (đơn đã kết thúc)"
        )
        super().__init__(
            f"Chưa thể thực hiện '{trig_vi}' vì đơn đặt xe đang ở bước '{cur_vi}'. "
            f"Các thao tác hợp lệ lúc này: {allowed_str}."
        )
        self.current_state = current_state
        self.trigger = trigger


class BookingStateMachine:
    """
    Finite State Machine (FSM) cho ĐƠN ĐẶT XE (Giai đoạn 1):
    - Tường minh toàn bộ bảng chuyển đổi hợp lệ.
    - Đồng bộ chặt với `VehicleStateMachine`: chỉ `CONFIRMED -> ACTIVE` (`START_TRIP`)
      mới kéo xe `AVAILABLE -> RENTED`, và `ACTIVE -> COMPLETED` (`COMPLETE_TRIP`) mới trả xe.
    - Hỗ trợ tương thích ngược cho bản ghi cũ `PENDING_HANDOVER` (xử lý tương đương `CONFIRMED`).
    """

    TRANSITIONS: Dict[Tuple[ContractStatus, BookingTrigger], ContractStatus] = {
        # 1. Luồng chờ chủ xe duyệt (khi xe tắt Đặt xe nhanh)
        (ContractStatus.REQUESTED, BookingTrigger.APPROVE_REQUEST): ContractStatus.AWAITING_DEPOSIT,
        (ContractStatus.REQUESTED, BookingTrigger.REJECT_REQUEST): ContractStatus.REJECTED,
        (ContractStatus.REQUESTED, BookingTrigger.EXPIRE_REQUEST): ContractStatus.EXPIRED,
        (ContractStatus.REQUESTED, BookingTrigger.CANCEL_IMMEDIATE): ContractStatus.CANCELLED,

        # 2. Luồng chờ khách chuyển cọc
        (ContractStatus.AWAITING_DEPOSIT, BookingTrigger.SUBMIT_DEPOSIT): ContractStatus.DEPOSIT_SUBMITTED,
        (ContractStatus.AWAITING_DEPOSIT, BookingTrigger.CONFIRM_DEPOSIT): ContractStatus.CONFIRMED,
        (ContractStatus.AWAITING_DEPOSIT, BookingTrigger.EXPIRE_DEPOSIT): ContractStatus.EXPIRED,
        (ContractStatus.AWAITING_DEPOSIT, BookingTrigger.CANCEL_IMMEDIATE): ContractStatus.CANCELLED,

        # 3. Luồng khách đã nộp bill cọc, chờ chủ xe đối soát
        (ContractStatus.DEPOSIT_SUBMITTED, BookingTrigger.CONFIRM_DEPOSIT): ContractStatus.CONFIRMED,
        (ContractStatus.DEPOSIT_SUBMITTED, BookingTrigger.REJECT_DEPOSIT): ContractStatus.REJECTED,
        (ContractStatus.DEPOSIT_SUBMITTED, BookingTrigger.CANCEL_IMMEDIATE): ContractStatus.CANCELLED,

        # 4. Đã xác nhận cọc & giữ lịch chờ giao xe (kèm tương thích ngược PENDING_HANDOVER)
        (ContractStatus.CONFIRMED, BookingTrigger.START_TRIP): ContractStatus.ACTIVE,
        (ContractStatus.CONFIRMED, BookingTrigger.REQUEST_NEGOTIATION): ContractStatus.NEGOTIATING_CANCEL,
        (ContractStatus.CONFIRMED, BookingTrigger.CANCEL_IMMEDIATE): ContractStatus.CANCELLED,

        (ContractStatus.PENDING_HANDOVER, BookingTrigger.CONFIRM_DEPOSIT): ContractStatus.CONFIRMED,
        (ContractStatus.PENDING_HANDOVER, BookingTrigger.START_TRIP): ContractStatus.ACTIVE,
        (ContractStatus.PENDING_HANDOVER, BookingTrigger.REQUEST_NEGOTIATION): ContractStatus.NEGOTIATING_CANCEL,
        (ContractStatus.PENDING_HANDOVER, BookingTrigger.CANCEL_IMMEDIATE): ContractStatus.CANCELLED,

        # 5. Luồng thương lượng hủy cuốc
        (ContractStatus.NEGOTIATING_CANCEL, BookingTrigger.ACCEPT_NEGOTIATION): ContractStatus.CANCELLED,
        (ContractStatus.NEGOTIATING_CANCEL, BookingTrigger.REJECT_NEGOTIATION): ContractStatus.CONFIRMED,
        (ContractStatus.NEGOTIATING_CANCEL, BookingTrigger.CANCEL_IMMEDIATE): ContractStatus.CANCELLED,

        # 6. Đang chạy -> Hoàn tất nghiệm thu trả xe
        (ContractStatus.ACTIVE, BookingTrigger.COMPLETE_TRIP): ContractStatus.COMPLETED,
    }

    @classmethod
    def can_transition(cls, current_state: ContractStatus, trigger: BookingTrigger) -> bool:
        return (current_state, trigger) in cls.TRANSITIONS

    @classmethod
    def get_allowed_triggers(cls, current_state: ContractStatus) -> list[BookingTrigger]:
        return [
            trigger
            for (state, trigger) in cls.TRANSITIONS.keys()
            if state == current_state
        ]

    @classmethod
    def transition(cls, current_state: ContractStatus, trigger: BookingTrigger) -> ContractStatus:
        key = (current_state, trigger)
        if key not in cls.TRANSITIONS:
            raise InvalidBookingTransitionError(current_state, trigger)
        return cls.TRANSITIONS[key]

    @classmethod
    def create_initial_log(
        cls,
        contract: RentalContract,
        initial_status: ContractStatus,
        trigger_name: str,
        actor_role: str = "CUSTOMER",
        actor_name: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> ContractStateLog:
        """Khởi tạo trạng thái ban đầu khi tạo mới đơn và trả về log kiểm toán."""
        contract.status = initial_status
        return ContractStateLog(
            contract_id=contract.id,
            from_status=None,
            to_status=initial_status,
            trigger=trigger_name,
            actor_role=actor_role.upper(),
            actor_name=actor_name,
            reason=reason,
        )

    @classmethod
    def apply_transition(
        cls,
        contract: RentalContract,
        trigger: BookingTrigger,
        actor_role: str = "SYSTEM",
        actor_name: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Tuple[ContractStatus, ContractStatus, ContractStateLog]:
        """
        Thực thi chuyển đổi trạng thái hợp lệ duy nhất qua State Machine và sinh bản ghi `ContractStateLog`.
        Trả về `(prev_status, next_status, log)`.
        """
        prev_status = contract.status
        next_status = cls.transition(prev_status, trigger)
        contract.status = next_status
        log = ContractStateLog(
            contract_id=contract.id,
            from_status=prev_status,
            to_status=next_status,
            trigger=trigger.value,
            actor_role=actor_role.upper(),
            actor_name=actor_name,
            reason=reason,
        )
        return prev_status, next_status, log
