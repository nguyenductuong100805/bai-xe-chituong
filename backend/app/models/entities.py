from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ContractStatus, PricingMode, RentalType, VehicleStatus


class PolicyConfig(Base):
    """Bảng cấu hình tham số chính sách động (tỷ lệ cọc, mốc hủy, phí dịch vụ, hạn giờ...)."""

    __tablename__ = "policy_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    value_float: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.now, onupdate=datetime.now, nullable=False
    )


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    license_plate: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    brand: Mapped[str] = mapped_column(String(60), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    seats: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    color: Mapped[str] = mapped_column(String(30), default="Trắng", nullable=False)

    # Thuộc tính chuẩn Mioto (Khu vực, Truyền động, Nhiên liệu, Tiện ích, Bảo hiểm, Giao xe)
    location_city: Mapped[str] = mapped_column(String(60), default="TP.HCM", nullable=False, index=True)
    location_district: Mapped[str] = mapped_column(String(60), default="Quận 1", nullable=False)
    transmission: Mapped[str] = mapped_column(String(30), default="Số tự động", nullable=False)
    fuel_type: Mapped[str] = mapped_column(String(30), default="Xăng", nullable=False)
    fuel_consumption: Mapped[str] = mapped_column(String(40), default="7.5L/100km", nullable=False)
    features: Mapped[str] = mapped_column(
        Text, default="Bluetooth,Camera lùi,Cảm biến va chạm,Bản đồ,Thu phí không dừng ETC", nullable=False
    )
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    gallery_images: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array of image URLs
    walkaround_video_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    instant_book: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    no_collateral: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    delivery_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    delivery_free_km: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    delivery_fee_per_km: Mapped[float] = mapped_column(Float, default=15000.0, nullable=False)
    insurance_daily_fee: Mapped[float] = mapped_column(Float, default=95000.0, nullable=False)

    rating: Mapped[float] = mapped_column(Float, default=4.9, nullable=False)
    trips_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    rental_type: Mapped[RentalType] = mapped_column(
        SAEnum(RentalType), default=RentalType.SELF_DRIVE, nullable=False
    )
    driver_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    driver_phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    driver_id: Mapped[Optional[int]] = mapped_column(ForeignKey("driver_profiles.id"), nullable=True, index=True)
    owner_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    vehicle_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    daily_rate: Mapped[float] = mapped_column(Float, nullable=False)
    weekend_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    holiday_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    monthly_rate: Mapped[float] = mapped_column(Float, nullable=False)
    driver_daily_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    daily_km_limit: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    extra_km_fee: Mapped[float] = mapped_column(Float, default=5000.0, nullable=False)
    late_hour_fee: Mapped[float] = mapped_column(Float, default=100000.0, nullable=False)

    current_odometer: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[VehicleStatus] = mapped_column(
        SAEnum(VehicleStatus), default=VehicleStatus.AVAILABLE, nullable=False, index=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    contracts: Mapped[List["RentalContract"]] = relationship(back_populates="vehicle")
    state_logs: Mapped[List["VehicleStateLog"]] = relationship(
        back_populates="vehicle", order_by="desc(VehicleStateLog.created_at)"
    )
    maintenance_records: Mapped[List["MaintenanceRecord"]] = relationship(back_populates="vehicle")
    reviews: Mapped[List["Review"]] = relationship(
        back_populates="vehicle", order_by="desc(Review.created_at)"
    )
    calendar_entries: Mapped[List["CarCalendar"]] = relationship(
        back_populates="vehicle", order_by="asc(CarCalendar.calendar_date)"
    )


class CarCalendar(Base):
    """Lịch riêng của từng xe: chủ xe chặn ngày bận hoặc đặt giá riêng theo ngày."""

    __tablename__ = "car_calendar"
    __table_args__ = (
        UniqueConstraint("vehicle_id", "calendar_date", name="uq_car_calendar_vehicle_date"),
        Index("ix_car_calendar_vehicle_date", "vehicle_id", "calendar_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    calendar_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    custom_daily_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    vehicle: Mapped["Vehicle"] = relationship(back_populates="calendar_entries")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    id_card: Mapped[str] = mapped_column(String(30), nullable=False)
    driver_license: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    emergency_contact: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    contracts: Mapped[List["RentalContract"]] = relationship(back_populates="customer")


class DriverProfile(Base):
    __tablename__ = "driver_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    id_card: Mapped[str] = mapped_column(String(30), nullable=False)
    address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    license_class: Mapped[str] = mapped_column(String(20), default="B2", nullable=False)
    license_image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    bank_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    bank_account_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    bank_account_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    payment_qr_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    penalty_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class UserAccount(Base):
    __tablename__ = "user_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(60), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # ADMIN | CUSTOMER | DRIVER
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    driver_id: Mapped[Optional[int]] = mapped_column(ForeignKey("driver_profiles.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class PromoCode(Base):
    """Bảng mã khuyến mãi (hỗ trợ giảm theo % hoặc số tiền cố định, đơn tối thiểu, hạn dùng, lượt dùng)."""

    __tablename__ = "promo_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(20), default="PERCENT", nullable=False)  # PERCENT | FIXED
    discount_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    discount_amount_fixed: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_discount_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    min_order_value: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    valid_from: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    usage_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RentalContract(Base):
    __tablename__ = "rental_contracts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contract_code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)

    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)

    rental_type: Mapped[RentalType] = mapped_column(SAEnum(RentalType), nullable=False)
    pricing_mode: Mapped[PricingMode] = mapped_column(SAEnum(PricingMode), default=PricingMode.DAILY, nullable=False)

    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    expected_end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_datetime: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    expected_end_datetime: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    actual_return_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    actual_handover_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    actual_return_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Mốc hạn tự động hết hạn cho REQUESTED và AWAITING_DEPOSIT
    approval_deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    deposit_deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    base_rental_fee: Mapped[float] = mapped_column(Float, nullable=False)
    duration_discount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    driver_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    insurance_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    platform_service_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    delivery_address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    delivery_distance_km: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    delivery_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    promo_code: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    discount_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    collateral_type: Mapped[str] = mapped_column(String(30), default="MONEY", nullable=False)
    deposit_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    remaining_amount_on_pickup: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    deposit_proof_image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deposit_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    pricing_breakdown_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    settlement_breakdown_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Handover (Giao xe & Xác nhận tại chỗ 2 bên)
    handover_odometer: Mapped[int] = mapped_column(Integer, nullable=False)
    handover_fuel_percent: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    handover_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handover_photos: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    customer_handover_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner_handover_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Return & Extra Fees (Nhận xe & Phí phát sinh)
    return_odometer: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    return_fuel_percent: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    return_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    return_photos: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    cancel_mode: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    cancelled_by: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # CUSTOMER | DRIVER | ADMIN | SYSTEM
    cancel_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    refund_amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    owner_penalty_points_applied: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    late_hours: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extra_km_charge: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    late_fee_charge: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fuel_fee_charge: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    damage_fee_charge: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    cleaning_fee_charge: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    total_extra_fee: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_amount: Mapped[float] = mapped_column(Float, nullable=False)
    amount_due_on_return: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    status: Mapped[ContractStatus] = mapped_column(
        SAEnum(ContractStatus), default=ContractStatus.AWAITING_DEPOSIT, nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    vehicle: Mapped["Vehicle"] = relationship(back_populates="contracts")
    customer: Mapped["Customer"] = relationship(back_populates="contracts")
    review: Mapped[Optional["Review"]] = relationship(back_populates="contract", uselist=False)
    messages: Mapped[List["ContractMessage"]] = relationship(
        back_populates="contract", order_by="asc(ContractMessage.created_at)"
    )
    state_logs: Mapped[List["ContractStateLog"]] = relationship(
        back_populates="contract", order_by="desc(ContractStateLog.created_at)"
    )


class ContractStateLog(Base):
    """Nhật ký chuyển đổi trạng thái đơn đặt xe (từ -> đến, ai thực hiện, lúc nào, lý do)."""

    __tablename__ = "contract_state_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("rental_contracts.id"), nullable=False, index=True)
    from_status: Mapped[Optional[ContractStatus]] = mapped_column(SAEnum(ContractStatus), nullable=True)
    to_status: Mapped[ContractStatus] = mapped_column(SAEnum(ContractStatus), nullable=False)
    trigger: Mapped[str] = mapped_column(String(60), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(30), default="SYSTEM", nullable=False)
    actor_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    contract: Mapped["RentalContract"] = relationship(back_populates="state_logs")


class ContractMessage(Base):
    __tablename__ = "contract_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contract_id: Mapped[int] = mapped_column(ForeignKey("rental_contracts.id"), nullable=False, index=True)
    sender_role: Mapped[str] = mapped_column(String(20), nullable=False)  # CUSTOMER | DRIVER | ADMIN
    sender_name: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_refund_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    contract: Mapped["RentalContract"] = relationship(back_populates="messages")


class VehicleWaitlist(Base):
    __tablename__ = "vehicle_waitlist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    customer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    desired_start_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    desired_end_datetime: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="WAITING", nullable=False)  # WAITING | NOTIFIED | CANCELLED
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    contract_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rental_contracts.id"), nullable=True, index=True)
    author_name: Mapped[str] = mapped_column(String(100), nullable=False)
    rating: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    vehicle: Mapped["Vehicle"] = relationship(back_populates="reviews")
    contract: Mapped[Optional["RentalContract"]] = relationship(back_populates="review")


class VehicleStateLog(Base):
    __tablename__ = "vehicle_state_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    from_status: Mapped[VehicleStatus] = mapped_column(SAEnum(VehicleStatus), nullable=False)
    to_status: Mapped[VehicleStatus] = mapped_column(SAEnum(VehicleStatus), nullable=False)
    trigger: Mapped[str] = mapped_column(String(50), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)

    vehicle: Mapped["Vehicle"] = relationship(back_populates="state_logs")


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, default=date.today, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_completed: Mapped[bool] = mapped_column(default=False, nullable=False)

    vehicle: Mapped["Vehicle"] = relationship(back_populates="maintenance_records")
