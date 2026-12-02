from datetime import datetime
import json
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import transaction_scope
from app.core.security import Principal, assert_can_access_contract
from app.dal.contract_dal import ContractDAL
from app.dal.incident_dal import IncidentDAL
from app.dal.notification_dal import NotificationDAL
from app.models.entities import Incident
from app.models.enums import (
    INCIDENT_STATUS_VI,
    INCIDENT_TYPE_VI,
    ContractStatus,
    IncidentStatus,
)
from app.schemas.schemas import IncidentCreateRequest, IncidentOut, IncidentResolveRequest

ELIGIBLE_INCIDENT_CONTRACT_STATUSES = {
    ContractStatus.CONFIRMED,
    ContractStatus.PENDING_HANDOVER,
    ContractStatus.NEGOTIATING_CANCEL,
    ContractStatus.ACTIVE,
    ContractStatus.COMPLETED,
    ContractStatus.CANCELLED,
}


def serialize_incident_out(incident: Incident) -> IncidentOut:
    out = IncidentOut.model_validate(incident)
    data = out.model_dump()
    if incident.contract:
        data["contract_code"] = incident.contract.contract_code
        if incident.contract.vehicle:
            data["vehicle_plate"] = incident.contract.vehicle.license_plate
            data["vehicle_name"] = f"{incident.contract.vehicle.brand} {incident.contract.vehicle.model}"
        if incident.contract.customer:
            data["customer_name"] = incident.contract.customer.full_name
    return IncidentOut(**data)


