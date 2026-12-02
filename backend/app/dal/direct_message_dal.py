from typing import Dict, List, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.dal.base_dal import BaseDAL
from app.models.entities import Customer, DirectMessage, DriverProfile, UserAccount


class DirectMessageDAL(BaseDAL[DirectMessage]):
    """Data Access Layer quản lý tin nhắn riêng 1-1 giữa Ban quản trị (Admin) và Chủ xe / Khách hàng."""

    def __init__(self, db: Session):
        super().__init__(DirectMessage, db)

    def list_thread_messages(self, user_id: int) -> List[DirectMessage]:
        stmt = (
            select(DirectMessage)
            .where(DirectMessage.user_id == user_id)
            .order_by(DirectMessage.created_at.asc(), DirectMessage.id.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def mark_thread_read(self, user_id: int, reader_role: str) -> int:
        """
        Đánh dấu đã đọc các tin nhắn phía đối phương gửi tới:
        - Nếu ADMIN mở xem: đánh dấu đã đọc các tin do CUSTOMER/DRIVER gửi.
        - Nếu CUSTOMER/DRIVER mở xem: đánh dấu đã đọc các tin do ADMIN gửi.
        """
        if reader_role == "ADMIN":
            stmt = (
                update(DirectMessage)
                .where(
                    DirectMessage.user_id == user_id,
                    DirectMessage.sender_role != "ADMIN",
                    DirectMessage.is_read.is_(False),
                )
                .values(is_read=True)
            )
        else:
            stmt = (
                update(DirectMessage)
                .where(
                    DirectMessage.user_id == user_id,
                    DirectMessage.sender_role == "ADMIN",
                    DirectMessage.is_read.is_(False),
                )
                .values(is_read=True)
            )
        res = self.db.execute(stmt)
        self.db.flush()
        return int(res.rowcount or 0)

    def count_unread_for_user(self, user_id: int) -> int:
        """Số tin nhắn từ Admin mà tài khoản user_id chưa đọc."""
        stmt = select(func.count(DirectMessage.id)).where(
            DirectMessage.user_id == user_id,
            DirectMessage.sender_role == "ADMIN",
            DirectMessage.is_read.is_(False),
        )
        return int(self.db.execute(stmt).scalar() or 0)

    def count_total_unread_for_admin(self) -> int:
        """Tổng số tin nhắn từ tất cả Chủ xe & Khách hàng mà Admin chưa đọc."""
        stmt = select(func.count(DirectMessage.id)).where(
            DirectMessage.sender_role != "ADMIN",
            DirectMessage.is_read.is_(False),
        )
        return int(self.db.execute(stmt).scalar() or 0)

    def list_all_user_threads_for_admin(self) -> List[Dict]:
        """
        Liệt kê toàn bộ tài khoản Chủ xe (DRIVER) & Khách hàng (CUSTOMER) kèm:
        - Họ tên, @username, vai trò, SĐT, avatar_url
        - Số tin chưa đọc gửi tới Admin
        - Tin nhắn mới nhất & thời gian nhắn
        Giúp Admin vừa xem hộp thư đang chat vừa tìm bất kỳ người dùng nào để nhắn tin riêng.
        """
        users_stmt = (
            select(
                UserAccount,
                Customer.phone.label("cust_phone"),
                Customer.avatar_url.label("cust_avatar"),
                DriverProfile.phone.label("drv_phone"),
                DriverProfile.avatar_url.label("drv_avatar"),
            )
            .outerjoin(Customer, Customer.id == UserAccount.customer_id)
            .outerjoin(DriverProfile, DriverProfile.id == UserAccount.driver_id)
            .where(UserAccount.role.in_(["CUSTOMER", "DRIVER"]))
            .order_by(UserAccount.id.desc())
        )
        user_rows = list(self.db.execute(users_stmt).all())

        unread_stmt = (
            select(DirectMessage.user_id, func.count(DirectMessage.id))
            .where(
                DirectMessage.sender_role != "ADMIN",
                DirectMessage.is_read.is_(False),
            )
            .group_by(DirectMessage.user_id)
        )
        unread_map = {uid: int(cnt) for uid, cnt in self.db.execute(unread_stmt).all()}

        latest_sub = (
            select(
                DirectMessage.user_id,
                func.max(DirectMessage.id).label("max_id"),
            )
            .group_by(DirectMessage.user_id)
            .subquery()
        )
        latest_msgs_stmt = select(DirectMessage).join(
            latest_sub, DirectMessage.id == latest_sub.c.max_id
        )
        latest_map: Dict[int, DirectMessage] = {
            m.user_id: m for m in self.db.execute(latest_msgs_stmt).scalars().all()
        }

        summaries: List[Dict] = []
        for u, cust_phone, cust_avatar, drv_phone, drv_avatar in user_rows:
            last_msg: Optional[DirectMessage] = latest_map.get(u.id)
            summaries.append(
                {
                    "user_id": u.id,
                    "username": u.username,
                    "role": u.role,
                    "full_name": u.full_name,
                    "avatar_url": u.avatar_url or cust_avatar or drv_avatar,
                    "phone": cust_phone or drv_phone,
                    "unread_count": unread_map.get(u.id, 0),
                    "last_message": last_msg.message if last_msg else None,
                    "last_sender_role": last_msg.sender_role if last_msg else None,
                    "last_message_at": last_msg.created_at if last_msg else None,
                }
            )

        # Sắp xếp: ưu tiên người có tin chưa đọc -> có tin nhắn gần nhất -> tài khoản mới
        summaries.sort(
            key=lambda item: (
                1 if item["unread_count"] > 0 else 0,
                item["last_message_at"].timestamp() if item["last_message_at"] else 0.0,
                item["user_id"],
            ),
            reverse=True,
        )
        return summaries
