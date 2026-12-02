from enum import Enum
from typing import Dict, Optional, Tuple

from app.models.entities import Vehicle, VehicleStateLog
from app.models.enums import VEHICLE_STATUS_VI, VehicleStatus


class VehicleTrigger(str, Enum):
    START_RENTAL = "START_RENTAL"                         # Sẵn sàng -> Đang cho thuê
    SEND_TO_MAINTENANCE = "SEND_TO_MAINTENANCE"           # Sẵn sàng -> Đang bảo dưỡng
    RETURN_GOOD = "RETURN_GOOD"                           # Đang cho thuê -> Sẵn sàng
    RETURN_NEED_MAINTENANCE = "RETURN_NEED_MAINTENANCE"   # Đang cho thuê -> Đang bảo dưỡng
    FINISH_MAINTENANCE = "FINISH_MAINTENANCE"             # Đang bảo dưỡng -> Sẵn sàng


VEHICLE_TRIGGER_VI: Dict[VehicleTrigger, str] = {
    VehicleTrigger.START_RENTAL: "Giao xe cho khách",
    VehicleTrigger.SEND_TO_MAINTENANCE: "Đưa xe đi bảo dưỡng",
    VehicleTrigger.RETURN_GOOD: "Nhận lại xe bình thường",
    VehicleTrigger.RETURN_NEED_MAINTENANCE: "Nhận lại xe và đưa đi bảo dưỡng",
    VehicleTrigger.FINISH_MAINTENANCE: "Hoàn tất bảo dưỡng",
}


class InvalidStateTransitionError(ValueError):
    """Raised when a requested vehicle state transition violates the State Machine rules."""

    def __init__(self, current_state: VehicleStatus, trigger: VehicleTrigger):
        allowed = VehicleStateMachine.get_allowed_triggers(current_state)
        cur_vi = VEHICLE_STATUS_VI.get(current_state.value, current_state.value)
        trig_vi = VEHICLE_TRIGGER_VI.get(trigger, trigger.value)
        allowed_str = (
            ", ".join(VEHICLE_TRIGGER_VI.get(t, t.value) for t in allowed)
            if allowed
            else "Không có"
        )
        super().__init__(
            f"Không thể thực hiện '{trig_vi}' vì xe đang ở trạng thái '{cur_vi}'. "
            f"Thao tác phù hợp lúc này: {allowed_str}."
        )
        self.current_state = current_state
        self.trigger = trigger


class VehicleStateMachine:
    """
    Finite State Machine (FSM) kiểm soát chặt chẽ vòng đời vận hành của xe:
      - AVAILABLE -> RENTED [START_RENTAL]
      - AVAILABLE -> MAINTENANCE [SEND_TO_MAINTENANCE]
      - RENTED -> AVAILABLE [RETURN_GOOD]
      - RENTED -> MAINTENANCE [RETURN_NEED_MAINTENANCE]
      - MAINTENANCE -> AVAILABLE [FINISH_MAINTENANCE]
    """

    TRANSITIONS: Dict[Tuple[VehicleStatus, VehicleTrigger], VehicleStatus] = {
        (VehicleStatus.AVAILABLE, VehicleTrigger.START_RENTAL): VehicleStatus.RENTED,
        (VehicleStatus.AVAILABLE, VehicleTrigger.SEND_TO_MAINTENANCE): VehicleStatus.MAINTENANCE,
        (VehicleStatus.RENTED, VehicleTrigger.RETURN_GOOD): VehicleStatus.AVAILABLE,
        (VehicleStatus.RENTED, VehicleTrigger.RETURN_NEED_MAINTENANCE): VehicleStatus.MAINTENANCE,
        (VehicleStatus.MAINTENANCE, VehicleTrigger.FINISH_MAINTENANCE): VehicleStatus.AVAILABLE,
    }

    @classmethod
    def can_transition(cls, current_state: VehicleStatus, trigger: VehicleTrigger) -> bool:
        return (current_state, trigger) in cls.TRANSITIONS

    @classmethod
    def get_allowed_triggers(cls, current_state: VehicleStatus) -> list[VehicleTrigger]:
        return [
            trigger
            for (state, trigger) in cls.TRANSITIONS.keys()
            if state == current_state
        ]

    @classmethod
    def transition(cls, current_state: VehicleStatus, trigger: VehicleTrigger) -> VehicleStatus:
        key = (current_state, trigger)
        if key not in cls.TRANSITIONS:
            raise InvalidStateTransitionError(current_state, trigger)
        return cls.TRANSITIONS[key]

    @classmethod
    def apply_transition(
        cls,
        vehicle: Vehicle,
        trigger: VehicleTrigger,
        note: Optional[str] = None,
    ) -> VehicleStateLog:
        """Đổi trạng thái xe qua FSM và trả về bản ghi log chuyển đổi tương ứng."""
        prev_status = vehicle.status
        next_status = cls.transition(prev_status, trigger)
        vehicle.status = next_status
        return VehicleStateLog(
            vehicle_id=vehicle.id,
            from_status=prev_status,
            to_status=next_status,
            trigger=trigger.value,
            note=note,
        )