class IncidentService:
    """Dịch vụ xử lý báo cáo sự cố, khiếu nại & phân xử của Ban quản trị (Giai đoạn 3.2)."""

    def __init__(self, db: Session):
        self.db = db
        self.incident_dal = IncidentDAL(db)
        self.contract_dal = ContractDAL(db)
        self.notif_dal = NotificationDAL(db)

    def create_incident(
        self,
        payload: IncidentCreateRequest,
        principal: Optional[Principal] = None,
    ) -> IncidentOut:
        contract = self.contract_dal.get_detailed(payload.contract_id)
        if not contract:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy đơn đặt xe để gửi báo cáo sự cố.",
            )

        if principal is not None:
            assert_can_access_contract(principal, contract)

        if contract.status not in ELIGIBLE_INCIDENT_CONTRACT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Chỉ được phép gửi báo cáo sự cố hoặc khiếu nại cho các đơn đã xác nhận giữ lịch trở đi.",
            )

        role = (
            principal.role
            if principal is not None
            else (payload.reporter_role or "CUSTOMER").strip().upper()
        )
        reporter_name = (payload.reporter_name or "").strip()
        if not reporter_name:
            if role == "CUSTOMER" and contract.customer:
                reporter_name = contract.customer.full_name
            elif role == "DRIVER" and contract.vehicle:
                reporter_name = contract.vehicle.driver_name or contract.vehicle.owner_name or "Chủ xe"
            else:
                reporter_name = "Người dùng"

        severity = (payload.severity or "MEDIUM").strip().upper()
        if severity not in {"LOW", "MEDIUM", "HIGH"}:
            severity = "MEDIUM"

        type_label = INCIDENT_TYPE_VI.get(payload.incident_type.value, "Sự cố phát sinh")

        with transaction_scope(self.db):
            inc = Incident(
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                reporter_role=role,
                reporter_name=reporter_name,
                incident_type=payload.incident_type,
                severity=severity,
                description=payload.description.strip(),
                evidence_urls_json=json.dumps(payload.evidence_urls, ensure_ascii=False),
                claimed_amount=float(payload.claimed_amount or 0.0),
                status=IncidentStatus.OPEN,
            )
            self.incident_dal.create(inc)

            # Gửi thông báo cho Ban quản trị & bên liên quan trong hợp đồng
            self.notif_dal.push(
                recipient_role="ADMIN",
                recipient_id=None,
                category="INCIDENT",
                contract_id=contract.id,
                vehicle_id=contract.vehicle_id,
                title=f"Hồ sơ sự cố/khiếu nại mới ({contract.contract_code})",
                message=f"{reporter_name} vừa gửi báo cáo '{type_label}'. Cần Ban quản trị kiểm tra và phân xử.",
            )

            if role == "CUSTOMER" and contract.vehicle and contract.vehicle.driver_id:
                self.notif_dal.push(
                    recipient_role="DRIVER",
                    recipient_id=contract.vehicle.driver_id,
                    category="INCIDENT",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Khách thuê vừa báo cáo sự cố ({contract.contract_code})",
                    message=f"Nội dung ({type_label}): {payload.description[:120]}",
                )
            elif role in {"DRIVER", "ADMIN"}:
                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=contract.customer_id,
                    category="INCIDENT",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Có báo cáo sự cố liên quan chuyến {contract.contract_code}",
                    message=f"Nội dung ({type_label}): {payload.description[:120]}",
                )

            inc_id = inc.id

        saved = self.incident_dal.get_detailed(inc_id)
        return serialize_incident_out(saved)

    def list_incidents_for_viewer(
        self,
        principal: Optional[Principal],
        *,
        status_filter: Optional[IncidentStatus] = None,
        contract_id: Optional[int] = None,
    ) -> List[IncidentOut]:
        if principal is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Vui lòng đăng nhập để xem danh sách hồ sơ sự cố.",
            )
        if principal.role == "ADMIN":
            rows = self.incident_dal.list_incidents(status=status_filter, contract_id=contract_id)
        elif principal.role == "DRIVER":
            rows = self.incident_dal.list_incidents(
                status=status_filter, contract_id=contract_id, driver_id=principal.driver_id
            )
        elif principal.role == "CUSTOMER":
            rows = self.incident_dal.list_incidents(
                status=status_filter, contract_id=contract_id, customer_id=principal.customer_id
            )
        else:
            rows = []
        return [serialize_incident_out(r) for r in rows]

    def resolve_incident(
        self,
        incident_id: int,
        payload: IncidentResolveRequest,
        principal: Optional[Principal] = None,
    ) -> IncidentOut:
        if principal is not None and principal.role != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Chỉ Quản trị viên mới có thẩm quyền phân xử và ra quyết định cuối cùng cho hồ sơ tranh chấp.",
            )

        inc = self.incident_dal.get_detailed(incident_id)
        if not inc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy hồ sơ sự cố cần xử lý.",
            )

        resolver_name = (
            payload.resolved_by
            or (principal.username if principal else None)
            or "Ban quản trị"
        )
        status_vi = INCIDENT_STATUS_VI.get(payload.status.value, "Đã cập nhật")

        with transaction_scope(self.db):
            inc.status = payload.status
            inc.admin_resolution_note = payload.admin_resolution_note.strip()
            inc.resolved_compensation_amount = float(payload.resolved_compensation_amount or 0.0)
            inc.resolved_by = resolver_name
            if payload.status in {IncidentStatus.RESOLVED, IncidentStatus.CLOSED}:
                inc.resolved_at = datetime.now()
            self.incident_dal.update(inc)

            comp_str = (
                f" Mức bồi hoàn/khấu trừ chốt: {int(inc.resolved_compensation_amount):,}đ."
                if inc.resolved_compensation_amount > 0
                else ""
            )
            contract = inc.contract
            if contract:
                self.notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=contract.customer_id,
                    category="INCIDENT",
                    contract_id=contract.id,
                    vehicle_id=contract.vehicle_id,
                    title=f"Kết quả xử lý sự cố ({contract.contract_code}): {status_vi}",
                    message=f"Quyết định từ Ban quản trị: {inc.admin_resolution_note}.{comp_str}",
                )
                if contract.vehicle and contract.vehicle.driver_id:
                    self.notif_dal.push(
                        recipient_role="DRIVER",
                        recipient_id=contract.vehicle.driver_id,
                        category="INCIDENT",
                        contract_id=contract.id,
                        vehicle_id=contract.vehicle_id,
                        title=f"Kết quả xử lý sự cố ({contract.contract_code}): {status_vi}",
                        message=f"Quyết định từ Ban quản trị: {inc.admin_resolution_note}.{comp_str}",
                    )

        refreshed = self.incident_dal.get_detailed(incident_id)
        return serialize_incident_out(refreshed)
