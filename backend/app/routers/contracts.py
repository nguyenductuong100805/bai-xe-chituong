from datetime import date
import time
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select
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
    sanitize_vehicle_out,
)
from app.dal.auth_dal import AuthDAL
from app.dal.contract_dal import ContractDAL
from app.dal.direct_message_dal import DirectMessageDAL
from app.dal.notification_dal import NotificationDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.report_dal import ReportDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import Vehicle
from app.models.enums import ContractStatus
from app.routers.auth import _build_auth_response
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
    NotificationOut,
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

_LAST_EXPIRY_SWEEP_TS: float = 0.0


def _throttled_expire_overdue(db: Session, min_interval_sec: float = 20.0) -> None:
    global _LAST_EXPIRY_SWEEP_TS
    now_ts = time.monotonic()
    if now_ts - _LAST_EXPIRY_SWEEP_TS < min_interval_sec:
        return
    _LAST_EXPIRY_SWEEP_TS = now_ts
    RentalService(db).expire_overdue_contracts()


def _resolve_actor_scope(db: Session, principal: Principal):
    auth_dal = AuthDAL(db)
    user = auth_dal.get_by_id(principal.user_id)
    eff_customer_id = principal.customer_id or (user.customer_id if user else None)
    eff_driver_id = principal.driver_id or (user.driver_id if user else None)
    driver_phone = None
    if principal.role == "DRIVER" and eff_driver_id:
        drv = auth_dal.get_driver_by_id(eff_driver_id)
        if drv and drv.phone:
            driver_phone = drv.phone.strip()
            # Tự động gắn driver_id cho các xe cũ cùng SĐT tài xế nhưng bị khuyết driver_id
            orphan_vehs = list(
                db.execute(
                    select(Vehicle).where(
                        Vehicle.driver_id.is_(None),
                        Vehicle.driver_phone == driver_phone,
                    )
                )
                .scalars()
                .all()
            )
            if orphan_vehs:
                with transaction_scope(db):
                    for ov in orphan_vehs:
                        ov.driver_id = eff_driver_id
                        db.add(ov)
    resolved_principal = Principal(
        user_id=principal.user_id,
        username=principal.username,
        role=principal.role,
        customer_id=eff_customer_id,
        driver_id=eff_driver_id,
    )
    return auth_dal, user, resolved_principal, eff_customer_id, eff_driver_id, driver_phone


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


@router.get("/workspace-sync")
def workspace_sync(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    """
    Điểm đồng bộ hợp nhất 1-chạm cho toàn bộ giao diện (Khách hàng, Chủ xe, Admin):
    Chỉ mở 1 phiên kết nối CSDL duy nhất thay cho 6–7 request rời rạc, loại bỏ hoàn toàn
    hiện tượng nghẽn pool trên Serverless và chống nhấp nháy mất danh sách đơn.
    """
    _throttled_expire_overdue(db)
    auth_dal, user, resolved, eff_cid, eff_did, drv_phone = _resolve_actor_scope(db, principal)
    contract_dal = ContractDAL(db)
    veh_dal = VehicleDAL(db)

    profile_out = _build_auth_response(auth_dal, user).model_dump(mode="json") if user else None

    vehs = veh_dal.list_all_ordered(
        public_only=(resolved.role == "CUSTOMER"),
        slim_media=True,
    )
    sanitized_vehicles = [
        sanitize_vehicle_out(v, resolved).model_dump(mode="json") for v in vehs
    ]

    if resolved.role == "ADMIN":
        ctrs = contract_dal.list_detailed(slim_media=True)
    elif resolved.role == "CUSTOMER":
        ctrs = contract_dal.list_detailed(customer_id=eff_cid or -1, slim_media=True)
    elif resolved.role == "DRIVER":
        ctrs = contract_dal.list_detailed(
            driver_id=eff_did or -1,
            driver_phone=drv_phone,
            slim_media=True,
        )
    else:
        ctrs = []

    sanitized_contracts = [
        sanitize_contract_out(c, resolved).model_dump(mode="json") for c in ctrs
    ]
    contract_ids = [c.id for c in ctrs]
    messages_summary = contract_dal.get_messages_summary_map(contract_ids)

    direct_unread_count = 0
    try:
        with db.begin_nested():
            dm_dal = DirectMessageDAL(db)
            if resolved.role == "ADMIN":
                direct_unread_count = dm_dal.count_unread_for_admin()
            else:
                direct_unread_count = dm_dal.count_unread_for_user(resolved.user_id)
    except Exception:
        direct_unread_count = 0

    notif_payload = {"unread_count": 0, "items": []}
    try:
        with db.begin_nested():
            notif_dal = NotificationDAL(db)
            recip_id = (
                eff_cid
                if resolved.role == "CUSTOMER"
                else (eff_did if resolved.role == "DRIVER" else None)
            )
            items = notif_dal.list_for_recipient(resolved.role, recip_id, limit=30)
            unread_n = notif_dal.count_unread(resolved.role, recip_id)
            notif_payload = {
                "unread_count": unread_n,
                "items": [NotificationOut.model_validate(it).model_dump(mode="json") for it in items],
            }
    except Exception:
        notif_payload = {"unread_count": 0, "items": []}

    dashboard = None
    if resolved.role == "ADMIN":
        try:
            with db.begin_nested():
                raw_dash = ReportDAL(db).get_admin_dashboard_summary()
                dashboard = DashboardSummary.model_validate(raw_dash).model_dump(mode="json")
        except Exception:
            dashboard = None

    return {
        "profile": profile_out,
        "vehicles": sanitized_vehicles,
        "contracts": sanitized_contracts,
        "messages_summary": messages_summary,
        "direct_unread_count": direct_unread_count,
        "notifications": notif_payload,
        "dashboard": dashboard,
    }


@router.get("/messages-summary")
def get_messages_summary(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    _, _, resolved, eff_cid, eff_did, drv_phone = _resolve_actor_scope(db, principal)
    contract_dal = ContractDAL(db)
    if resolved.role == "ADMIN":
        return contract_dal.get_messages_summary_map(None)
    if resolved.role == "CUSTOMER":
        ctrs = contract_dal.list_detailed(customer_id=eff_cid or -1, slim_media=True)
    elif resolved.role == "DRIVER":
        ctrs = contract_dal.list_detailed(
            driver_id=eff_did or -1, driver_phone=drv_phone, slim_media=True
        )
    else:
        ctrs = []
    return contract_dal.get_messages_summary_map([c.id for c in ctrs])


@router.get("", response_model=List[ContractOut])
def list_contracts(
    status: Optional[ContractStatus] = Query(default=None),
    vehicle_id: Optional[int] = Query(default=None),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    _throttled_expire_overdue(db)
    _, _, resolved, eff_cid, eff_did, drv_phone = _resolve_actor_scope(db, principal)
    contract_dal = ContractDAL(db)
    if resolved.role == "ADMIN":
        visible = contract_dal.list_detailed(status=status, vehicle_id=vehicle_id, slim_media=True)
    elif resolved.role == "CUSTOMER":
        visible = contract_dal.list_detailed(
            status=status,
            vehicle_id=vehicle_id,
            customer_id=eff_cid or -1,
            slim_media=True,
        )
    elif resolved.role == "DRIVER":
        visible = contract_dal.list_detailed(
            status=status,
            vehicle_id=vehicle_id,
            driver_id=eff_did or -1,
            driver_phone=drv_phone,
            slim_media=True,
        )
    else:
        visible = []
    return [sanitize_contract_out(c, resolved) for c in visible]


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
