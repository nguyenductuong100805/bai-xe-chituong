from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db, transaction_scope
from app.core.security import Principal, require_principal, require_roles
from app.dal.auth_dal import AuthDAL
from app.dal.direct_message_dal import DirectMessageDAL
from app.dal.notification_dal import NotificationDAL
from app.models.entities import DirectMessage
from app.schemas.schemas import (
    DirectMessageOut,
    DirectMessageSendRequest,
    DirectMessageThreadSummaryOut,
)

router = APIRouter(prefix="/api/direct-messages", tags=["Direct Admin Messages"])


@router.get("/unread-count")
def get_direct_unread_count(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    dal = DirectMessageDAL(db)
    if principal.role == "ADMIN":
        return {"unread_count": dal.count_total_unread_for_admin()}
    return {"unread_count": dal.count_unread_for_user(principal.user_id)}


@router.get("/threads", response_model=List[DirectMessageThreadSummaryOut])
def list_admin_direct_threads(
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    return DirectMessageDAL(db).list_all_user_threads_for_admin()


@router.get("/my-thread", response_model=List[DirectMessageOut])
def get_my_direct_thread_with_admin(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    if principal.role == "ADMIN":
        raise HTTPException(
            status_code=400,
            detail="Quản trị viên vui lòng chọn một tài khoản Chủ xe hoặc Khách hàng để xem hội thoại.",
        )
    dal = DirectMessageDAL(db)
    with transaction_scope(db):
        dal.mark_thread_read(principal.user_id, reader_role=principal.role)
    return dal.list_thread_messages(principal.user_id)


@router.get("/thread/{target_user_id}", response_model=List[DirectMessageOut])
def get_user_thread_for_admin(
    target_user_id: int,
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    target_user = AuthDAL(db).get_by_id(target_user_id)
    if not target_user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản người dùng.")
    dal = DirectMessageDAL(db)
    with transaction_scope(db):
        dal.mark_thread_read(target_user_id, reader_role="ADMIN")
    return dal.list_thread_messages(target_user_id)


@router.post("/send", response_model=DirectMessageOut, status_code=201)
def send_direct_message(
    payload: DirectMessageSendRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    auth_dal = AuthDAL(db)
    dm_dal = DirectMessageDAL(db)
    notif_dal = NotificationDAL(db)

    sender_acc = auth_dal.get_by_id(principal.user_id)
    sender_display = (
        sender_acc.full_name
        if sender_acc
        else ("Ban quản trị Bãi Xe Chí Tường" if principal.role == "ADMIN" else principal.username)
    )

    if principal.role == "ADMIN":
        if not payload.target_user_id:
            raise HTTPException(
                status_code=400,
                detail="Vui lòng chọn tài khoản Chủ xe hoặc Khách hàng cần gửi tin nhắn.",
            )
        target_user = auth_dal.get_by_id(payload.target_user_id)
        if not target_user or target_user.role == "ADMIN":
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản người nhận hợp lệ.")
        thread_user_id = target_user.id
    else:
        target_user = sender_acc
        thread_user_id = principal.user_id

    clean_text = payload.message.strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")

    with transaction_scope(db):
        msg = dm_dal.create(
            DirectMessage(
                user_id=thread_user_id,
                sender_role=principal.role,
                sender_name=sender_display,
                message=clean_text,
                image_url=payload.image_url,
                is_read=False,
            )
        )

        # Đồng thời đẩy thông báo chuông cho phía người nhận
        preview = clean_text if len(clean_text) <= 80 else f"{clean_text[:77]}..."
        if principal.role == "ADMIN" and target_user:
            if target_user.role == "CUSTOMER" and target_user.customer_id:
                notif_dal.push(
                    recipient_role="CUSTOMER",
                    recipient_id=target_user.customer_id,
                    category="DIRECT_MESSAGE",
                    title="Tin nhắn mới từ Ban quản trị",
                    message=preview,
                )
            elif target_user.role == "DRIVER" and target_user.driver_id:
                notif_dal.push(
                    recipient_role="DRIVER",
                    recipient_id=target_user.driver_id,
                    category="DIRECT_MESSAGE",
                    title="Tin nhắn mới từ Ban quản trị",
                    message=preview,
                )
        else:
            role_label = "Chủ xe" if principal.role == "DRIVER" else "Khách hàng"
            notif_dal.push(
                recipient_role="ADMIN",
                recipient_id=None,
                category="DIRECT_MESSAGE",
                title=f"Tin nhắn từ {role_label} {sender_display}",
                message=preview,
            )

    return msg
