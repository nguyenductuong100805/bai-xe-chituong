import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import time
from typing import Iterable, Optional
import urllib.parse
import urllib.request

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import (
    ACCESS_TOKEN_EXPIRE_HOURS,
    APP_SECRET_KEY,
    SUPABASE_KYC_BUCKET,
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_URL,
)
from app.dal.auth_dal import AuthDAL
from app.models.entities import Customer, RentalContract, Vehicle
from app.models.enums import ContractStatus
from app.schemas.schemas import ContractOut, CustomerOut, IncidentOut, VehicleDetailOut, VehicleOut

CONFIRMED_OR_LATER_STATUSES = {
    ContractStatus.CONFIRMED,
    ContractStatus.PENDING_HANDOVER,
    ContractStatus.NEGOTIATING_CANCEL,
    ContractStatus.ACTIVE,
    ContractStatus.COMPLETED,
}

MASKED_ADDRESS_MESSAGE = "Địa chỉ bãi xe chi tiết sẽ hiển thị sau khi đơn đặt xe được xác nhận cọc"


@dataclass
class Principal:
    user_id: int
    username: str
    role: str  # ADMIN | CUSTOMER | DRIVER
    customer_id: Optional[int] = None
    driver_id: Optional[int] = None


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def _sign_bytes(data: bytes) -> str:
    sig = hmac.new(APP_SECRET_KEY.encode("utf-8"), data, hashlib.sha256).digest()
    return _b64url_encode(sig)


def create_access_token(
    *,
    user_id: int,
    username: str,
    role: str,
    customer_id: Optional[int] = None,
    driver_id: Optional[int] = None,
    ttl_seconds: Optional[int] = None,
) -> str:
    exp = int(time.time()) + (ttl_seconds if ttl_seconds is not None else ACCESS_TOKEN_EXPIRE_HOURS * 3600)
    payload = {
        "typ": "access",
        "uid": user_id,
        "usr": username,
        "role": role.upper(),
        "cid": customer_id,
        "did": driver_id,
        "exp": exp,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _sign_bytes(payload_b64.encode("ascii"))
    return f"{payload_b64}.{signature}"


def decode_access_token(token: str) -> Principal:
    try:
        payload_b64, signature = token.strip().split(".", 1)
    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail="Phiên đăng nhập không hợp lệ. Vui lòng đăng nhập lại.",
        ) from exc

    expected_sig = _sign_bytes(payload_b64.encode("ascii"))
    if not hmac.compare_digest(signature, expected_sig):
        raise HTTPException(
            status_code=401,
            detail="Xác thực tài khoản không hợp lệ. Vui lòng đăng nhập lại.",
        )

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=401,
            detail="Phiên đăng nhập bị lỗi định dạng. Vui lòng đăng nhập lại.",
        ) from exc

    if payload.get("typ") != "access" or int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(
            status_code=401,
            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại để tiếp tục.",
        )

    return Principal(
        user_id=int(payload["uid"]),
        username=str(payload["usr"]),
        role=str(payload["role"]).upper(),
        customer_id=payload.get("cid"),
        driver_id=payload.get("did"),
    )


def get_optional_principal(
    authorization: Optional[str] = Header(default=None),
) -> Optional[Principal]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        return None
    return decode_access_token(parts[1].strip())


def require_principal(
    principal: Optional[Principal] = Depends(get_optional_principal),
) -> Principal:
    if principal is None:
        raise HTTPException(
            status_code=401,
            detail="Vui lòng đăng nhập để thực hiện thao tác này.",
        )
    return principal


def require_roles(*allowed_roles: str):
    normalized = {r.upper() for r in allowed_roles}

    def _dep(principal: Principal = Depends(require_principal)) -> Principal:
        if principal.role not in normalized:
            raise HTTPException(
                status_code=403,
                detail="Tài khoản của bạn không có quyền thực hiện chức năng này.",
            )
        return principal

    return _dep


# ==============================================================================
# KIỂM TRA QUYỀN SỞ HỮU (CHỦ XE A KHÔNG SỬA ĐƯỢC XE/ĐƠN CỦA CHỦ XE B)
# ==============================================================================

def is_resolved_principal(obj) -> bool:
    return isinstance(obj, Principal)


def normalize_principal(obj) -> Optional[Principal]:
    return obj if isinstance(obj, Principal) else None


