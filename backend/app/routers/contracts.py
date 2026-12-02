from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db, transaction_scope
from app.core.security import (
    Principal,
    assert_can_access_contract,
    assert_can_manage_contract_as_owner,
    get_optional_principal,
    normalize_principal,
    require_principal,
    require_roles,
    sanitize_contract_out,
)
from app.dal.auth_dal import AuthDAL
from app.dal.contract_dal import ContractDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.report_dal import ReportDAL
from app.models.enums import ContractStatus
from app.schemas.schemas import (
    BookingApprovalRequest,
    BookingRejectionRequest,
    CancelContractRequest,
    ContractCreateRequest,
    ContractMessageCreate,
    ContractMessageOut,
    ContractOut,
    ContractReviewCreateRequest,
    ContractStateLogOut,
    DashboardSummary,
    DepositConfirmRequest,
    DepositSubmitRequest,
    ExtensionCreateRequest,
    ExtensionPreviewRequest,
    ExtensionResolveRequest,
    ExtraFeePreview,
    HandoverConfirmRequest,
    PolicyConfigOut,
    PolicyConfigUpdate,
    PromoCodeOut,
    QuoteOut,
    QuoteRequest,
    RefundPreviewOut,
    ResolveNegotiationRequest,
    ReturnVehicleRequest,
    ReviewOut,
    TripExtensionOut,
)
from app.services.rental_service import RentalService

router = APIRouter(prefix="/api/contracts", tags=["Contracts & Rentals"])


