from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db, transaction_scope
from app.dal.contract_dal import ContractDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.vehicle_dal import VehicleDAL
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
def get_messages_summary(db: Session = Depends(get_db)):
    msgs = ContractDAL(db).list_all_messages_ordered()
    summary = {}
    for m in msgs:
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
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    return ContractDAL(db).list_detailed(status=status, vehicle_id=vehicle_id)


@router.get("/calendar", response_model=List[ContractOut])
def get_calendar_contracts(
    start_date: date = Query(...),
    end_date: date = Query(...),
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    return ContractDAL(db).get_contracts_overlapping_period(start_date, end_date)


@router.get("/dashboard", response_model=DashboardSummary)
def get_dashboard_summary(db: Session = Depends(get_db)):
    RentalService(db).expire_overdue_contracts()
    vehicle_counts = VehicleDAL(db).get_status_summary()
    rev = ContractDAL(db).get_revenue_summary()
    active_count = len(ContractDAL(db).list_detailed(status=ContractStatus.ACTIVE))
    return DashboardSummary(
        vehicle_status_counts=vehicle_counts,
        total_vehicles=sum(vehicle_counts.values()),
        active_contracts=active_count,
        completed_contracts=rev["completed_contracts"],
        total_revenue=rev["total_revenue"],
        total_extra_fees=rev["total_extra_fees"],
    )


@router.post("", response_model=ContractOut, status_code=201)
def create_contract_and_handover(
    payload: ContractCreateRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).create_contract_and_handover(payload)


@router.post("/{contract_id}/approve", response_model=ContractOut)
def approve_booking_request(
    contract_id: int,
    payload: BookingApprovalRequest = Body(default_factory=BookingApprovalRequest),
    db: Session = Depends(get_db),
):
    return RentalService(db).approve_booking_request(contract_id, payload)


@router.post("/{contract_id}/reject", response_model=ContractOut)
def reject_booking_request(
    contract_id: int,
    payload: BookingRejectionRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).reject_booking_request(contract_id, payload)


@router.post("/{contract_id}/submit-deposit", response_model=ContractOut)
def submit_deposit_proof(
    contract_id: int,
    payload: DepositSubmitRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).submit_deposit_proof(contract_id, payload)


@router.post("/{contract_id}/confirm-deposit", response_model=ContractOut)
def confirm_deposit(
    contract_id: int,
    payload: Optional[DepositConfirmRequest] = Body(default=None),
    db: Session = Depends(get_db),
):
    return RentalService(db).confirm_deposit(contract_id, payload)


@router.post("/{contract_id}/handover", response_model=ContractOut)
def confirm_handover(
    contract_id: int,
    payload: HandoverConfirmRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).confirm_handover(contract_id, payload)


@router.post("/{contract_id}/extensions/preview", response_model=QuoteOut)
def preview_trip_extension(
    contract_id: int,
    payload: ExtensionPreviewRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).preview_extension(contract_id, payload).to_dict()


@router.post("/{contract_id}/extensions", response_model=TripExtensionOut, status_code=201)
def request_trip_extension(
    contract_id: int,
    payload: ExtensionCreateRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).request_extension(contract_id, payload)


@router.post("/{contract_id}/extensions/{extension_id}/resolve", response_model=ContractOut)
def resolve_trip_extension(
    contract_id: int,
    extension_id: int,
    payload: ExtensionResolveRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).resolve_extension(contract_id, extension_id, payload)


@router.post("/{contract_id}/reviews", response_model=ReviewOut, status_code=201)
def submit_contract_two_way_review(
    contract_id: int,
    payload: ContractReviewCreateRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).submit_two_way_review(contract_id, payload)


@router.get("/{contract_id}/cancel-preview", response_model=RefundPreviewOut)
def preview_cancellation(
    contract_id: int,
    cancelled_by: str = Query(default="CUSTOMER"),
    db: Session = Depends(get_db),
):
    return RentalService(db).preview_cancellation(contract_id, cancelled_by=cancelled_by).to_dict()


@router.post("/{contract_id}/cancel", response_model=ContractOut)
def cancel_contract(
    contract_id: int,
    payload: CancelContractRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).cancel_contract(contract_id, payload)


@router.post("/{contract_id}/resolve-negotiation", response_model=ContractOut)
def resolve_negotiation(
    contract_id: int,
    payload: ResolveNegotiationRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).resolve_negotiation(contract_id, payload)


@router.post("/{contract_id}/preview-return", response_model=ExtraFeePreview)
def preview_return_fees(
    contract_id: int,
    payload: ReturnVehicleRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).preview_return_fees(contract_id, payload)


@router.post("/{contract_id}/return", response_model=ContractOut)
def return_vehicle_and_checkout(
    contract_id: int,
    payload: ReturnVehicleRequest,
    db: Session = Depends(get_db),
):
    return RentalService(db).return_vehicle_and_checkout(contract_id, payload)


@router.get("/{contract_id}/state-logs", response_model=List[ContractStateLogOut])
def list_contract_state_logs(contract_id: int, db: Session = Depends(get_db)):
    return ContractDAL(db).list_state_logs(contract_id)


@router.get("/{contract_id}/messages", response_model=List[ContractMessageOut])
def list_contract_messages(contract_id: int, db: Session = Depends(get_db)):
    return ContractDAL(db).list_messages(contract_id)


@router.post("/{contract_id}/messages", response_model=ContractMessageOut, status_code=201)
def send_contract_message(
    contract_id: int,
    payload: ContractMessageCreate,
    db: Session = Depends(get_db),
):
    return RentalService(db).post_contract_message(contract_id, payload)
