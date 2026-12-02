import base64
import mimetypes
import os
from pathlib import Path
from typing import List, Optional
import urllib.parse
import urllib.request
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import (
    ADMIN_FULL_NAME,
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    PBKDF2_PREFIX,
    SUPABASE_KYC_BUCKET,
    SUPABASE_SERVICE_ROLE_KEY,
    SUPABASE_URL,
    hash_password,
    verify_password,
)
from app.core.database import get_db, transaction_scope
from app.core.security import (
    Principal,
    assert_can_view_customer_kyc,
    build_kyc_signed_url,
    create_access_token,
    decode_kyc_view_token,
    get_optional_principal,
    require_principal,
    require_roles,
    sanitize_customer_out,
)
from app.dal.auth_dal import AuthDAL
from app.dal.license_dal import LicenseRuleDAL
from app.dal.policy_dal import PolicyDAL
from app.models.entities import Customer, DriverProfile, UserAccount
from app.models.enums import LicenseVerificationStatus
from app.schemas.schemas import (
    AdminLicenseReviewRequest,
    AuthResponse,
    CustomerLicenseSubmitRequest,
    CustomerOut,
    CustomerRegisterRequest,
    DriverProfileOut,
    DriverRegisterRequest,
    KycSignedUrlsOut,
    LicenseClassRuleOut,
    LoginRequest,
    ProfileUpdateRequest,
)
from app.services.license_service import LicenseService

router = APIRouter(prefix="/api/auth", tags=["Authentication & Profiles"])

PRIVATE_KYC_DIR = Path("/tmp/kyc_private") if os.environ.get("VERCEL") else Path("kyc_private")
PRIVATE_KYC_DIR.mkdir(parents=True, exist_ok=True)


class KycDocumentUploadRequest(BaseModel):
    filename: str
    content_base64: str


class AvatarUpdateRequest(BaseModel):
    avatar_url: Optional[str] = None


def ensure_admin_account(db: Session) -> None:
    if not ADMIN_USERNAME or not ADMIN_PASSWORD:
        return

    dal = AuthDAL(db)
    existing = dal.get_by_username(ADMIN_USERNAME)
    if not existing:
        with transaction_scope(db):
            dal.create(
                UserAccount(
                    username=ADMIN_USERNAME,
                    password_hash=hash_password(ADMIN_PASSWORD),
                    role="ADMIN",
                    full_name=ADMIN_FULL_NAME,
                )
            )
    elif not os.environ.get("VERCEL") and not verify_password(ADMIN_PASSWORD, existing.password_hash):
        with transaction_scope(db):
            existing.password_hash = hash_password(ADMIN_PASSWORD)
            dal.update(existing)


def _build_auth_response(dal: AuthDAL, user: UserAccount) -> AuthResponse:
    customer = dal.get_customer_by_id(user.customer_id) if user.customer_id else None
    driver = dal.get_driver_by_id(user.driver_id) if user.driver_id else None
    cust_out = None
    if customer:
        c_dict = CustomerOut.model_validate(customer).model_dump()
        c_dict["user_id"] = user.id
        c_dict["username"] = user.username
        c_dict["avatar_url"] = customer.avatar_url or user.avatar_url
        cust_out = CustomerOut(**c_dict)
    drv_out = None
    if driver:
        d_dict = DriverProfileOut.model_validate(driver).model_dump()
        d_dict["user_id"] = user.id
        d_dict["username"] = user.username
        d_dict["avatar_url"] = driver.avatar_url or user.avatar_url
        drv_out = DriverProfileOut(**d_dict)
    eff_avatar = (
        user.avatar_url
        or (customer.avatar_url if customer else None)
        or (driver.avatar_url if driver else None)
    )
    token = create_access_token(
        user_id=user.id,
        username=user.username,
        role=user.role,
        customer_id=user.customer_id,
        driver_id=user.driver_id,
    )
    return AuthResponse(
        user_id=user.id,
        username=user.username,
        role=user.role,
        full_name=user.full_name,
        avatar_url=eff_avatar,
        access_token=token,
        customer=cust_out,
        driver=drv_out,
    )