def _get_contract_or_404(db: Session, contract_id: int):
    contract = ContractDAL(db).get_detailed(contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn đặt xe.")
    return contract


@router.get("/promos", response_model=List[PromoCodeOut])
def list_active_promos(db: Session = Depends(get_db)):
    return PromoDAL(db).list_active()


@router.get("/policies", response_model=List[PolicyConfigOut])
def list_policies(db: Session = Depends(get_db)):
    return PolicyDAL(db).list_all_ordered()


@router.put("/policies/{key}", response_model=PolicyConfigOut)
def update_policy(
    key: str,
    payload: PolicyConfigUpdate,
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    dal = PolicyDAL(db)
    with transaction_scope(db):
        return dal.upsert_policy(key=key, value_float=payload.value_float, description=payload.description)


@router.post("/quote", response_model=QuoteOut)
def preview_quote(
    payload: QuoteRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).calculate_quote(payload).to_dict()


@router.get("/messages-summary")
def get_messages_summary(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contracts = ContractDAL(db).list_detailed()
    allowed_ids = set()
    for c in contracts:
        if principal.role == "ADMIN":
            allowed_ids.add(c.id)
        elif principal.role == "CUSTOMER" and c.customer_id == principal.customer_id:
            allowed_ids.add(c.id)
        elif principal.role == "DRIVER" and c.vehicle and c.vehicle.driver_id == principal.driver_id:
            allowed_ids.add(c.id)

    msgs = ContractDAL(db).list_all_messages_ordered()
    summary = {}
    for m in msgs:
        if m.contract_id not in allowed_ids:
            continue
        cid = str(m.contract_id)
        if cid not in summary:
            summary[cid] = {
                "contract_id": m.contract_id,
                "count": 0,
                "last_message": "",
                "last_sender_role": "",
                "last_sender_name": "",
                "last_at": None,
            }
        summary[cid]["count"] += 1
        summary[cid]["last_message"] = m.message
        summary[cid]["last_sender_role"] = m.sender_role
        summary[cid]["last_sender_name"] = m.sender_name
        summary[cid]["last_at"] = m.created_at.isoformat()
    return summary


@router.get("", response_model=List[ContractOut])
def list_contracts(
    status: Optional[ContractStatus] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    rows = ContractDAL(db).list_detailed(status=status, vehicle_id=vehicle_id)
    visible = []
    for c in rows:
        if principal.role == "ADMIN":
            visible.append(c)
        elif principal.role == "CUSTOMER" and c.customer_id == principal.customer_id:
            visible.append(c)
        elif principal.role == "DRIVER" and c.vehicle and c.vehicle.driver_id == principal.driver_id:
            visible.append(c)
    return [sanitize_contract_out(c, principal) for c in visible]


@router.get("/calendar", response_model=List[ContractOut])
def get_calendar_contracts(
    start_date: date = Query(...),
    end_date: date = Query(...),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    rows = ContractDAL(db).get_contracts_overlapping_period(start_date, end_date)
    visible = []
    for c in rows:
        if principal.role == "ADMIN":
            visible.append(c)
        elif principal.role == "DRIVER" and c.vehicle and c.vehicle.driver_id == principal.driver_id:
            visible.append(c)
        elif principal.role == "CUSTOMER" and c.customer_id == principal.customer_id:
            visible.append(c)
    return [sanitize_contract_out(c, principal) for c in visible]


@router.get("/dashboard", response_model=DashboardSummary)
def get_dashboard_summary(
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    return ReportDAL(db).get_admin_dashboard_summary()


@router.post("", response_model=ContractOut, status_code=201)
def create_contract_and_handover(
    payload: ContractCreateRequest,
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    resolved = normalize_principal(principal)
    if payload.auto_handover and isinstance(principal, Principal) and resolved.role != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Chỉ Quản trị viên tại bãi xe mới có quyền tạo hợp đồng giao xe trực tiếp.",
        )
    created = RentalService(db).create_contract_and_handover(payload)
    return sanitize_contract_out(created, resolved)


@router.post("/{contract_id}/approve", response_model=ContractOut)
def approve_booking_request(
    contract_id: int,
    payload: BookingApprovalRequest = Body(default_factory=BookingApprovalRequest),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    resolved = normalize_principal(principal)
    if resolved:
        payload.actor_role = resolved.role
    updated = RentalService(db).approve_booking_request(contract_id, payload)
    return sanitize_contract_out(updated, resolved)


@router.post("/{contract_id}/reject", response_model=ContractOut)
def reject_booking_request(
    contract_id: int,
    payload: BookingRejectionRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    resolved = normalize_principal(principal)
    if resolved:
        payload.actor_role = resolved.role
    updated = RentalService(db).reject_booking_request(contract_id, payload)
    return sanitize_contract_out(updated, resolved)


@router.post("/{contract_id}/submit-deposit", response_model=ContractOut)
def submit_deposit_proof(
    contract_id: int,
    payload: DepositSubmitRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    updated = RentalService(db).submit_deposit_proof(contract_id, payload)
    return sanitize_contract_out(updated, normalize_principal(principal))


@router.post("/{contract_id}/confirm-deposit", response_model=ContractOut)
def confirm_deposit(
    contract_id: int,
    payload: Optional[DepositConfirmRequest] = Body(default=None),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    resolved = normalize_principal(principal)
    role_str = resolved.role if resolved else "DRIVER"
    req_payload = payload or DepositConfirmRequest(actor_role=role_str)
    if resolved:
        req_payload.actor_role = resolved.role
    updated = RentalService(db).confirm_deposit(contract_id, req_payload)
    return sanitize_contract_out(updated, resolved)


@router.post("/{contract_id}/handover", response_model=ContractOut)
def confirm_handover(
    contract_id: int,
    payload: HandoverConfirmRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    resolved = normalize_principal(principal)
    if resolved:
        payload.actor_role = resolved.role
    updated = RentalService(db).confirm_handover(contract_id, payload)
    return sanitize_contract_out(updated, resolved)


@router.post("/{contract_id}/extensions/preview", response_model=QuoteOut)
def preview_trip_extension(
    contract_id: int,
    payload: ExtensionPreviewRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    return RentalService(db).preview_extension(contract_id, payload).to_dict()


@router.post("/{contract_id}/extensions", response_model=TripExtensionOut, status_code=201)
def request_trip_extension(
    contract_id: int,
    payload: ExtensionCreateRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    return RentalService(db).request_extension(contract_id, payload)


@router.post("/{contract_id}/extensions/{extension_id}/resolve", response_model=ContractOut)
def resolve_trip_extension(
    contract_id: int,
    extension_id: int,
    payload: ExtensionResolveRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    updated = RentalService(db).resolve_extension(contract_id, extension_id, payload)
    return sanitize_contract_out(updated, principal)


@router.post("/{contract_id}/reviews", response_model=ReviewOut, status_code=201)
def submit_contract_two_way_review(
    contract_id: int,
    payload: ContractReviewCreateRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    resolved = normalize_principal(principal)
    if resolved:
        user = AuthDAL(db).get_by_id(resolved.user_id)
        if user:
            payload.author_name = user.full_name
            payload.author_username = user.username
            payload.author_avatar_url = user.avatar_url
        if resolved.role == "CUSTOMER":
            payload.reviewer_role = "CUSTOMER"
        elif resolved.role == "DRIVER":
            payload.reviewer_role = "OWNER"
    return RentalService(db).submit_two_way_review(contract_id, payload)


@router.get("/{contract_id}/cancel-preview", response_model=RefundPreviewOut)
def preview_cancellation(
    contract_id: int,
    cancelled_by: str = Query(default="CUSTOMER"),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    return RentalService(db).preview_cancellation(contract_id, cancelled_by=cancelled_by).to_dict()


@router.post("/{contract_id}/cancel", response_model=ContractOut)
def cancel_contract(
    contract_id: int,
    payload: CancelContractRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    resolved = normalize_principal(principal)
    if resolved:
        payload.cancelled_by = resolved.role
    updated = RentalService(db).cancel_contract(contract_id, payload)
    return sanitize_contract_out(updated, resolved)


@router.post("/{contract_id}/resolve-negotiation", response_model=ContractOut)
def resolve_negotiation(
    contract_id: int,
    payload: ResolveNegotiationRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    updated = RentalService(db).resolve_negotiation(contract_id, payload)
    return sanitize_contract_out(updated, normalize_principal(principal))


@router.post("/{contract_id}/preview-return", response_model=ExtraFeePreview)
def preview_return_fees(
    contract_id: int,
    payload: ReturnVehicleRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    return RentalService(db).preview_return_fees(contract_id, payload)


@router.post("/{contract_id}/return", response_model=ContractOut)
def return_vehicle_and_checkout(
    contract_id: int,
    payload: ReturnVehicleRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_manage_contract_as_owner(principal, contract)
    updated = RentalService(db).return_vehicle_and_checkout(contract_id, payload)
    return sanitize_contract_out(updated, normalize_principal(principal))


@router.get("/{contract_id}/state-logs", response_model=List[ContractStateLogOut])
def list_contract_state_logs(
    contract_id: int,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    return ContractDAL(db).list_state_logs(contract_id)


@router.get("/{contract_id}/messages", response_model=List[ContractMessageOut])
def list_contract_messages(
    contract_id: int,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    return ContractDAL(db).list_messages(contract_id)


@router.post("/{contract_id}/messages", response_model=ContractMessageOut, status_code=201)
def send_contract_message(
    contract_id: int,
    payload: ContractMessageCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    contract = _get_contract_or_404(db, contract_id)
    assert_can_access_contract(principal, contract)
    resolved = normalize_principal(principal)
    if resolved:
        payload.sender_role = resolved.role
    return RentalService(db).post_contract_message(contract_id, payload)
