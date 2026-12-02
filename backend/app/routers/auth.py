from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import (
    ADMIN_FULL_NAME,
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    PBKDF2_PREFIX,
    hash_password,
    verify_password,
)
from app.core.database import get_db, transaction_scope
from app.dal.auth_dal import AuthDAL
from app.models.entities import Customer, DriverProfile, UserAccount
from app.schemas.schemas import (
    AuthResponse,
    CustomerOut,
    CustomerRegisterRequest,
    DriverProfileOut,
    DriverRegisterRequest,
    LoginRequest,
    ProfileUpdateRequest,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & Profiles"])


def ensure_admin_account(db: Session) -> None:
    """
    Khởi tạo tài khoản Admin từ biến môi trường `.env` (`ADMIN_USERNAME`, `ADMIN_PASSWORD`).
    Không hardcode mật khẩu trong mã nguồn; mật khẩu luôn được băm PBKDF2-HMAC-SHA256 kèm salt.
    """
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
    elif not verify_password(ADMIN_PASSWORD, existing.password_hash):
        with transaction_scope(db):
            existing.password_hash = hash_password(ADMIN_PASSWORD)
            dal.update(existing)


def _build_auth_response(dal: AuthDAL, user: UserAccount) -> AuthResponse:
    customer = dal.get_customer_by_id(user.customer_id) if user.customer_id else None
    driver = dal.get_driver_by_id(user.driver_id) if user.driver_id else None
    return AuthResponse(
        user_id=user.id,
        username=user.username,
        role=user.role,
        full_name=user.full_name,
        customer=customer,
        driver=driver,
    )


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    user = dal.get_by_username_and_role(payload.username, payload.role)

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sai tên đăng nhập, mật khẩu hoặc vai trò không khớp.",
        )

    # Tự động nâng cấp hash cũ (SHA-256) lên PBKDF2-HMAC-SHA256 khi đăng nhập thành công
    if not user.password_hash.startswith(f"{PBKDF2_PREFIX}$"):
        with transaction_scope(db):
            user.password_hash = hash_password(payload.password)
            dal.update(user)

    return _build_auth_response(dal, user)


@router.post("/register/customer", response_model=AuthResponse, status_code=201)
def register_customer(payload: CustomerRegisterRequest, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    if dal.get_by_username(payload.username):
        raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại.")

    existing_customer = dal.get_customer_by_phone(payload.phone)

    with transaction_scope(db):
        if existing_customer:
            customer = existing_customer
            customer.full_name = payload.full_name
            customer.date_of_birth = payload.date_of_birth
            customer.email = payload.email
            customer.id_card = payload.id_card
            customer.driver_license = payload.driver_license
            customer.address = payload.address
            customer.emergency_contact = payload.emergency_contact
            dal.update_customer(customer)
        else:
            customer = dal.create_customer(
                Customer(
                    full_name=payload.full_name,
                    date_of_birth=payload.date_of_birth,
                    phone=payload.phone.strip(),
                    email=payload.email,
                    id_card=payload.id_card,
                    driver_license=payload.driver_license,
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
                customer_id=customer.id,
            )
        )
    return _build_auth_response(dal, user)


@router.post("/register/driver", response_model=AuthResponse, status_code=201)
def register_driver(payload: DriverRegisterRequest, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    if dal.get_by_username(payload.username):
        raise HTTPException(status_code=409, detail="Tên đăng nhập đã tồn tại.")

    if dal.get_driver_by_phone(payload.phone):
        raise HTTPException(status_code=409, detail="Số điện thoại tài xế đã được đăng ký.")

    with transaction_scope(db):
        driver = dal.create_driver(
            DriverProfile(
                full_name=payload.full_name,
                date_of_birth=payload.date_of_birth,
                phone=payload.phone.strip(),
                email=payload.email,
                id_card=payload.id_card,
                address=payload.address,
                license_class=payload.license_class,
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
                driver_id=driver.id,
            )
        )
    return _build_auth_response(dal, user)


@router.get("/profile/{user_id}", response_model=AuthResponse)
def get_profile(user_id: int, db: Session = Depends(get_db)):
    dal = AuthDAL(db)
    user = dal.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    return _build_auth_response(dal, user)


@router.put("/profile/{user_id}", response_model=AuthResponse)
def update_profile(
    user_id: int,
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
):
    dal = AuthDAL(db)
    user = dal.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")

    with transaction_scope(db):
        user.full_name = payload.full_name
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
                    d.license_class = payload.license_class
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


@router.get("/customers", response_model=List[CustomerOut])
def list_customers(db: Session = Depends(get_db)):
    return AuthDAL(db).list_customers_desc()


@router.get("/drivers", response_model=List[DriverProfileOut])
def list_drivers(db: Session = Depends(get_db)):
    return AuthDAL(db).list_drivers_desc()