def assert_can_manage_vehicle(principal: Optional[Principal], vehicle: Vehicle) -> None:
    if not isinstance(principal, Principal):
        if principal is not None:
            return
        raise HTTPException(
            status_code=401,
            detail="Vui lòng đăng nhập bằng tài khoản Chủ xe hoặc Quản trị viên để quản lý xe.",
        )
    if principal.role == "ADMIN":
        return
    if principal.role == "DRIVER":
        if vehicle.driver_id is not None and principal.driver_id == vehicle.driver_id:
            return
        raise HTTPException(
            status_code=403,
            detail="Bạn không có quyền chỉnh sửa hoặc thao tác trên xe của chủ xe khác.",
        )
    raise HTTPException(
        status_code=403,
        detail="Tài khoản khách hàng không có quyền quản lý thông tin xe.",
    )


def assert_can_manage_contract_as_owner(principal: Optional[Principal], contract: RentalContract) -> None:
    if not isinstance(principal, Principal):
        if principal is not None:
            return
        raise HTTPException(
            status_code=401,
            detail="Vui lòng đăng nhập bằng tài khoản Chủ xe hoặc Quản trị viên để xử lý đơn đặt xe.",
        )
    if principal.role == "ADMIN":
        return
    if principal.role == "DRIVER":
        vehicle_owner_id = contract.vehicle.driver_id if contract.vehicle else None
        if vehicle_owner_id is not None and principal.driver_id == vehicle_owner_id:
            return
        raise HTTPException(
            status_code=403,
            detail="Bạn không có quyền duyệt hoặc thao tác trên đơn đặt xe thuộc chủ xe khác.",
        )
    raise HTTPException(
        status_code=403,
        detail="Chỉ chủ xe của chuyến đi này hoặc Quản trị viên mới được phép thực hiện thao tác này.",
    )


def assert_can_access_contract(principal: Optional[Principal], contract: RentalContract) -> None:
    """Cho phép Khách hàng của đơn, Chủ xe sở hữu xe trong đơn hoặc Quản trị viên."""
    if not isinstance(principal, Principal):
        if principal is not None:
            return
        raise HTTPException(
            status_code=401,
            detail="Vui lòng đăng nhập để xem hoặc thao tác trên đơn đặt xe này.",
        )
    if principal.role == "ADMIN":
        return
    if principal.role == "CUSTOMER":
        if principal.customer_id == contract.customer_id:
            return
        raise HTTPException(
            status_code=403,
            detail="Bạn không có quyền truy cập đơn đặt xe của khách hàng khác.",
        )
    if principal.role == "DRIVER":
        vehicle_owner_id = contract.vehicle.driver_id if contract.vehicle else None
        if vehicle_owner_id is not None and principal.driver_id == vehicle_owner_id:
            return
        raise HTTPException(
            status_code=403,
            detail="Bạn không có quyền truy cập đơn đặt xe của chủ xe khác.",
        )
    raise HTTPException(status_code=403, detail="Bạn không có quyền thực hiện thao tác này.")


# ==============================================================================
# CHE DỮ LIỆU NHẠY CẢM (SĐT, ĐỊA CHỈ BÃI XE, CCCD/GPLX TRƯỚC KHI CONFIRMED)
# ==============================================================================

def mask_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return phone
    cleaned = phone.strip()
    if len(cleaned) <= 5:
        return "***"
    return f"{cleaned[:3]}****{cleaned[-3:]}"


def mask_identifier(val: Optional[str]) -> Optional[str]:
    if not val:
        return val
    cleaned = val.strip()
    if len(cleaned) <= 4:
        return "****"
    return f"{cleaned[:3]}******{cleaned[-3:]}"


def sanitize_vehicle_out(
    vehicle: Vehicle,
    principal: Optional[Principal] = None,
    *,
    is_detail: bool = False,
    extra_detail: Optional[dict] = None,
):
    principal = normalize_principal(principal)
    is_owner_or_admin = bool(
        principal
        and (
            principal.role == "ADMIN"
            or (principal.role == "DRIVER" and vehicle.driver_id is not None and principal.driver_id == vehicle.driver_id)
        )
    )
    base_model = VehicleDetailOut.model_validate(vehicle) if is_detail else VehicleOut.model_validate(vehicle)
    data = base_model.model_dump()
    if getattr(vehicle, "driver", None) and getattr(vehicle.driver, "avatar_url", None):
        data["driver_avatar_url"] = vehicle.driver.avatar_url
    if extra_detail and is_detail:
        data.update(extra_detail)
    if not is_owner_or_admin:
        if data.get("driver_phone"):
            data["driver_phone"] = mask_phone(data["driver_phone"])
        if data.get("vehicle_address"):
            data["vehicle_address"] = MASKED_ADDRESS_MESSAGE
    return VehicleDetailOut(**data) if is_detail else VehicleOut(**data)


