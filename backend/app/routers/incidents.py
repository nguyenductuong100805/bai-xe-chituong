from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import Principal, require_principal, require_roles
from app.models.enums import IncidentStatus
from app.schemas.schemas import IncidentCreateRequest, IncidentOut, IncidentResolveRequest
from app.services.incident_service import IncidentService

router = APIRouter(prefix="/api/incidents", tags=["Incidents & Disputes"])


@router.get("", response_model=List[IncidentOut])
def list_incidents(
    status: Optional[IncidentStatus] = Query(default=None),
    contract_id: Optional[int] = Query(default=None),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return IncidentService(db).list_incidents_for_viewer(
        principal, status_filter=status, contract_id=contract_id
    )


@router.post("", response_model=IncidentOut, status_code=201)
def create_incident(
    payload: IncidentCreateRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return IncidentService(db).create_incident(payload, principal=principal)


@router.post("/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(
    incident_id: int,
    payload: IncidentResolveRequest,
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    return IncidentService(db).resolve_incident(incident_id, payload, principal=principal)
