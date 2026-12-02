from datetime import date, datetime
from typing import Dict, List, Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.dal.base_dal import BaseDAL
from app.models.entities import (
    ContractMessage,
    ContractStateLog,
    Customer,
    RentalContract,
    VehicleWaitlist,
)
from app.models.enums import ContractStatus
from app.state_machine.booking_sm import SLOT_HOLDING_STATUSES, TERMINAL_STATUSES


class CustomerDAL(BaseDAL[Customer]):
    def __init__(self, db: Session):
        super().__init__(Customer, db)

    def get_by_phone(self, phone: str) -> Optional[Customer]:
        stmt = select(Customer).where(Customer.phone == phone.strip())
        return self.db.execute(stmt).scalar_one_or_none()


class ContractDAL(BaseDAL[RentalContract]):
    """
    Data Access Layer cho RentalContract, ContractStateLog, ContractMessage và VehicleWaitlist.
    """

    def __init__(self, db: Session):
        super().__init__(RentalContract, db)

    def get_detailed(self, contract_id: int) -> Optional[RentalContract]:
        stmt = (
            select(RentalContract)
            .options(
                joinedload(RentalContract.vehicle),
                joinedload(RentalContract.customer),
                selectinload(RentalContract.state_logs),
            )
            .where(RentalContract.id == contract_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_detailed(
        self,
        status: Optional[ContractStatus] = None,
        vehicle_id: Optional[int] = None,
    ) -> List[RentalContract]:
        stmt = (
            select(RentalContract)
            .options(
                joinedload(RentalContract.vehicle),
                joinedload(RentalContract.customer),
                selectinload(RentalContract.state_logs),
            )
        )
        conditions = []
        if status is not None:
            conditions.append(RentalContract.status == status)
        if vehicle_id is not None:
            conditions.append(RentalContract.vehicle_id == vehicle_id)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        stmt = stmt.order_by(RentalContract.id.desc())
        return list(self.db.execute(stmt).scalars().all())

    @staticmethod
    def _overlap_time_clause(start_dt: datetime, end_dt: datetime):
        return or_(
            and_(
                RentalContract.start_datetime.is_not(None),
                RentalContract.expected_end_datetime.is_not(None),
                RentalContract.start_datetime < end_dt,
                RentalContract.expected_end_datetime > start_dt,
            ),
            and_(
                RentalContract.start_datetime.is_(None),
                RentalContract.start_date <= end_dt.date(),
                RentalContract.expected_end_date >= start_dt.date(),
            ),
        )

    def has_overlapping_active_contract(
        self,
        vehicle_id: int,
        start_dt: datetime,
        end_dt: datetime,
        exclude_contract_id: Optional[int] = None,
    ) -> bool:
        """
        Kiểm tra chồng lấn với các đơn đang giữ lịch cứng:
        `AWAITING_DEPOSIT`, `DEPOSIT_SUBMITTED`, `CONFIRMED` (`PENDING_HANDOVER`), `NEGOTIATING_CANCEL`, `ACTIVE`.
        """
        stmt = select(func.count(RentalContract.id)).where(
            RentalContract.vehicle_id == vehicle_id,
            RentalContract.status.in_(list(SLOT_HOLDING_STATUSES)),
            self._overlap_time_clause(start_dt, end_dt),
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(RentalContract.id != exclude_contract_id)
        count = self.db.execute(stmt).scalar_one()
        return count > 0

    def list_overlapping_requested_contracts(
        self,
        vehicle_id: int,
        start_dt: datetime,
        end_dt: datetime,
        exclude_contract_id: Optional[int] = None,
    ) -> List[RentalContract]:
        """Lấy các đơn REQUESTED khác trùng khung giờ để tự động từ chối khi 1 đơn được duyệt."""
        stmt = select(RentalContract).where(
            RentalContract.vehicle_id == vehicle_id,
            RentalContract.status == ContractStatus.REQUESTED,
            self._overlap_time_clause(start_dt, end_dt),
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(RentalContract.id != exclude_contract_id)
        return list(self.db.execute(stmt).scalars().all())

    def list_overdue_contracts(self, now: datetime) -> List[RentalContract]:
        """Tìm các đơn quá hạn duyệt (REQUESTED) hoặc quá hạn cọc (AWAITING_DEPOSIT)."""
        stmt = select(RentalContract).where(
            or_(
                and_(
                    RentalContract.status == ContractStatus.REQUESTED,
                    RentalContract.approval_deadline_at.is_not(None),
                    RentalContract.approval_deadline_at <= now,
                ),
                and_(
                    RentalContract.status == ContractStatus.AWAITING_DEPOSIT,
                    RentalContract.deposit_deadline_at.is_not(None),
                    RentalContract.deposit_deadline_at <= now,
                ),
            )
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_live_schedule_for_vehicle(self, vehicle_id: int) -> List[RentalContract]:
        stmt = (
            select(RentalContract)
            .where(
                RentalContract.vehicle_id == vehicle_id,
                RentalContract.status.in_(list(SLOT_HOLDING_STATUSES)),
            )
            .order_by(RentalContract.start_date.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_contracts_overlapping_period(
        self,
        period_start: date,
        period_end: date,
    ) -> List[RentalContract]:
        stmt = (
            select(RentalContract)
            .options(joinedload(RentalContract.vehicle), joinedload(RentalContract.customer))
            .where(
                RentalContract.status.not_in(
                    [ContractStatus.CANCELLED, ContractStatus.EXPIRED, ContractStatus.REJECTED]
                ),
                RentalContract.start_date <= period_end,
                RentalContract.expected_end_date >= period_start,
            )
            .order_by(RentalContract.start_date.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_revenue_summary(self) -> Dict[str, float]:
        stmt = select(
            func.coalesce(func.sum(RentalContract.total_amount), 0.0),
            func.coalesce(func.sum(RentalContract.total_extra_fee), 0.0),
            func.count(RentalContract.id),
        ).where(RentalContract.status == ContractStatus.COMPLETED)
        total_revenue, total_extra, completed_count = self.db.execute(stmt).one()
        return {
            "completed_contracts": int(completed_count),
            "total_revenue": float(total_revenue),
            "total_extra_fees": float(total_extra),
        }

    def add_state_log(self, log: ContractStateLog) -> ContractStateLog:
        self.db.add(log)
        self.db.flush()
        return log

    def list_state_logs(self, contract_id: int) -> List[ContractStateLog]:
        stmt = (
            select(ContractStateLog)
            .where(ContractStateLog.contract_id == contract_id)
            .order_by(ContractStateLog.created_at.asc(), ContractStateLog.id.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_messages(self, contract_id: int) -> List[ContractMessage]:
        stmt = (
            select(ContractMessage)
            .where(ContractMessage.contract_id == contract_id)
            .order_by(ContractMessage.created_at.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_all_messages_ordered(self) -> List[ContractMessage]:
        stmt = select(ContractMessage).order_by(ContractMessage.created_at.asc())
        return list(self.db.execute(stmt).scalars().all())

    def add_message(self, msg: ContractMessage) -> ContractMessage:
        self.db.add(msg)
        self.db.flush()
        self.db.refresh(msg)
        return msg

    def list_waitlist(self, vehicle_id: int) -> List[VehicleWaitlist]:
        stmt = (
            select(VehicleWaitlist)
            .where(
                VehicleWaitlist.vehicle_id == vehicle_id,
                VehicleWaitlist.status != "CANCELLED",
            )
            .order_by(VehicleWaitlist.created_at.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def add_waitlist(self, item: VehicleWaitlist) -> VehicleWaitlist:
        self.db.add(item)
        self.db.flush()
        self.db.refresh(item)
        return item

    def notify_first_waitlist(
        self,
        vehicle_id: int,
        freed_start: Optional[datetime] = None,
        freed_end: Optional[datetime] = None,
    ) -> Optional[VehicleWaitlist]:
        """
        Khi một đơn giữ lịch kết thúc và giải phóng khung giờ, thông báo cho người đầu tiên
        đang chờ trong Hàng chờ (ưu tiên người có khung giờ mong muốn giao thoa, nếu không thì FIFO).
        """
        stmt = (
            select(VehicleWaitlist)
            .where(
                VehicleWaitlist.vehicle_id == vehicle_id,
                VehicleWaitlist.status == "WAITING",
            )
            .order_by(VehicleWaitlist.created_at.asc())
        )
        waiting_list = list(self.db.execute(stmt).scalars().all())
        if not waiting_list:
            return None

        chosen: Optional[VehicleWaitlist] = None
        if freed_start and freed_end:
            for w in waiting_list:
                if w.desired_start_datetime < freed_end and w.desired_end_datetime > freed_start:
                    chosen = w
                    break
        if chosen is None:
            chosen = waiting_list[0]

        chosen.status = "NOTIFIED"
        self.db.add(chosen)
        self.db.flush()
        return chosen