def sanitize_customer_out(
    customer: Customer,
    principal: Optional[Principal] = None,
    *,
    unlocked_for_contract: bool = False,
) -> CustomerOut:
    principal = normalize_principal(principal)
    data = CustomerOut.model_validate(customer).model_dump()
    is_self_or_admin = bool(
        principal
        and (
            principal.role == "ADMIN"
            or (principal.role == "CUSTOMER" and principal.customer_id == customer.id)
        )
    )
    # Không trả trực tiếp link gốc ảnh GPLX/CCCD ra danh sách chung; xem qua Signed URL có thời hạn
    if not is_self_or_admin:
        data["license_front_url"] = None
        data["license_back_url"] = None

    if not is_self_or_admin and not unlocked_for_contract:
        data["phone"] = mask_phone(data.get("phone")) or "***"
        data["id_card"] = mask_identifier(data.get("id_card")) or "****"
        if data.get("driver_license"):
            data["driver_license"] = mask_identifier(data.get("driver_license"))
    return CustomerOut(**data)


def sanitize_contract_out(
    contract: RentalContract,
    principal: Optional[Principal] = None,
) -> ContractOut:
    principal = normalize_principal(principal)
    out = ContractOut.model_validate(contract)
    data = out.model_dump()

    is_admin = bool(principal and principal.role == "ADMIN")
    is_unlocked = is_admin or (contract.status in CONFIRMED_OR_LATER_STATUSES)
    data["contact_unlocked"] = is_unlocked

    # Luôn ẩn đường dẫn thô của ảnh GPLX trong payload hợp đồng để bắt buộc đi qua Signed URL
    if data.get("customer"):
        data["customer"]["license_front_url"] = None
        data["customer"]["license_back_url"] = None
        if not is_unlocked:
            is_self_customer = bool(
                principal and principal.role == "CUSTOMER" and principal.customer_id == contract.customer_id
            )
            if not is_self_customer:
                data["customer"]["phone"] = mask_phone(data["customer"].get("phone")) or "***"
                data["customer"]["id_card"] = mask_identifier(data["customer"].get("id_card")) or "****"
                if data["customer"].get("driver_license"):
                    data["customer"]["driver_license"] = mask_identifier(data["customer"].get("driver_license"))

    if data.get("vehicle"):
        if getattr(contract, "vehicle", None) and getattr(contract.vehicle, "driver", None):
            if contract.vehicle.driver.avatar_url:
                data["vehicle"]["driver_avatar_url"] = contract.vehicle.driver.avatar_url
        if not is_unlocked:
            is_vehicle_owner = bool(
                principal
                and principal.role == "DRIVER"
                and contract.vehicle
                and contract.vehicle.driver_id is not None
                and principal.driver_id == contract.vehicle.driver_id
            )
            if not is_vehicle_owner:
                if data["vehicle"].get("driver_phone"):
                    data["vehicle"]["driver_phone"] = mask_phone(data["vehicle"]["driver_phone"])
                if data["vehicle"].get("vehicle_address"):
                    data["vehicle"]["vehicle_address"] = MASKED_ADDRESS_MESSAGE

    # Điền thêm thông tin phụ trợ dễ đọc cho danh sách sự cố trên hợp đồng
    if data.get("incidents"):
        enriched_incidents = []
        veh_plate = contract.vehicle.license_plate if contract.vehicle else None
        veh_name = f"{contract.vehicle.brand} {contract.vehicle.model}" if contract.vehicle else None
        cust_name = contract.customer.full_name if contract.customer else None
        for inc in data["incidents"]:
            inc["contract_code"] = contract.contract_code
            inc["vehicle_plate"] = veh_plate
            inc["vehicle_name"] = veh_name
            inc["customer_name"] = cust_name
            enriched_incidents.append(inc)
        data["incidents"] = enriched_incidents

    return ContractOut(**data)


# ==============================================================================
# SIGNED URL CÓ HẠN CHO HỒ SƠ NHẠY CẢM (ẢNH CCCD / GPLX)
# ==============================================================================

