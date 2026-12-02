import os
from typing import List

from fastapi import APIRouter, Depends, HTTPException
import httpx
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dal.policy_dal import PolicyDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.enums import RentalType, VehicleStatus

router = APIRouter(prefix="/api/chat", tags=["AI Chatbot"])

GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


class ChatMessage(BaseModel):
    role: str  # "user" | "model"
    text: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: List[ChatMessage] = Field(default_factory=list)


def _build_system_context(db: Session) -> str:
    vehicles = VehicleDAL(db).list_all_ordered(public_only=True)
    policies = PolicyDAL(db).get_policy_map()
    deposit_pct = int(policies.get("deposit_rate", 0.30) * 100)
    grace_h = policies.get("free_cancel_grace_hours", 1.0)
    min_days = policies.get("partial_refund_min_days", 2.0)
    partial_pct = int(policies.get("partial_refund_rate", 0.70) * 100)
    fuel_fee = int(policies.get("fuel_fee_per_10_percent", 150000.0))

    if vehicles:
        lines = []
        for v in vehicles:
            status_vn = {
                VehicleStatus.AVAILABLE: "Đang rảnh (Có thể đặt)",
                VehicleStatus.RENTED: "Đang thuê",
                VehicleStatus.MAINTENANCE: "Đang bảo trì",
            }.get(v.status, str(v.status))
            type_vn = "Tự lái" if v.rental_type == RentalType.SELF_DRIVE else "Có tài xế"
            book_mode = "Đặt xe nhanh" if v.instant_book else "Chờ chủ xe duyệt"
            collateral_vn = "Hỗ trợ Miễn thế chấp" if v.no_collateral else "Yêu cầu thế chấp"
            delivery_vn = (
                f"Giao tận nơi (miễn phí {v.delivery_free_km}km đầu, sau đó {int(v.delivery_fee_per_km):,}đ/km)"
                if v.delivery_available
                else "Nhận xe tại bãi"
            )
            lines.append(
                f"- {v.brand} {v.model} ({v.year}, {v.seats} chỗ, {v.transmission}, {v.fuel_type}) | "
                f"Biển số: {v.license_plate} | Khu vực: {v.location_district}, {v.location_city} | "
                f"Hình thức: {type_vn} ({book_mode}) | Trạng thái: {status_vn} | "
                f"Giá ngày thường: {int(v.daily_rate):,}đ, Giá tháng: {int(v.monthly_rate):,}đ | "
                f"Định mức: {v.daily_km_limit} km/ngày (vượt {int(v.extra_km_fee):,}đ/km), quá giờ {int(v.late_hour_fee):,}đ/giờ | "
                f"{collateral_vn} | {delivery_vn} | Tiện nghi: {v.features}"
            )
        fleet_info = "\n".join(lines)
    else:
        fleet_info = "Hiện chưa có xe nào được đăng lên hệ thống."

    return f"""Bạn là Trợ lý AI tư vấn khách hàng chính thức của sàn cho thuê ô tô **Nhà Xe Chí Tường**.
Hãy trả lời bằng tiếng Việt thân thiện, ngắn gọn, rõ ràng, trung thực dựa trên dữ liệu thật bên dưới. Không bịa đặt xe hoặc giá không có trong danh sách.

=== NỘI QUY & CHÍNH SÁCH ĐỘNG CỦA SÀN NHÀ XE CHÍ TƯỜNG ===
1. Giấy tờ nhận xe: Khách thuê cần xuất trình CCCD gắn chip bản gốc + Giấy phép lái xe (GPLX) hợp lệ (nếu thuê tự lái).
2. Đặt cọc giữ chỗ: {deposit_pct}% tổng giá trị hợp đồng; phần còn lại thanh toán khi nhận xe.
3. Chính sách hủy đơn: Hủy trong {grace_h:g} giờ đầu sau khi đặt được hoàn 100% cọc; hủy trước giờ nhận ≥ {min_days:g} ngày được hoàn {partial_pct}% cọc; hủy sát giờ mất cọc (hoặc gửi Thương lượng hủy cho chủ xe).
4. Thế chấp tài sản khi nhận xe: Tiền mặt 15.000.000đ hoặc Xe máy kèm cà vẹt gốc (trừ các xe có hỗ trợ "Miễn thế chấp").
5. Phí nhiên liệu thiếu: {fuel_fee:,}đ cho mỗi 10% bình xăng/pin bị thiếu so với lúc bàn giao.
6. Phí vượt định mức km & quá giờ: Tính theo quy định riêng của từng chủ xe bên dưới.

=== DANH SÁCH XE THỰC TẾ HIỆN CÓ TRÊN SÀN ===
{fleet_info}
"""


@router.post("")
async def ask_chatbot(payload: ChatRequest, db: Session = Depends(get_db)):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Chatbot chưa được cấu hình GEMINI_API_KEY trên server.",
        )

    system_prompt = _build_system_context(db)
    contents = []
    for item in payload.history[-10:]:
        role = "model" if item.role == "model" else "user"
        contents.append({"role": role, "parts": [{"text": item.text}]})
    contents.append({"role": "user", "parts": [{"text": payload.message}]})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 700,
        },
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.post(
            url,
            params={"key": api_key},
            headers={"Content-Type": "application/json"},
            json=body,
        )

    if resp.status_code != 200:
        err_detail = resp.text
        try:
            err_json = resp.json()
            err_detail = err_json.get("error", {}).get("message", resp.text)
        except Exception:
            pass
        raise HTTPException(
            status_code=502,
            detail=f"Lỗi từ Gemini API ({resp.status_code}): {err_detail}",
        )

    data = resp.json()
    try:
        reply_text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        reply_text = "Xin lỗi, mình chưa thể phản hồi câu hỏi này ngay lúc này."

    return {"reply": reply_text}
