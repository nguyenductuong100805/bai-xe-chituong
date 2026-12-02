from typing import List, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session, joinedload

from app.dal.base_dal import BaseDAL
from app.models.entities import Incident, RentalContract, Vehicle
from app.models.enums import IncidentStatus


class IncidentDAL(BaseDAL[Incident]):
    """Data Access Layer cho bảng sự cố & tranh chấp (incidents)."""

    def __init__(self, db: Session):
        super().__init__(Incident, db)

    def get_detailed(self, incident_id: int) -> Optional[Incident]:
        stmt = (
            select(Incident)
            .options(
                joinedload(Incident.contract).joinedload(RentalContract.vehicle),
                joinedload(Incident.contract).joinedload(RentalContract.customer),
            )
            .where(Incident.id == incident_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_incidents(
        self,
        *,
        status: Optional[IncidentStatus] = None,
        contract_id: Optional[int] = None,
        customer_id: Optional[int] = None,
        driver_id: Optional[int] = None,
    ) -> List[Incident]:
        stmt = (
            select(Incident)
            .join(RentalContract, RentalContract.id == Incident.contract_id)
            .join(Vehicle, Vehicle.id == Incident.vehicle_id)
            .options(
                joinedload(Incident.contract).joinedload(RentalContract.vehicle),
                joinedload(Incident.contract).joinedload(RentalContract.customer),
            )
        )
        conditions = []
        if status is not None:
            conditions.append(Incident.status == status)
        if contract_id is not None:
            conditions.append(Incident.contract_id == contract_id)
        if customer_id is not None:
            conditions.append(RentalContract.customer_id == customer_id)
        if driver_id is not None:
            conditions.append(Vehicle.driver_id == driver_id)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        stmt = stmt.order_by(Incident.created_at.desc(), Incident.id.desc())
        return list(self.db.execute(stmt).scalars().all())

    def count_open_incidents(self) -> int:
        stmt = select(func.count(Incident.id)).where(
            Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.UNDER_REVIEW])
        )
        return int(self.db.execute(stmt).scalar_one() or 0)