def assert_can_view_customer_kyc(db: Session, principal: Optional[Principal], customer_id: int) -> None:
    if principal is None:
        raise HTTPException(
            status_code=401,
            detail="Vui lòng đăng nhập để xem hồ sơ giấy tờ xác thực.",
        )
    if principal.role == "ADMIN":
        return
    if principal.role == "CUSTOMER" and principal.customer_id == customer_id:
        return
    if principal.role == "DRIVER" and principal.driver_id is not None:
        auth_dal = AuthDAL(db)
        if auth_dal.driver_has_confirmed_contract_with_customer(principal.driver_id, customer_id):
            return
        raise HTTPException(
            status_code=403,
            detail="Chủ xe chỉ được xem ảnh giấy tờ của khách thuê khi đơn đặt xe đã được xác nhận cọc.",
        )
    raise HTTPException(
        status_code=403,
        detail="Bạn không có quyền xem ảnh giấy tờ tùy thân của hồ sơ này.",
    )


def create_kyc_view_token(*, customer_id: int, side: str, ttl_seconds: int = 300) -> str:
    exp = int(time.time()) + max(30, int(ttl_seconds))
    payload = {
        "typ": "kyc_view",
        "cid": customer_id,
        "side": side,
        "exp": exp,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = _sign_bytes(payload_b64.encode("ascii"))
    return f"{payload_b64}.{signature}"


def decode_kyc_view_token(token: str) -> dict:
    try:
        payload_b64, signature = token.strip().split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="Đường dẫn xem giấy tờ không hợp lệ.") from exc

    expected_sig = _sign_bytes(payload_b64.encode("ascii"))
    if not hmac.compare_digest(signature, expected_sig):
        raise HTTPException(status_code=403, detail="Chữ ký bảo mật của đường dẫn không hợp lệ.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=403, detail="Đường dẫn xem giấy tờ không đúng định dạng.") from exc

    if payload.get("typ") != "kyc_view" or int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(
            status_code=403,
            detail="Đường dẫn xem ảnh giấy tờ đã hết thời hạn hiệu lực. Vui lòng bấm xem lại để tạo đường dẫn mới.",
        )
    return payload


def _extract_supabase_bucket_and_path(raw_url: str) -> Optional[tuple[str, str]]:
    cleaned = raw_url.strip()
    if cleaned.startswith("supabase://"):
        rest = cleaned[len("supabase://") :]
        if "/" in rest:
            bucket, obj_path = rest.split("/", 1)
            return bucket, obj_path
    for marker in ("/storage/v1/object/public/", "/storage/v1/object/authenticated/", "/storage/v1/object/"):
        if marker in cleaned:
            after = cleaned.split(marker, 1)[1].split("?", 1)[0]
            if "/" in after:
                bucket, obj_path = after.split("/", 1)
                if bucket not in {"sign"}:
                    return bucket, urllib.parse.unquote(obj_path)
    if not cleaned.startswith("http://") and not cleaned.startswith("https://") and not cleaned.startswith("data:"):
        return SUPABASE_KYC_BUCKET, cleaned.lstrip("/")
    return None


def try_create_supabase_signed_url(raw_url: str, ttl_seconds: int = 300) -> Optional[str]:
    """
    Gọi Supabase Storage API tạo Signed URL có hạn nếu hệ thống đã cấu hình SUPABASE_SERVICE_ROLE_KEY.
    """
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY or not raw_url:
        return None
    extracted = _extract_supabase_bucket_and_path(raw_url)
    if not extracted:
        return None
    bucket, obj_path = extracted
    encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in obj_path.split("/"))
    sign_endpoint = f"{SUPABASE_URL}/storage/v1/object/sign/{bucket}/{encoded_path}"
    body = json.dumps({"expiresIn": int(ttl_seconds)}).encode("utf-8")
    req = urllib.request.Request(
        sign_endpoint,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "apikey": SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            resp_json = json.loads(resp.read().decode("utf-8"))
            signed_rel = resp_json.get("signedURL") or resp_json.get("signedUrl")
            if signed_rel:
                if signed_rel.startswith("http"):
                    return signed_rel
                if not signed_rel.startswith("/storage/v1"):
                    signed_rel = f"/storage/v1{signed_rel}"
                return f"{SUPABASE_URL}{signed_rel}"
    except Exception:
        return None
    return None


def build_kyc_signed_url(
    raw_url: Optional[str],
    *,
    customer_id: int,
    side: str,
    ttl_seconds: int = 300,
    base_url: str = "",
) -> Optional[str]:
    if not raw_url:
        return None
    supabase_signed = try_create_supabase_signed_url(raw_url, ttl_seconds=ttl_seconds)
    if supabase_signed:
        return supabase_signed
    token = create_kyc_view_token(customer_id=customer_id, side=side, ttl_seconds=ttl_seconds)
    prefix = base_url.rstrip("/") if base_url else ""
    return f"{prefix}/api/auth/kyc-document-view?token={token}"
