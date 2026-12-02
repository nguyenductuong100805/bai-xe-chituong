from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, defer, joinedload, selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.dal.base_dal import BaseDAL
from app.models.entities import (
    ContractMessage,
    ContractStateLog,
    Customer,
    DriverProfile,
    RentalContract,
    Review,
    TripExtension,
    Vehicle,
    VehicleWaitlist,
)
from app.models.enums import ContractStatus, ExtensionStatus, RentalType
from app.state_machine.booking_sm import SLOT_HOLDING_STATUSES


class CustomerDAL(BaseDAL[Customer]):
    def __init__(self, db: Session):
        super().__init__(Customer, db)

    def get_by_phone(self, phone: str) -> Optional[Customer]:
        stmt = select(Customer).where(Customer.phone == phone.strip())
        return self.db.execute(stmt).scalar_one_or_none()


class ContractDAL(BaseDAL[RentalContract]):
    """
    Data Access Layer cho RentalContract, TripExtension, ContractStateLog, ContractMessage và VehicleWaitlist.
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
                selectinload(RentalContract.extensions),
                selectinload(RentalContract.reviews),
                selectinload(RentalContract.incidents),
            )
            .where(RentalContract.id == contract_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_detailed(
        self,
        status: Optional[ContractStatus] = None,
        vehicle_id: Optional[int] = None,
        customer_id: Optional[int] = None,
        driver_id: Optional[int] = None,
        driver_phone: Optional[str] = None,
        slim_media: bool = False,
    ) -> List[RentalContract]:
        veh_opt = joinedload(RentalContract.vehicle)
        cust_opt = joinedload(RentalContract.customer)
        if slim_media:
            veh_opt = (
                veh_opt.defer(Vehicle.gallery_images)
                .defer(Vehicle.walkaround_video_url)
                .selectinload(Vehicle.driver)
                .defer(DriverProfile.license_image_url)
                .defer(DriverProfile.payment_qr_url)
            )
            cust_opt = cust_opt.defer(Customer.license_front_url).defer(Customer.license_back_url)

        stmt = select(RentalContract).options(
            veh_opt,
            cust_opt,
            selectinload(RentalContract.state_logs),
            selectinload(RentalContract.extensions),
            selectinload(RentalContract.reviews),
            selectinload(RentalContract.incidents),
        )
        conditions = []
        if status is not None:
            conditions.append(RentalContract.status == status)
        if vehicle_id is not None:
            conditions.append(RentalContract.vehicle_id == vehicle_id)
        if customer_id is not None:
            conditions.append(RentalContract.customer_id == customer_id)
        if driver_id is not None or (driver_phone and driver_phone.strip()):
            owner_clauses = []
            if driver_id is not None:
                owner_clauses.append(Vehicle.driver_id == driver_id)
            if driver_phone and driver_phone.strip():
                owner_clauses.append(
                    and_(
                        Vehicle.driver_id.is_(None),
                        Vehicle.driver_phone == driver_phone.strip(),
                    )
                )
            owned_veh_subq = select(Vehicle.id).where(or_(*owner_clauses)).scalar_subquery()
            conditions.append(RentalContract.vehicle_id.in_(owned_veh_subq))

        if conditions:
            stmt = stmt.where(and_(*conditions))
        stmt = stmt.order_by(RentalContract.id.desc())
        rows = list(self.db.execute(stmt).scalars().all())
        if slim_media:
            for c in rows:
                if c.vehicle is not None:
                    set_committed_value(c.vehicle, "gallery_images", None)
                    set_committed_value(c.vehicle, "walkaround_video_url", None)
                if c.customer is not None:
                    set_committed_value(c.customer, "license_front_url", None)
                    set_committed_value(c.customer, "license_back_url", None)
        return rows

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
        return (
            self.find_overlapping_active_contract(
                vehicle_id=vehicle_id,
                start_dt=start_dt,
                end_dt=end_dt,
                exclude_contract_id=exclude_contract_id,
            )
            is not None
        )

    def find_overlapping_active_contract(
        self,
        vehicle_id: int,
        start_dt: datetime,
        end_dt: datetime,
        exclude_contract_id: Optional[int] = None,
    ) -> Optional[RentalContract]:
        stmt = (
            select(RentalContract)
            .where(
                RentalContract.vehicle_id == vehicle_id,
                RentalContract.status.in_(list(SLOT_HOLDING_STATUSES)),
                self._overlap_time_clause(start_dt, end_dt),
            )
            .limit(1)
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(RentalContract.id != exclude_contract_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def find_unfinished_customer_chauffeur_contract(
        self,
        *,
        customer_phone: Optional[str],
        customer_id: Optional[int],
        exclude_contract_id: Optional[int] = None,
    ) -> Optional[RentalContract]:
        """
        Quy tắc đặt xe Có tài xế của khách hàng:
        Mỗi tài khoản khách hàng chỉ được giữ 1 đơn thuê xe Có tài xế (WITH_DRIVER) tại một thời điểm;
        khi đơn Có tài xế hiện tại chưa hoàn thành thì không được đặt thêm đơn Có tài xế khác.
        (Riêng xe Tự lái khách hàng được phép đặt nhiều xe tùy nhu cầu.)
        """
        identity_clauses = []
        if customer_id is not None:
            identity_clauses.append(RentalContract.customer_id == customer_id)
        if customer_phone and customer_phone.strip():
            identity_clauses.append(Customer.phone == customer_phone.strip())
        if not identity_clauses:
            return None

        unfinished_statuses = list(SLOT_HOLDING_STATUSES | {ContractStatus.REQUESTED})
        stmt = (
            select(RentalContract)
            .join(Customer, Customer.id == RentalContract.customer_id)
            .where(
                or_(*identity_clauses),
                RentalContract.rental_type == RentalType.WITH_DRIVER,
                RentalContract.status.in_(unfinished_statuses),
            )
            .order_by(RentalContract.id.desc())
            .limit(1)
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(RentalContract.id != exclude_contract_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def find_overlapping_driver_chauffeur_contract(
        self,
        driver_id: int,
        start_dt: datetime,
        end_dt: datetime,
        exclude_contract_id: Optional[int] = None,
    ) -> Optional[RentalContract]:
        """Chặn cùng 1 tài xế đối tác nhận lái 2 xe có tài xế trùng cùng khung giờ."""
        stmt = (
            select(RentalContract)
            .join(Vehicle, Vehicle.id == RentalContract.vehicle_id)
            .where(
                Vehicle.driver_id == driver_id,
                RentalContract.rental_type == RentalType.WITH_DRIVER,
                RentalContract.status.in_(list(SLOT_HOLDING_STATUSES)),
                self._overlap_time_clause(start_dt, end_dt),
            )
            .limit(1)
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(RentalContract.id != exclude_contract_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_overlapping_requested_contracts(
        self,
        vehicle_id: int,
        start_dt: datetime,
        end_dt: datetime,
        exclude_contract_id: Optional[int] = None,
    ) -> List[RentalContract]:
        stmt = select(RentalContract).where(
            RentalContract.vehicle_id == vehicle_id,
            RentalContract.status == ContractStatus.REQUESTED,
            self._overlap_time_clause(start_dt, end_dt),
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(RentalContract.id != exclude_contract_id)
        return list(self.db.execute(stmt).scalars().all())

    def list_overdue_contracts(self, now: datetime) -> List[RentalContract]:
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

    def list_upcoming_reminder_candidates(
        self, now: datetime, horizon: timedelta
    ) -> tuple[List[RentalContract], List[RentalContract]]:
        """Tìm các đơn CONFIRMED sắp tới giờ nhận xe và các đơn ACTIVE sắp tới giờ trả xe."""
        window_end = now + horizon
        upcoming_pickups = list(
            self.db.execute(
                select(RentalContract)
                .options(joinedload(RentalContract.vehicle), joinedload(RentalContract.customer))
                .where(
                    RentalContract.status.in_(
                        [ContractStatus.CONFIRMED, ContractStatus.PENDING_HANDOVER]
                    ),
                    RentalContract.start_datetime.is_not(None),
                    RentalContract.start_datetime > now,
                    RentalContract.start_datetime <= window_end,
                )
            )
            .scalars()
            .all()
        )
        upcoming_returns = list(
            self.db.execute(
                select(RentalContract)
                .options(joinedload(RentalContract.vehicle), joinedload(RentalContract.customer))
                .where(
                    RentalContract.status == ContractStatus.ACTIVE,
                    RentalContract.expected_end_datetime.is_not(None),
                    RentalContract.expected_end_datetime > now,
                    RentalContract.expected_end_datetime <= window_end,
                )
            )
            .scalars()
            .all()
        )
        return upcoming_pickups, upcoming_returns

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

    # --- Gia hạn chuyến (TripExtension) ---
    def add_extension(self, ext: TripExtension) -> TripExtension:
        self.db.add(ext)
        self.db.flush()
        self.db.refresh(ext)
        return ext

    def get_extension_by_id(self, extension_id: int) -> Optional[TripExtension]:
        stmt = select(TripExtension).where(TripExtension.id == extension_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_pending_extension_for_contract(self, contract_id: int) -> Optional[TripExtension]:
        stmt = select(TripExtension).where(
            TripExtension.contract_id == contract_id,
            TripExtension.status == ExtensionStatus.PENDING,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_extensions(self, contract_id: int) -> List[TripExtension]:
        stmt = (
            select(TripExtension)
            .where(TripExtension.contract_id == contract_id)
            .order_by(TripExtension.created_at.desc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def update_extension(self, ext: TripExtension) -> TripExtension:
        self.db.add(ext)
        self.db.flush()
        self.db.refresh(ext)
        return ext

    # --- Chỉ số uy tín chủ xe (Owner Reputation Metrics - Giai đoạn 2.7) ---
    def compute_owner_metrics(self, driver_id: int) -> dict:
        vehicle_ids = list(
            self.db.execute(select(Vehicle.id).where(Vehicle.driver_id == driver_id)).scalars().all()
        )
        driver = self.db.execute(
            select(DriverProfile).where(DriverProfile.id == driver_id)
        ).scalar_one_or_none()
        penalty_pts = int(driver.penalty_points or 0) if driver else 0

        if not vehicle_ids:
            return {
                "driver_id": driver_id,
                "avg_rating": 5.0,
                "total_reviews": 0,
                "completed_trips": 0,
                "response_rate": 100.0,
                "avg_response_minutes": 5.0,
                "acceptance_rate": 100.0,
                "cancellation_rate": 0.0,
                "penalty_points": penalty_pts,
            }

        # 1. Điểm đánh giá TB & tổng lượt đánh giá của khách hàng dành cho các xe của chủ xe
        avg_r, count_r = self.db.execute(
            select(func.avg(Review.rating), func.count(Review.id)).where(
                Review.vehicle_id.in_(vehicle_ids),
                Review.reviewer_role == "CUSTOMER",
            )
        ).one()
        avg_rating = round(float(avg_r), 2) if avg_r is not None else 5.0
        total_reviews = int(count_r or 0)

        # 2. Lấy toàn bộ hợp đồng kèm state_logs của các xe thuộc chủ xe
        contracts = list(
            self.db.execute(
                select(RentalContract)
                .options(selectinload(RentalContract.state_logs))
                .where(RentalContract.vehicle_id.in_(vehicle_ids))
            )
            .scalars()
            .all()
        )

        completed_trips = sum(1 for c in contracts if c.status == ContractStatus.COMPLETED)
        if not contracts:
            return {
                "driver_id": driver_id,
                "avg_rating": avg_rating,
                "total_reviews": total_reviews,
                "completed_trips": completed_trips,
                "response_rate": 100.0,
                "avg_response_minutes": 5.0,
                "acceptance_rate": 100.0,
                "cancellation_rate": 0.0,
                "penalty_points": penalty_pts,
            }

        responded_count = 0
        actionable_count = 0
        accepted_count = 0
        decided_count = 0
        response_minutes_list: List[float] = []
        owner_cancelled_count = 0
        confirmed_or_beyond_count = 0

        owner_response_triggers = {
            "APPROVE_REQUEST",
            "REJECT_REQUEST",
            "CONFIRM_DEPOSIT",
            "REJECT_DEPOSIT",
            "ACCEPT_NEGOTIATION",
            "REJECT_NEGOTIATION",
        }
        accept_triggers = {"APPROVE_REQUEST", "CONFIRM_DEPOSIT"}
        reject_triggers = {"REJECT_REQUEST", "REJECT_DEPOSIT"}

        for c in contracts:
            logs_asc = sorted(c.state_logs, key=lambda x: (x.created_at, x.id))
            triggers = {lg.trigger for lg in logs_asc}

            # Đo tỷ lệ phản hồi & thời gian phản hồi TB
            has_owner_resp = bool(triggers & owner_response_triggers)
            expired_waiting_owner = "EXPIRE_REQUEST" in triggers
            if has_owner_resp or expired_waiting_owner:
                actionable_count += 1
                if has_owner_resp:
                    responded_count += 1

            # Thời gian từ lúc khách tạo/nộp cọc tới phản hồi đầu tiên của chủ xe
            start_anchor: Optional[datetime] = None
            for lg in logs_asc:
                if lg.trigger in ("CREATE_BOOKING", "SUBMIT_DEPOSIT"):
                    start_anchor = lg.created_at
                elif lg.trigger in owner_response_triggers and start_anchor is not None:
                    diff_min = max(0.5, (lg.created_at - start_anchor).total_seconds() / 60.0)
                    response_minutes_list.append(diff_min)
                    break

            # Đo tỷ lệ đồng ý
            if triggers & (accept_triggers | reject_triggers):
                decided_count += 1
                if triggers & accept_triggers and not (triggers & reject_triggers):
                    accepted_count += 1

            # Đo tỷ lệ hủy bởi chủ xe
            reached_confirmed = any(
                lg.to_status in (ContractStatus.CONFIRMED, ContractStatus.ACTIVE, ContractStatus.COMPLETED)
                for lg in logs_asc
            ) or c.deposit_confirmed
            if reached_confirmed:
                confirmed_or_beyond_count += 1
                if c.status == ContractStatus.CANCELLED and (c.cancelled_by or "").upper() in (
                    "DRIVER",
                    "OWNER",
                ):
                    owner_cancelled_count += 1

        response_rate = (
            round((responded_count / actionable_count) * 100.0, 1)
            if actionable_count > 0
            else 100.0
        )
        avg_response_minutes = (
            round(sum(response_minutes_list) / len(response_minutes_list), 1)
            if response_minutes_list
            else 5.0
        )
        acceptance_rate = (
            round((accepted_count / decided_count) * 100.0, 1)
            if decided_count > 0
            else 100.0
        )
        cancellation_rate = (
            round((owner_cancelled_count / confirmed_or_beyond_count) * 100.0, 1)
            if confirmed_or_beyond_count > 0
            else 0.0
        )

        return {
            "driver_id": driver_id,
            "avg_rating": avg_rating,
            "total_reviews": total_reviews,
            "completed_trips": completed_trips,
            "response_rate": response_rate,
            "avg_response_minutes": avg_response_minutes,
            "acceptance_rate": acceptance_rate,
            "cancellation_rate": cancellation_rate,
            "penalty_points": penalty_pts,
        }

    # --- Logs, Messages & Waitlist ---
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

    def get_messages_summary_map(
        self, contract_ids: Optional[List[int]] = None
    ) -> Dict[str, dict]:
        if contract_ids is not None and len(contract_ids) == 0:
            return {}
        stmt = select(ContractMessage).order_by(ContractMessage.created_at.asc(), ContractMessage.id.asc())
        if contract_ids is not None:
            stmt = stmt.where(ContractMessage.contract_id.in_(contract_ids))
        msgs = self.db.execute(stmt).scalars().all()
        summary: Dict[str, dict] = {}
        for m in msgs:
            cid = str(m.contract_id)
            entry = summary.get(cid)
            if entry is None:
                entry = {
                    "contract_id": m.contract_id,
                    "count": 0,
                    "last_message": "",
                    "last_sender_role": "",
                    "last_sender_name": "",
                    "last_at": None,
                }
                summary[cid] = entry
            entry["count"] += 1
            entry["last_message"] = m.message
            entry["last_sender_role"] = m.sender_role
            entry["last_sender_name"] = m.sender_name
            entry["last_at"] = m.created_at.isoformat()
        return summary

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
