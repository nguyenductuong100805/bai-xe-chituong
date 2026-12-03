from datetime import date
from typing import Dict, List, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import Customer, Incident, RentalContract, Vehicle
from app.models.enums import (
    ContractStatus,
    IncidentStatus,
    LicenseVerificationStatus,
    ListingStatus,
    VehicleStatus,
)


class ReportDAL:
    """
    Data Access Layer cho Báo cáo doanh thu chủ xe theo kỳ và Dashboard Quản trị viên (Giai đoạn 3.3).
    Tuân thủ SQLAlchemy 2.0 style (select/where/join), không viết SQL thô.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_owner_revenue_report(
        self,
        driver_id: int,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> dict:
        vehicle_ids = list(
            self.db.execute(select(Vehicle.id).where(Vehicle.driver_id == driver_id)).scalars().all()
        )
        if not vehicle_ids:
            return {
                "driver_id": driver_id,
                "start_date": start_date,
                "end_date": end_date,
                "completed_trips": 0,
                "active_trips": 0,
                "gross_revenue": 0.0,
                "platform_service_fees": 0.0,
                "extra_fees_collected": 0.0,
                "net_earnings": 0.0,
                "items": [],
            }

        active_trips = int(
            self.db.execute(
                select(func.count(RentalContract.id)).where(
                    RentalContract.vehicle_id.in_(vehicle_ids),
                    RentalContract.status == ContractStatus.ACTIVE,
                )
            ).scalar_one()
            or 0
        )

        effective_completed_date = func.coalesce(
            RentalContract.actual_return_date, RentalContract.expected_end_date
        )
        conditions = [
            RentalContract.vehicle_id.in_(vehicle_ids),
            RentalContract.status == ContractStatus.COMPLETED,
        ]
        if start_date is not None:
            conditions.append(effective_completed_date >= start_date)
        if end_date is not None:
            conditions.append(effective_completed_date <= end_date)

        stmt = (
            select(RentalContract)
            .options(joinedload(RentalContract.vehicle), joinedload(RentalContract.customer))
            .where(and_(*conditions))
            .order_by(effective_completed_date.desc(), RentalContract.id.desc())
        )
        completed_contracts: List[RentalContract] = list(self.db.execute(stmt).scalars().all())

        gross_revenue = 0.0
        platform_fees = 0.0
        extra_fees = 0.0
        net_earnings = 0.0
        items = []

        for c in completed_contracts:
            gross = float(c.total_amount or 0.0)
            pfee = float(c.platform_service_fee or 0.0)
            xfee = float(c.total_extra_fee or 0.0)
            net = max(0.0, round(gross - pfee))

            gross_revenue += gross
            platform_fees += pfee
            extra_fees += xfee
            net_earnings += net

            veh = c.vehicle
            cust = c.customer
            items.append(
                {
                    "contract_id": c.id,
                    "contract_code": c.contract_code,
                    "vehicle_id": c.vehicle_id,
                    "vehicle_name": f"{veh.brand} {veh.model}" if veh else f"Xe #{c.vehicle_id}",
                    "license_plate": veh.license_plate if veh else "",
                    "customer_name": cust.full_name if cust else "Khách thuê",
                    "completed_date": c.actual_return_date or c.expected_end_date,
                    "gross_amount": gross,
                    "platform_service_fee": pfee,
                    "extra_fees": xfee,
                    "net_owner_earning": net,
                }
            )

        return {
            "driver_id": driver_id,
            "start_date": start_date,
            "end_date": end_date,
            "completed_trips": len(completed_contracts),
            "active_trips": active_trips,
            "gross_revenue": round(gross_revenue),
            "platform_service_fees": round(platform_fees),
            "extra_fees_collected": round(extra_fees),
            "net_earnings": round(net_earnings),
            "items": items,
        }

    def get_admin_dashboard_summary(self) -> dict:
        # 1. Đếm xe theo trạng thái vận hành
        v_counts: Dict[str, int] = {s.value: 0 for s in VehicleStatus}
        v_rows = self.db.execute(
            select(Vehicle.status, func.count(Vehicle.id)).group_by(Vehicle.status)
        ).all()
        for st, cnt in v_rows:
            key = st.value if hasattr(st, "value") else str(st)
            v_counts[key] = int(cnt)
        total_vehicles = sum(v_counts.values())

        # 2. Đếm hợp đồng theo toàn bộ trạng thái mới (Giai đoạn 1-3)
        c_counts: Dict[str, int] = {s.value: 0 for s in ContractStatus if s != ContractStatus.PENDING_HANDOVER}
        c_rows = self.db.execute(
            select(RentalContract.status, func.count(RentalContract.id)).group_by(RentalContract.status)
        ).all()
        for st, cnt in c_rows:
            key = st.value if hasattr(st, "value") else str(st)
            if key == ContractStatus.PENDING_HANDOVER.value:
                c_counts[ContractStatus.CONFIRMED.value] = (
                    c_counts.get(ContractStatus.CONFIRMED.value, 0) + int(cnt)
                )
            else:
                c_counts[key] = int(cnt)

        # 3. Các hàng chờ cần Admin xử lý ngay (GPLX, xe chờ duyệt, sự cố mở)
        pending_license_count = int(
            self.db.execute(
                select(func.count(Customer.id)).where(
                    Customer.license_status == LicenseVerificationStatus.PENDING
                )
            ).scalar_one()
            or 0
        )
        pending_vehicle_count = int(
            self.db.execute(
                select(func.count(Vehicle.id)).where(
                    Vehicle.listing_status == ListingStatus.PENDING_REVIEW
                )
            ).scalar_one()
            or 0
        )
        try:
            with self.db.begin_nested():
                open_incidents_count = int(
                    self.db.execute(
                        select(func.count(Incident.id)).where(
                            Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.UNDER_REVIEW])
                        )
                    ).scalar_one()
                    or 0
                )
        except Exception:
            open_incidents_count = 0

        # 4. Doanh thu, phụ phí và phí dịch vụ nền tảng trên các hợp đồng đã hoàn tất
        total_rev, total_extra, total_pfee, completed_cnt = self.db.execute(
            select(
                func.coalesce(func.sum(RentalContract.total_amount), 0.0),
                func.coalesce(func.sum(RentalContract.total_extra_fee), 0.0),
                func.coalesce(func.sum(RentalContract.platform_service_fee), 0.0),
                func.count(RentalContract.id),
            ).where(RentalContract.status == ContractStatus.COMPLETED)
        ).one()

        return {
            "vehicle_status_counts": v_counts,
            "contract_status_counts": c_counts,
            "total_vehicles": total_vehicles,
            "active_contracts": int(c_counts.get(ContractStatus.ACTIVE.value, 0)),
            "completed_contracts": int(completed_cnt or 0),
            "pending_license_count": pending_license_count,
            "pending_vehicle_count": pending_vehicle_count,
            "open_incidents_count": open_incidents_count,
            "total_platform_fees": float(total_pfee or 0.0),
            "total_revenue": float(total_rev or 0.0),
            "total_extra_fees": float(total_extra or 0.0),
        }