@router.get("/license-rules", response_model=List[LicenseClassRuleOut])
def list_license_class_rules(db: Session = Depends(get_db)):
    dal = LicenseRuleDAL(db)
    with transaction_scope(db):
        dal.ensure_default_rules()
    return dal.list_all_ordered()


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    user = dal.get_by_username_and_role(payload.username, payload.role)

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập, mật khẩu hoặc vai trò bạn chọn chưa chính xác.",
        )

    if not user.password_hash.startswith(f"{PBKDF2_PREFIX}$"):
        with transaction_scope(db):
            user.password_hash = hash_password(payload.password)
            dal.update(user)

    return _build_auth_response(dal, user)


@router.post("/register/customer", response_model=AuthResponse, status_code=201)
def register_customer(payload: CustomerRegisterRequest, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    if dal.get_by_username(payload.username):
        raise HTTPException(status_code=409, detail="Tên đăng nhập này đã có người sử dụng. Vui lòng chọn tên khác.")

    existing_customer = dal.get_customer_by_phone(payload.phone)
    norm_cls = (
        LicenseService.normalize_license_class(payload.license_class)
        if payload.license_class
        else None
    )
    has_license_submission = bool(
        payload.driver_license and norm_cls and payload.license_front_url
    )

    with transaction_scope(db):
        if existing_customer:
            customer = existing_customer
            customer.full_name = payload.full_name
            customer.date_of_birth = payload.date_of_birth
            customer.email = payload.email
            customer.id_card = payload.id_card
            customer.driver_license = payload.driver_license
            if norm_cls:
                customer.license_class = norm_cls
            if payload.license_front_url:
                customer.license_front_url = payload.license_front_url
            if payload.license_back_url:
                customer.license_back_url = payload.license_back_url
            if has_license_submission and customer.license_status != LicenseVerificationStatus.VERIFIED:
                customer.license_status = LicenseVerificationStatus.PENDING
            customer.address = payload.address
            customer.emergency_contact = payload.emergency_contact
            if payload.avatar_url:
                customer.avatar_url = payload.avatar_url
            dal.update_customer(customer)
        else:
            customer = dal.create_customer(
                Customer(
                    full_name=payload.full_name,
                    avatar_url=payload.avatar_url,
                    date_of_birth=payload.date_of_birth,
                    phone=payload.phone.strip(),
                    email=payload.email,
                    id_card=payload.id_card,
                    driver_license=payload.driver_license,
                    license_class=norm_cls,
                    license_front_url=payload.license_front_url,
                    license_back_url=payload.license_back_url,
                    license_status=(
                        LicenseVerificationStatus.PENDING
                        if has_license_submission
                        else LicenseVerificationStatus.UNSUBMITTED
                    ),
                    address=payload.address,
                    emergency_contact=payload.emergency_contact,
                )
            )

        user = dal.create(
            UserAccount(
                username=payload.username.strip(),
                password_hash=hash_password(payload.password),
                role="CUSTOMER",
                full_name=payload.full_name,
                avatar_url=payload.avatar_url,
                customer_id=customer.id,
            )
        )
    return _build_auth_response(dal, user)


@router.post("/register/driver", response_model=AuthResponse, status_code=201)
def register_driver(payload: DriverRegisterRequest, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    if dal.get_by_username(payload.username):
        raise HTTPException(status_code=409, detail="Tên đăng nhập này đã có người sử dụng. Vui lòng chọn tên khác.")

    if dal.get_driver_by_phone(payload.phone):
        raise HTTPException(status_code=409, detail="Số điện thoại này đã được đăng ký tài khoản đối tác/chủ xe.")

    norm_cls = LicenseService.normalize_license_class(payload.license_class or "B")

    with transaction_scope(db):
        driver = dal.create_driver(
            DriverProfile(
                full_name=payload.full_name,
                avatar_url=payload.avatar_url,
                date_of_birth=payload.date_of_birth,
                phone=payload.phone.strip(),
                email=payload.email,
                id_card=payload.id_card,
                address=payload.address,
                license_class=norm_cls,
                license_image_url=payload.license_image_url,
                bank_name=payload.bank_name,
                bank_account_number=payload.bank_account_number,
                bank_account_name=payload.bank_account_name,
                payment_qr_url=payload.payment_qr_url,
            )
        )

        user = dal.create(
            UserAccount(
                username=payload.username.strip(),
                password_hash=hash_password(payload.password),
                role="DRIVER",
                full_name=payload.full_name,
                avatar_url=payload.avatar_url,
                driver_id=driver.id,
            )
        )
    return _build_auth_response(dal, user)


@router.get("/profile/{user_id}", response_model=AuthResponse)
def get_profile(
    user_id: int,
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    dal = AuthDAL(db)
    user = dal.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin tài khoản.")
    if principal is not None and principal.role != "ADMIN" and principal.user_id != user_id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem hồ sơ riêng của tài khoản khác.")
    return _build_auth_response(dal, user)


@router.put("/profile/{user_id}", response_model=AuthResponse)
def update_profile(
    user_id: int,
    payload: ProfileUpdateRequest,
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    if principal is not None and principal.role != "ADMIN" and principal.user_id != user_id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền chỉnh sửa hồ sơ của tài khoản khác.")

    dal = AuthDAL(db)
    user = dal.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin tài khoản.")

    with transaction_scope(db):
        user.full_name = payload.full_name
        if payload.avatar_url is not None:
            dal.sync_avatar_across_records(user, payload.avatar_url)
        dal.update(user)
        if user.role == "CUSTOMER" and user.customer_id:
            c: Optional[Customer] = dal.get_customer_by_id(user.customer_id)
            if c:
                c.full_name = payload.full_name
                c.date_of_birth = payload.date_of_birth
                c.phone = payload.phone
                c.email = payload.email
                c.id_card = payload.id_card
                c.driver_license = payload.driver_license
                if payload.license_class:
                    c.license_class = LicenseService.normalize_license_class(payload.license_class)
                if payload.license_front_url is not None:
                    c.license_front_url = payload.license_front_url or None
                if payload.license_back_url is not None:
                    c.license_back_url = payload.license_back_url or None
                if (
                    c.driver_license
                    and c.license_class
                    and c.license_front_url
                    and c.license_status in (
                        LicenseVerificationStatus.UNSUBMITTED,
                        LicenseVerificationStatus.REJECTED,
                    )
                ):
                    c.license_status = LicenseVerificationStatus.PENDING
                    c.license_reject_reason = None
                c.address = payload.address
                c.emergency_contact = payload.emergency_contact
                dal.update_customer(c)
        elif user.role == "DRIVER" and user.driver_id:
            d: Optional[DriverProfile] = dal.get_driver_by_id(user.driver_id)
            if d:
                d.full_name = payload.full_name
                d.date_of_birth = payload.date_of_birth
                d.phone = payload.phone
                d.email = payload.email
                d.id_card = payload.id_card
                d.address = payload.address
                if payload.license_class:
                    d.license_class = LicenseService.normalize_license_class(payload.license_class)
                if payload.license_image_url is not None:
                    d.license_image_url = payload.license_image_url
                if payload.bank_name is not None:
                    d.bank_name = payload.bank_name
                if payload.bank_account_number is not None:
                    d.bank_account_number = payload.bank_account_number
                if payload.bank_account_name is not None:
                    d.bank_account_name = payload.bank_account_name
                if payload.payment_qr_url is not None:
                    d.payment_qr_url = payload.payment_qr_url
                dal.update_driver(d)
    return _build_auth_response(dal, user)


@router.patch("/profile/{user_id}/avatar", response_model=AuthResponse)
def update_user_avatar(
    user_id: int,
    payload: AvatarUpdateRequest,
    principal: Optional[Principal] = Depends(get_optional_principal),
    db: Session = Depends(get_db),
):
    """Lưu ngay lập tức và đồng bộ ảnh đại diện trên toàn bộ bảng tài khoản, hồ sơ và nhận xét."""
    if principal is not None and principal.role != "ADMIN" and principal.user_id != user_id:
        raise HTTPException(status_code=403, detail="Bạn không có quyền đổi ảnh đại diện của tài khoản khác.")

    dal = AuthDAL(db)
    user = dal.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông tin tài khoản.")

    with transaction_scope(db):
        dal.sync_avatar_across_records(user, payload.avatar_url)
    return _build_auth_response(dal, user)


@router.post("/kyc-upload")
def upload_kyc_private_document(
    payload: KycDocumentUploadRequest,
    principal: Principal = Depends(require_principal),
):
    """
    Tải ảnh giấy tờ tùy thân (CCCD / Bằng lái) vào kho lưu trữ riêng tư (không public):
    - Ưu tiên đẩy lên bucket riêng tư `kyc-documents` của Supabase Storage nếu có SUPABASE_SERVICE_ROLE_KEY.
    - Ngược lại lưu vào thư mục riêng tư phía máy chủ (chỉ mở được qua Signed URL có thời hạn).
    """
    raw_b64 = payload.content_base64
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        binary = base64.b64decode(raw_b64)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Tệp ảnh giấy tờ tải lên không hợp lệ.") from exc

    ext = Path(payload.filename).suffix.lower() or ".jpg"
    if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ định dạng ảnh giấy tờ (JPG, PNG, WEBP).")

    obj_name = f"user-{principal.user_id}/{uuid.uuid4().hex}{ext}"
    mime_type = mimetypes.guess_type(f"file{ext}")[0] or "image/jpeg"

    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        encoded_obj = "/".join(urllib.parse.quote(p, safe="") for p in obj_name.split("/"))
        upload_url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_KYC_BUCKET}/{encoded_obj}"
        req = urllib.request.Request(
            upload_url,
            data=binary,
            method="POST",
            headers={
                "Content-Type": mime_type,
                "apikey": SUPABASE_SERVICE_ROLE_KEY,
                "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
                "x-upsert": "true",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10):
                return {"storage_ref": f"supabase://{SUPABASE_KYC_BUCKET}/{obj_name}"}
        except Exception:
            pass

    # Lưu trữ bền vững trực tiếp trong cột TEXT của CSDL (không dùng /tmp tạm thời trên Serverless)
    # Dữ liệu này bị ẩn khỏi mọi API danh sách và chỉ giải mã khi truy cập qua Signed URL có thời hạn.
    clean_b64 = base64.b64encode(binary).decode("ascii")
    return {"storage_ref": f"data:{mime_type};base64,{clean_b64}"}


@router.get("/customers/{customer_id}/kyc-signed-urls", response_model=KycSignedUrlsOut)
def get_customer_kyc_signed_urls(
    customer_id: int,
    request: Request,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    """
    Cấp đường dẫn tạm thời (Signed URL có hạn) để xem ảnh CCCD/GPLX:
    Chỉ cho phép: (1) Chủ hồ sơ, (2) Chủ xe có đơn liên quan đã xác nhận cọc trở đi, (3) Quản trị viên.
    """
    assert_can_view_customer_kyc(db, principal, customer_id)
    customer = AuthDAL(db).get_customer_by_id(customer_id)
    if not customer:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ khách hàng.")

    ttl = int(PolicyDAL(db).get_float("kyc_signed_url_ttl_seconds") or 300)
    base_url = str(request.base_url).rstrip("/")
    return KycSignedUrlsOut(
        customer_id=customer.id,
        expires_in_seconds=ttl,
        license_front_url=build_kyc_signed_url(
            customer.license_front_url,
            customer_id=customer.id,
            side="front",
            ttl_seconds=ttl,
            base_url=base_url,
        ),
        license_back_url=build_kyc_signed_url(
            customer.license_back_url,
            customer_id=customer.id,
            side="back",
            ttl_seconds=ttl,
            base_url=base_url,
        ),
    )


@router.get("/kyc-document-view")
def view_kyc_document_by_signed_token(
    token: str = Query(...),
    db: Session = Depends(get_db),
):
    payload = decode_kyc_view_token(token)
    customer = AuthDAL(db).get_customer_by_id(int(payload["cid"]))
    if not customer:
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ giấy tờ.")

    raw_url = (
        customer.license_front_url
        if payload.get("side") == "front"
        else customer.license_back_url
    )
    if not raw_url:
        raise HTTPException(status_code=404, detail="Hồ sơ này chưa tải lên mặt ảnh giấy tờ tương ứng.")

    if raw_url.startswith("supabase://") and SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        without_scheme = raw_url.replace("supabase://", "", 1)
        bucket, _, obj_path = without_scheme.partition("/")
        encoded_obj = "/".join(urllib.parse.quote(p, safe="") for p in obj_path.split("/"))
        download_url = f"{SUPABASE_URL}/storage/v1/object/{bucket}/{encoded_obj}"
        req = urllib.request.Request(
            download_url,
            method="GET",
            headers={
                "apikey": SUPABASE_SERVICE_ROLE_KEY,
                "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                mime = resp.headers.get("Content-Type") or "image/jpeg"
                return Response(content=resp.read(), media_type=mime)
        except Exception as exc:
            raise HTTPException(status_code=404, detail="Không thể tải tệp ảnh giấy tờ từ kho bảo mật.") from exc

    if raw_url.startswith("data:image/"):
        header, b64_part = raw_url.split(",", 1)
        mime = header.split(";")[0].replace("data:", "") or "image/jpeg"
        return Response(content=base64.b64decode(b64_part), media_type=mime)

    if raw_url.startswith("http://") or raw_url.startswith("https://"):
        return RedirectResponse(url=raw_url, status_code=302)

    if raw_url.startswith("kyc-local://"):
        fname = Path(raw_url.replace("kyc-local://", "", 1)).name
        fpath = PRIVATE_KYC_DIR / fname
        if not fpath.exists():
            raise HTTPException(
                status_code=404,
                detail="Ảnh bằng lái này được tải lên từ phiên tạm trước đó. Vui lòng chọn tải lại ảnh bằng lái 1 lần để lưu vĩnh viễn.",
            )
        mime = mimetypes.guess_type(fname)[0] or "image/jpeg"
        return Response(content=fpath.read_bytes(), media_type=mime)

    raise HTTPException(status_code=404, detail="Không thể mở tệp ảnh giấy tờ này.")


@router.post("/customers/{customer_id}/submit-license", response_model=CustomerOut)
def submit_customer_license(
    customer_id: int,
    payload: CustomerLicenseSubmitRequest,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    if principal.role != "ADMIN" and not (
        principal.role == "CUSTOMER" and principal.customer_id == customer_id
    ):
        raise HTTPException(
            status_code=403,
            detail="Bạn chỉ có thể gửi hồ sơ bằng lái cho chính tài khoản cá nhân của mình.",
        )
    customer = LicenseService(db).submit_license_for_verification(
        customer_id=customer_id,
        driver_license_number=payload.driver_license,
        license_class=payload.license_class,
        license_front_url=payload.license_front_url,
        license_back_url=payload.license_back_url,
    )
    return sanitize_customer_out(customer, principal)


@router.post("/customers/{customer_id}/review-license", response_model=CustomerOut)
def review_customer_license(
    customer_id: int,
    payload: AdminLicenseReviewRequest,
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    customer = LicenseService(db).review_customer_license(
        customer_id=customer_id,
        approve=payload.approve,
        license_class=payload.license_class,
        reject_reason=payload.reject_reason,
    )
    return sanitize_customer_out(customer, principal)


@router.get("/customers", response_model=List[CustomerOut])
def list_customers(
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    rows = AuthDAL(db).list_customers_with_accounts()
    result = []
    for c, uid, uname, acc_avatar in rows:
        sanitized = sanitize_customer_out(c, principal)
        data = sanitized.model_dump()
        data["user_id"] = uid
        data["username"] = uname
        data["avatar_url"] = c.avatar_url or acc_avatar
        result.append(CustomerOut(**data))
    return result


@router.get("/drivers", response_model=List[DriverProfileOut])
def list_drivers(
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    rows = AuthDAL(db).list_drivers_with_accounts()
    result = []
    for d, uid, uname, acc_avatar in rows:
        data = DriverProfileOut.model_validate(d).model_dump()
        data["user_id"] = uid
        data["username"] = uname
        data["avatar_url"] = d.avatar_url or acc_avatar
        result.append(DriverProfileOut(**data))
    return result
