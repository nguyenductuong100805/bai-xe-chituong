from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db, transaction_scope
from app.dal.notification_dal import NotificationDAL
from app.schemas.schemas import NotificationInboxOut, NotificationOut
from app.services.rental_service import RentalService

router = APIRouter(prefix="/api/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationInboxOut)
def get_notifications(
    role: str = Query(..., description="CUSTOMER | DRIVER | ADMIN"),
    recipient_id: Optional[int] = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    db: Session = Depends(get_db),
):
    svc = RentalService(db)
    svc.expire_overdue_contracts()
    svc.scan_upcoming_reminders()

    dal = NotificationDAL(db)
    items = dal.list_for_recipient(role, recipient_id=recipient_id, limit=limit)
    unread = dal.count_unread(role, recipient_id=recipient_id)
    return NotificationInboxOut(unread_count=unread, items=items)


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
):
    dal = NotificationDAL(db)
    with transaction_scope(db):
        notif = dal.mark_read(notification_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông báo.")
    return notif


@router.post("/read-all")
def mark_all_notifications_read(
    role: str = Query(...),
    recipient_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
):
    dal = NotificationDAL(db)
    with transaction_scope(db):
        updated = dal.mark_all_read(role, recipient_id=recipient_id)
    return {"updated": updated}
