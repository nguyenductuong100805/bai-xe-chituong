from datetime import date, timedelta
from typing import Dict, List, Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, defer, lazyload, selectinload
from sqlalchemy.orm.attributes import set_committed_value

from app.dal.base_dal import BaseDAL
from app.models.entities import (
    CarCalendar,
    DriverProfile,
    MaintenanceRecord,
    RentalContract,
    Review,
    Vehicle,
    VehicleStateLog,
)
from app.models.enums import ListingStatus, RentalType, VehicleStatus
from app.state_machine.booking_sm import SLOT_HOLDING_STATUSES


class VehicleDAL(BaseDAL[Vehicle]):
    """
    Data Access Layer cho Vehicle và CarCalendar.
    Hỗ trợ truy vấn nâng cao chuẩn SQLAlchemy 2.0: lọc đa tiêu chí, tách listing_status khỏi status vận hành,
    khóa dòng chống race condition, kiểm tra lịch trống & lịch chặn của chủ xe, và thống kê.
    """

    def __init__(self, db: Session):
        super().__init__(Vehicle, db)

    def get_for_update(self, vehicle_id: int) -> Optional[Vehicle]:
        stmt = (
            select(Vehicle)
            .options(lazyload(Vehicle.driver))
            .where(Vehicle.id == vehicle_id)
            .execution_options(populate_existing=True)
        )
        bind = self.db.get_bind()
        if bind is not None and bind.dialect.name != "sqlite":
            stmt = stmt.with_for_update(of=Vehicle)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_license_plate(self, license_plate: str) -> Optional[Vehicle]:
        stmt = select(Vehicle).where(Vehicle.license_plate == license_plate)
        return self.db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def _apply_slim_media_options(stmt):
        return stmt.options(
            defer(Vehicle.gallery_images),
            defer(Vehicle.walkaround_video_url),
            selectinload(Vehicle.driver).defer(DriverProfile.license_image_url).defer(DriverProfile.payment_qr_url),
        )

    @staticmethod
    def _finalize_slim_vehicles(rows: List[Vehicle]) -> List[Vehicle]:
        for v in rows:
            set_committed_value(v, "gallery_images", None)
            set_committed_value(v, "walkaround_video_url", None)
        return rows

    def list_all_ordered(self, public_only: bool = False, slim_media: bool = False) -> List[Vehicle]:
        stmt = select(Vehicle)
        if slim_media:
            stmt = self._apply_slim_media_options(stmt)
        if public_only:
            stmt = stmt.where(Vehicle.listing_status == ListingStatus.APPROVED)
        stmt = stmt.order_by(Vehicle.id.asc())
        rows = list(self.db.execute(stmt).scalars().all())
        return self._finalize_slim_vehicles(rows) if slim_media else rows

    def list_by_driver_id(self, driver_id: int) -> List[Vehicle]:
        stmt = select(Vehicle).where(Vehicle.driver_id == driver_id).order_by(Vehicle.id.desc())
        return list(self.db.execute(stmt).scalars().all())

    def get_with_logs(self, vehicle_id: int) -> Optional[Vehicle]:
        stmt = (
            select(Vehicle)
            .options(
                selectinload(Vehicle.state_logs),
                selectinload(Vehicle.maintenance_records),
                selectinload(Vehicle.reviews),
                selectinload(Vehicle.calendar_entries),
            )
            .where(Vehicle.id == vehicle_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def filter_vehicles(
        self,
        rental_type: Optional[RentalType] = None,
        status: Optional[VehicleStatus] = None,
        listing_status: Optional[ListingStatus] = None,
        public_only: bool = False,
        driver_id: Optional[int] = None,
        keyword: Optional[str] = None,
        city: Optional[str] = None,
        seats: Optional[int] = None,
        transmission: Optional[str] = None,
        fuel_type: Optional[str] = None,
        no_collateral: Optional[bool] = None,
        delivery_available: Optional[bool] = None,
        instant_book: Optional[bool] = None,
        max_price: Optional[float] = None,
        sort_by: Optional[str] = None,
        slim_media: bool = False,
    ) -> List[Vehicle]:
        stmt = select(Vehicle)
        if slim_media:
            stmt = self._apply_slim_media_options(stmt)
        conditions = []
        if public_only:
            conditions.append(Vehicle.listing_status == ListingStatus.APPROVED)
        elif listing_status is not None:
            conditions.append(Vehicle.listing_status == listing_status)
        if driver_id is not None:
            conditions.append(Vehicle.driver_id == driver_id)
        if rental_type is not None:
            conditions.append(Vehicle.rental_type == rental_type)
        if status is not None:
            conditions.append(Vehicle.status == status)
        if city:
            city_clean = city.strip().lower()
            hcm_aliases = {
                "tp.hcm",
                "tphcm",
                "tp. hồ chí minh",
                "tp hồ chí minh",
                "thành phố hồ chí minh",
                "hồ chí minh",
            }
            hue_aliases = {"huế", "tp. huế", "thừa thiên huế", "thành phố huế"}
            if city_clean in hcm_aliases:
                conditions.append(func.lower(Vehicle.location_city).in_(list(hcm_aliases)))
            elif city_clean in hue_aliases:
                conditions.append(func.lower(Vehicle.location_city).in_(list(hue_aliases)))
            else:
                conditions.append(func.lower(Vehicle.location_city) == city_clean)
        if seats is not None:
            conditions.append(Vehicle.seats == seats)
        if transmission:
            conditions.append(Vehicle.transmission == transmission)
        if fuel_type:
            conditions.append(Vehicle.fuel_type == fuel_type)
        if no_collateral is True:
            conditions.append(Vehicle.no_collateral.is_(True))
        if delivery_available is True:
            conditions.append(Vehicle.delivery_available.is_(True))
        if instant_book is True:
            conditions.append(Vehicle.instant_book.is_(True))
        if max_price is not None:
            conditions.append(Vehicle.daily_rate <= max_price)
        if keyword:
            pattern = f"%{keyword.strip()}%"
            conditions.append(
                or_(
                    Vehicle.license_plate.ilike(pattern),
                    Vehicle.brand.ilike(pattern),
                    Vehicle.model.ilike(pattern),
                    Vehicle.location_city.ilike(pattern),
                    Vehicle.location_district.ilike(pattern),
                    Vehicle.driver_name.ilike(pattern),
                )
            )
        if conditions:
            stmt = stmt.where(and_(*conditions))

        if sort_by == "price_asc":
            stmt = stmt.order_by(Vehicle.daily_rate.asc())
        elif sort_by == "price_desc":
            stmt = stmt.order_by(Vehicle.daily_rate.desc())
        elif sort_by == "rating_desc":
            stmt = stmt.order_by(Vehicle.rating.desc(), Vehicle.trips_count.desc())
        elif sort_by == "trips_desc":
            stmt = stmt.order_by(Vehicle.trips_count.desc())
        else:
            stmt = stmt.order_by(Vehicle.id.asc())

        rows = list(self.db.execute(stmt).scalars().all())
        return self._finalize_slim_vehicles(rows) if slim_media else rows

    def find_available_in_date_range(
        self,
        start_date: date,
        end_date: date,
        rental_type: Optional[RentalType] = None,
        slim_media: bool = False,
    ) -> List[Vehicle]:
        overlapping_contracts = (
            select(RentalContract.vehicle_id)
            .where(
                RentalContract.status.in_(list(SLOT_HOLDING_STATUSES)),
                RentalContract.start_date <= end_date,
                RentalContract.expected_end_date >= start_date,
            )
            .scalar_subquery()
        )
        blocked_vehicles = (
            select(CarCalendar.vehicle_id)
            .where(
                CarCalendar.is_blocked.is_(True),
                CarCalendar.calendar_date >= start_date,
                CarCalendar.calendar_date <= end_date,
            )
            .scalar_subquery()
        )
        stmt = select(Vehicle)
        if slim_media:
            stmt = self._apply_slim_media_options(stmt)
        stmt = stmt.where(
            Vehicle.listing_status == ListingStatus.APPROVED,
            Vehicle.status == VehicleStatus.AVAILABLE,
            Vehicle.id.not_in(overlapping_contracts),
            Vehicle.id.not_in(blocked_vehicles),
        )
        if rental_type is not None:
            stmt = stmt.where(Vehicle.rental_type == rental_type)
        stmt = stmt.order_by(Vehicle.daily_rate.asc())
        rows = list(self.db.execute(stmt).scalars().all())
        return self._finalize_slim_vehicles(rows) if slim_media else rows

    def get_status_summary(self) -> Dict[str, int]:
        stmt = select(Vehicle.status, func.count(Vehicle.id)).group_by(Vehicle.status)
        rows = self.db.execute(stmt).all()
        summary = {status.value: 0 for status in VehicleStatus}
        for status, count in rows:
            summary[status.value] = count
        return summary

    def add_state_log(self, log: VehicleStateLog) -> VehicleStateLog:
        self.db.add(log)
        self.db.flush()
        return log

    def add_maintenance_record(self, record: MaintenanceRecord) -> MaintenanceRecord:
        self.db.add(record)
        self.db.flush()
        return record

    def add_review(self, review: Review) -> Review:
        self.db.add(review)
        self.db.flush()
        return review

    def get_review_by_contract_and_role(
        self, contract_id: int, reviewer_role: str
    ) -> Optional[Review]:
        stmt = select(Review).where(
            Review.contract_id == contract_id,
            Review.reviewer_role == reviewer_role.upper(),
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def compute_average_rating(self, vehicle_id: int) -> float:
        avg_val = self.db.execute(
            select(func.avg(Review.rating)).where(
                Review.vehicle_id == vehicle_id,
                Review.reviewer_role == "CUSTOMER",
            )
        ).scalar_one()
        return round(float(avg_val or 5.0), 1)

    def compute_customer_average_rating(self, customer_id: int) -> float:
        avg_val = self.db.execute(
            select(func.avg(Review.rating)).where(
                Review.target_customer_id == customer_id,
                Review.reviewer_role == "OWNER",
            )
        ).scalar_one()
        return round(float(avg_val or 5.0), 1)

    def complete_open_maintenance(
        self, vehicle_id: int, end_date: date, cost: Optional[float] = None
    ) -> None:
        stmt = (
            select(MaintenanceRecord)
            .where(
                MaintenanceRecord.vehicle_id == vehicle_id,
                MaintenanceRecord.is_completed.is_(False),
            )
            .order_by(MaintenanceRecord.id.desc())
        )
        records = self.db.execute(stmt).scalars().all()
        for rec in records:
            rec.is_completed = True
            rec.end_date = end_date
            if cost is not None:
                rec.cost = cost
            self.db.add(rec)
        self.db.flush()

    # --- Lịch riêng của xe (CarCalendar: ngày bận & giá riêng theo ngày) ---
    def get_calendar_map(
        self, vehicle_id: int, start_date: date, end_date: date
    ) -> Dict[date, CarCalendar]:
        stmt = select(CarCalendar).where(
            CarCalendar.vehicle_id == vehicle_id,
            CarCalendar.calendar_date >= start_date,
            CarCalendar.calendar_date <= end_date,
        )
        rows = self.db.execute(stmt).scalars().all()
        return {r.calendar_date: r for r in rows}

    def list_blocked_dates(
        self, vehicle_id: int, start_date: date, end_date: date
    ) -> List[date]:
        stmt = (
            select(CarCalendar.calendar_date)
            .where(
                CarCalendar.vehicle_id == vehicle_id,
                CarCalendar.is_blocked.is_(True),
                CarCalendar.calendar_date >= start_date,
                CarCalendar.calendar_date <= end_date,
            )
            .order_by(CarCalendar.calendar_date.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def upsert_calendar_entry(
        self,
        vehicle_id: int,
        calendar_date: date,
        is_blocked: bool = False,
        custom_daily_rate: Optional[float] = None,
        note: Optional[str] = None,
    ) -> CarCalendar:
        stmt = select(CarCalendar).where(
            CarCalendar.vehicle_id == vehicle_id,
            CarCalendar.calendar_date == calendar_date,
        )
        entry = self.db.execute(stmt).scalar_one_or_none()
        if entry:
            entry.is_blocked = is_blocked
            entry.custom_daily_rate = custom_daily_rate
            entry.note = note
            self.db.add(entry)
            self.db.flush()
            return entry
        entry = CarCalendar(
            vehicle_id=vehicle_id,
            calendar_date=calendar_date,
            is_blocked=is_blocked,
            custom_daily_rate=custom_daily_rate,
            note=note,
        )
        self.db.add(entry)
        self.db.flush()
        return entry

    def upsert_calendar_range(
        self,
        vehicle_id: int,
        start_date: date,
        end_date: date,
        is_blocked: bool = False,
        custom_daily_rate: Optional[float] = None,
        note: Optional[str] = None,
    ) -> List[CarCalendar]:
        days = (end_date - start_date).days
        result: List[CarCalendar] = []
        for idx in range(days + 1):
            cur = start_date + timedelta(days=idx)
            result.append(
                self.upsert_calendar_entry(
                    vehicle_id=vehicle_id,
                    calendar_date=cur,
                    is_blocked=is_blocked,
                    custom_daily_rate=custom_daily_rate,
                    note=note,
                )
            )
        return result
