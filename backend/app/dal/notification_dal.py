from typing import List, Optional

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.dal.base_dal import BaseDAL
from app.models.entities import Notification


class NotificationDAL(BaseDAL[Notification]):
    """Data Access Layer cho bảng thông báo in-app (`notifications`)."""

    def __init__(self, db: Session):
        super().__init__(Notification, db)

    def get_by_dedupe_key(self, dedupe_key: str) -> Optional[Notification]:
        stmt = select(Notification).where(Notification.dedupe_key == dedupe_key)
        return self.db.execute(stmt).scalar_one_or_none()

    def push(
        self,
        recipient_role: str,
        title: str,
        message: str,
        recipient_id: Optional[int] = None,
        category: str = "BOOKING_STATE",
        contract_id: Optional[int] = None,
        vehicle_id: Optional[int] = None,
        dedupe_key: Optional[str] = None,
    ) -> Optional[Notification]:
        role = recipient_role.upper()
        if role in ("CUSTOMER", "DRIVER") and recipient_id is None:
            return None
        if dedupe_key and self.get_by_dedupe_key(dedupe_key):
            return None

        notif = Notification(
            recipient_role=role,
            recipient_id=recipient_id,
            category=category,
            title=title,
            message=message,
            contract_id=contract_id,
            vehicle_id=vehicle_id,
            dedupe_key=dedupe_key,
            is_read=False,
        )
        self.db.add(notif)
        self.db.flush()
        return notif

    def _recipient_clause(self, role: str, recipient_id: Optional[int]):
        role_up = role.upper()
        if role_up == "ADMIN":
            return Notification.recipient_role == "ADMIN"
        return and_(
            Notification.recipient_role == role_up,
            or_(Notification.recipient_id == recipient_id, Notification.recipient_id.is_(None)),
        )

    def list_for_recipient(
        self, recipient_role: str, recipient_id: Optional[int] = None, limit: int = 50
    ) -> List[Notification]:
        stmt = (
            select(Notification)
            .where(self._recipient_clause(recipient_role, recipient_id))
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def count_unread(
        self, recipient_role: str, recipient_id: Optional[int] = None
    ) -> int:
        stmt = select(func.count(Notification.id)).where(
            self._recipient_clause(recipient_role, recipient_id),
            Notification.is_read.is_(False),
        )
        return int(self.db.execute(stmt).scalar_one() or 0)

    def mark_read(self, notification_id: int) -> Optional[Notification]:
        notif = self.get_by_id(notification_id)
        if notif and not notif.is_read:
            notif.is_read = True
            self.db.add(notif)
            self.db.flush()
        return notif

    def mark_all_read(self, recipient_role: str, recipient_id: Optional[int] = None) -> int:
        stmt = (
            update(Notification)
            .where(
                self._recipient_clause(recipient_role, recipient_id),
                Notification.is_read.is_(False),
            )
            .values(is_read=True)
        )
        res = self.db.execute(stmt)
        self.db.flush()
        return int(res.rowcount or 0)
