from datetime import date, datetime
import json
import re
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    ChauffeurPackage,
    ContractStatus,
    ExtensionStatus,
    IncidentStatus,
    IncidentType,
    LicenseVerificationStatus,
    ListingStatus,
    PricingMode,
    RentalType,
    VehicleStatus,
)

VN_PLATE_REGEX = re.compile(r"^[0-9]{2}[A-Z]{1,2}-[0-9]{3,5}(\.[0-9]{2})?$")


def validate_vn_license_plate(value: str) -> str:
    cleaned = value.strip().upper()
    if not VN_PLATE_REGEX.match(cleaned):
        raise ValueError(
            "Biển số xe không đúng định dạng Việt Nam (VD hợp lệ: 51H-886.99, 30A-12345, 51K-123.45)."
        )
    return cleaned


class PolicyConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    value_float: float
    description: str
    updated_at: datetime


class PolicyConfigUpdate(BaseModel):
    value_float: float = Field(..., ge=0)
    description: Optional[str] = None


class LicenseClassRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    min_seats: int
    max_seats: int
    min_license_class: str
    min_rank_order: int
    allow_auto_restricted_for_automatic_car: bool
    description: str


class CustomerLicenseSubmitRequest(BaseModel):
    driver_license: str = Field(..., min_length=5, max_length=30)
    license_class: str = Field(..., min_length=1, max_length=20)
    license_front_url: str = Field(..., min_length=4)
    license_back_url: Optional[str] = None


class AdminLicenseReviewRequest(BaseModel):
    approve: bool
    license_class: Optional[str] = None
    reject_reason: Optional[str] = None


class CarCalendarEntryUpsert(BaseModel):
    calendar_date: date
    is_blocked: bool = False
    custom_daily_rate: Optional[float] = Field(default=None, ge=0)
    note: Optional[str] = None


class CarCalendarBulkUpsert(BaseModel):
    start_date: date
    end_date: date
    is_blocked: bool = False
    custom_daily_rate: Optional[float] = Field(default=None, ge=0)
    note: Optional[str] = None


class CarCalendarEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: int
    calendar_date: date
    is_blocked: bool
    custom_daily_rate: Optional[float] = None
    note: Optional[str] = None


class VehicleCreate(BaseModel):
    license_plate: str = Field(..., min_length=4, max_length=20)
    brand: str = Field(..., min_length=1)
    model: str = Field(..., min_length=1)
    year: int = Field(..., ge=2000, le=2030)
    seats: int = Field(default=5, ge=2, le=45)
    color: str = "Trắng"
    location_city: str = "TP.HCM"
    location_district: str = "Quận 1"
    transmission: str = "Số tự động"
    fuel_type: str = "Xăng"
    fuel_consumption: str = "7.5L/100km"
    features: str = "Bluetooth,Camera lùi,Cảm biến va chạm,Bản đồ,Thu phí không dừng ETC"
    image_url: Optional[str] = None
    gallery_images: List[str] = Field(default_factory=list)
    walkaround_video_url: Optional[str] = None
    instant_book: bool = False
    no_collateral: bool = False
    delivery_available: bool = True
    delivery_free_km: int = Field(default=5, ge=0)
    delivery_fee_per_km: float = Field(default=15000.0, ge=0)
    insurance_daily_fee: float = Field(default=95000.0, ge=0)
    rental_type: RentalType = RentalType.SELF_DRIVE
    driver_name: Optional[str] = None
    driver_phone: Optional[str] = None
    driver_id: Optional[int] = None
    owner_name: Optional[str] = None
    vehicle_address: Optional[str] = None
    save_as_draft: bool = False
    created_by_role: Optional[str] = None  # ADMIN | DRIVER

    @field_validator("license_plate")
    @classmethod
    def check_plate(cls, v: str) -> str:
        return validate_vn_license_plate(v)

    daily_rate: float = Field(..., gt=0)
    weekend_rate: Optional[float] = Field(default=None, gt=0)
    holiday_rate: Optional[float] = Field(default=None, gt=0)
    monthly_rate: float = Field(..., gt=0)
    driver_daily_fee: float = Field(default=0.0, ge=0)
    chauffeur_hourly_rate: Optional[float] = Field(default=None, ge=0)
    chauffeur_intercity_per_km: Optional[float] = Field(default=None, ge=0)
    driver_overnight_fee: float = Field(default=350000.0, ge=0)
    daily_km_limit: int = Field(default=250, gt=0)
    extra_km_fee: float = Field(default=5000.0, ge=0)
    late_hour_fee: float = Field(default=100000.0, ge=0)
    current_odometer: int = Field(default=0, ge=0)
    notes: Optional[str] = None


class VehicleListingReviewRequest(BaseModel):
    approve: bool
    reject_reason: Optional[str] = None


class VehicleListingSettingsUpdate(BaseModel):
    instant_book: Optional[bool] = None
    action: Optional[str] = None  # PAUSE | RESUME | SUBMIT_REVIEW


class OwnerMetricsOut(BaseModel):
    driver_id: int
    avg_rating: float
    total_reviews: int
    completed_trips: int
    response_rate: float
    avg_response_minutes: float
    acceptance_rate: float
    cancellation_rate: float
    penalty_points: int = 0


class VehicleStateLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: VehicleStatus
    to_status: VehicleStatus
    trigger: str
    note: Optional[str]
    created_at: datetime


class ContractStateLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: Optional[ContractStatus] = None
    to_status: ContractStatus
    trigger: str
    actor_role: str
    actor_name: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contract_id: Optional[int] = None
    reviewer_role: str = "CUSTOMER"
    target_customer_id: Optional[int] = None
    author_name: str
    author_username: Optional[str] = None
    author_avatar_url: Optional[str] = None
    rating: int
    comment: str
    created_at: datetime


class ReviewCreate(BaseModel):
    author_name: Optional[str] = None
    author_username: Optional[str] = None
    author_avatar_url: Optional[str] = None
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=3)


class ContractReviewCreateRequest(BaseModel):
    reviewer_role: str = "CUSTOMER"  # CUSTOMER | OWNER
    author_name: str = Field(..., min_length=2)
    author_username: Optional[str] = None
    author_avatar_url: Optional[str] = None
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=3)


class VehicleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    license_plate: str
    brand: str
    model: str
    year: int
    seats: int
    color: str
    location_city: str
    location_district: str
    transmission: str
    fuel_type: str
    fuel_consumption: str
    features: str
    image_url: Optional[str]
    gallery_images: List[str] = Field(default_factory=list)
    walkaround_video_url: Optional[str] = None

    @field_validator("gallery_images", mode="before")
    @classmethod
    def parse_gallery(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        return v

    instant_book: bool = False
    no_collateral: bool
    delivery_available: bool
    delivery_free_km: int
    delivery_fee_per_km: float
    insurance_daily_fee: float
    rating: float
    trips_count: int
    rental_type: RentalType
    driver_name: Optional[str]
    driver_phone: Optional[str]
    driver_id: Optional[int] = None
    driver_avatar_url: Optional[str] = None
    owner_name: Optional[str] = None
    vehicle_address: Optional[str] = None
    daily_rate: float
    weekend_rate: Optional[float] = None
    holiday_rate: Optional[float] = None
    monthly_rate: float
    driver_daily_fee: float
    chauffeur_hourly_rate: Optional[float] = None
    chauffeur_intercity_per_km: Optional[float] = None
    driver_overnight_fee: float = 350000.0
    daily_km_limit: int
    extra_km_fee: float
    late_hour_fee: float
    current_odometer: int
    status: VehicleStatus
    listing_status: ListingStatus = ListingStatus.APPROVED
    listing_reject_reason: Optional[str] = None
    notes: Optional[str]
    created_at: datetime


class VehicleDetailOut(VehicleOut):
    state_logs: List[VehicleStateLogOut] = []
    reviews: List[ReviewOut] = []
    calendar_entries: List[CarCalendarEntryOut] = []
    owner_metrics: Optional[OwnerMetricsOut] = None


class MaintenanceRequest(BaseModel):
    description: str = Field(..., min_length=3)
    estimated_cost: float = Field(default=0.0, ge=0)


class FinishMaintenanceRequest(BaseModel):
    final_cost: Optional[float] = Field(default=None, ge=0)
    note: Optional[str] = None


class PromoCodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    description: str
    discount_type: str = "PERCENT"
    discount_percent: float
    discount_amount_fixed: float = 0.0
    max_discount_amount: float
    min_order_value: float = 0.0
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    usage_limit: Optional[int] = None
    used_count: int = 0


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: Optional[int] = None
    username: Optional[str] = None
    full_name: str
    avatar_url: Optional[str] = None
    date_of_birth: Optional[date] = None
    phone: str
    email: Optional[str] = None
    id_card: str
    driver_license: Optional[str]
    license_class: Optional[str] = None
    license_front_url: Optional[str] = None
    license_back_url: Optional[str] = None
    license_status: LicenseVerificationStatus = LicenseVerificationStatus.UNSUBMITTED
    license_reject_reason: Optional[str] = None
    license_verified_at: Optional[datetime] = None
    address: Optional[str]
    emergency_contact: Optional[str] = None
    rating_as_renter: float = 5.0


class DriverProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: Optional[int] = None
    username: Optional[str] = None
    full_name: str
    avatar_url: Optional[str] = None
    date_of_birth: Optional[date] = None
    phone: str
    email: Optional[str] = None
    id_card: str
    address: Optional[str] = None
    license_class: str
    license_image_url: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_account_name: Optional[str] = None
    payment_qr_url: Optional[str] = None
    penalty_points: int = 0


class LoginRequest(BaseModel):
    username: str
    password: str
    role: str  # ADMIN | CUSTOMER | DRIVER


class CustomerRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=4)
    full_name: str = Field(..., min_length=2)
    avatar_url: Optional[str] = None
    date_of_birth: Optional[date] = None
    phone: str = Field(..., min_length=8)
    email: Optional[str] = None
    id_card: str = Field(..., min_length=6)
    driver_license: Optional[str] = None
    license_class: Optional[str] = None
    license_front_url: Optional[str] = None
    license_back_url: Optional[str] = None
    address: Optional[str] = None
    emergency_contact: Optional[str] = None


class DriverRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=4)
    full_name: str = Field(..., min_length=2)
    avatar_url: Optional[str] = None
    date_of_birth: Optional[date] = None
    phone: str = Field(..., min_length=8)
    email: Optional[str] = None
    id_card: str = Field(..., min_length=6)
    address: Optional[str] = None
    license_class: str = "B"
    license_image_url: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_account_name: Optional[str] = None
    payment_qr_url: Optional[str] = None


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2)
    avatar_url: Optional[str] = None
    date_of_birth: Optional[date] = None
    phone: str = Field(..., min_length=8)
    email: Optional[str] = None
    id_card: str = Field(..., min_length=6)
    driver_license: Optional[str] = None
    license_class: Optional[str] = None
    license_front_url: Optional[str] = None
    license_back_url: Optional[str] = None
    license_image_url: Optional[str] = None
    address: Optional[str] = None
    emergency_contact: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_account_name: Optional[str] = None
    payment_qr_url: Optional[str] = None


class AuthResponse(BaseModel):
    user_id: int
    username: str
    role: str
    full_name: str
    avatar_url: Optional[str] = None
    access_token: Optional[str] = None
    customer: Optional[CustomerOut] = None
    driver: Optional[DriverProfileOut] = None


class KycSignedUrlsOut(BaseModel):
    customer_id: int
    expires_in_seconds: int
    license_front_url: Optional[str] = None
    license_back_url: Optional[str] = None


class BreakdownLineOut(BaseModel):
    code: str
    label: str
    amount: float
    kind: str = "CHARGE"


class DailyPriceItemOut(BaseModel):
    date: str
    day_type: str
    rate: float


class QuoteRequest(BaseModel):
    vehicle_id: int
    rental_type: Optional[RentalType] = None
    pricing_mode: PricingMode = PricingMode.DAILY
    chauffeur_package: ChauffeurPackage = ChauffeurPackage.NONE
    pickup_location: Optional[str] = None
    dropoff_location: Optional[str] = None
    estimated_trip_km: int = Field(default=0, ge=0)
    overnight_nights: int = Field(default=0, ge=0)
    start_date: date
    expected_end_date: date
    start_time: str = "08:00"
    end_time: str = "20:00"
    include_insurance: bool = True
    delivery_distance_km: int = Field(default=0, ge=0)
    promo_code: Optional[str] = None


class QuoteOut(BaseModel):
    total_hours: float
    billable_days: int
    odd_hours: float
    rounded_odd_hours_to_day: bool
    odd_hour_fee: float
    base_rental_fee: float
    duration_discount: float
    driver_fee: float
    overnight_fee: float = 0.0
    chauffeur_package: ChauffeurPackage = ChauffeurPackage.NONE
    collateral_required: bool = True
    insurance_fee: float
    delivery_fee: float
    platform_service_fee: float
    promo_code: Optional[str] = None
    promo_discount: float
    total_amount: float
    deposit_rate: float
    deposit_amount: float
    remaining_amount_on_pickup: float
    daily_items: List[DailyPriceItemOut] = []
    breakdown_lines: List[BreakdownLineOut] = []


class ContractCreateRequest(BaseModel):
    vehicle_id: int
    customer_name: str = Field(..., min_length=2)
    customer_phone: str = Field(..., min_length=8)
    customer_id_card: str = Field(..., min_length=6)
    customer_driver_license: Optional[str] = None

    rental_type: RentalType
    pricing_mode: PricingMode = PricingMode.DAILY
    chauffeur_package: ChauffeurPackage = ChauffeurPackage.NONE
    pickup_location: Optional[str] = None
    dropoff_location: Optional[str] = None
    estimated_trip_km: int = Field(default=0, ge=0)
    overnight_nights: int = Field(default=0, ge=0)
    start_date: date
    expected_end_date: date
    start_time: str = "08:00"
    end_time: str = "20:00"

    include_insurance: bool = True
    delivery_address: Optional[str] = None
    delivery_distance_km: int = Field(default=0, ge=0)
    promo_code: Optional[str] = None
    collateral_type: str = "MONEY"
    deposit_amount: float = Field(default=0.0, ge=0)
    deposit_proof_image_url: Optional[str] = None
    require_owner_approval_first: bool = False
    auto_handover: bool = False

    handover_odometer: Optional[int] = Field(default=None, ge=0)
    handover_fuel_percent: int = Field(default=100, ge=0, le=100)
    handover_notes: Optional[str] = None


class BookingApprovalRequest(BaseModel):
    actor_role: str = "DRIVER"
    actor_name: Optional[str] = None
    note: Optional[str] = None


class BookingRejectionRequest(BaseModel):
    actor_role: str = "DRIVER"
    actor_name: Optional[str] = None
    reason: str = Field(..., min_length=3)


class DepositSubmitRequest(BaseModel):
    deposit_proof_image_url: str = Field(..., min_length=4)
    actor_name: Optional[str] = None
    note: Optional[str] = None


class DepositConfirmRequest(BaseModel):
    actor_role: str = "DRIVER"
    actor_name: Optional[str] = None
    note: Optional[str] = None


class HandoverConfirmRequest(BaseModel):
    actor_role: str
    actor_name: Optional[str] = None
    handover_odometer: Optional[int] = Field(default=None, ge=0)
    handover_fuel_percent: int = Field(default=100, ge=0, le=100)
    handover_notes: Optional[str] = None
    handover_photos: List[str] = Field(default_factory=list)


class ExtensionPreviewRequest(BaseModel):
    requested_end_date: date
    requested_end_time: str = "20:00"


class ExtensionCreateRequest(BaseModel):
    requested_end_date: date
    requested_end_time: str = "20:00"
    note: Optional[str] = None


class ExtensionResolveRequest(BaseModel):
    approve: bool
    actor_name: Optional[str] = None
    note: Optional[str] = None


class TripExtensionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contract_id: int
    previous_end_date: date
    previous_end_datetime: datetime
    requested_end_date: date
    requested_end_datetime: datetime
    extra_days: int
    additional_amount: float
    customer_note: Optional[str] = None
    owner_note: Optional[str] = None
    status: ExtensionStatus
    created_at: datetime
    resolved_at: Optional[datetime] = None


class RefundPreviewOut(BaseModel):
    cancelled_by: str
    policy_tier: str
    paid_deposit: float
    refund_rate: float
    refund_amount: float
    retained_amount: float
    owner_penalty_points: int
    hours_since_booking: float
    hours_before_pickup: float
    explanation: str


class CancelContractRequest(BaseModel):
    mode: str  # IMMEDIATE | NEGOTIATE
    cancelled_by: str = "CUSTOMER"
    reason: str = Field(..., min_length=3)
    sender_name: Optional[str] = None
    proposed_refund_amount: Optional[float] = Field(default=None, ge=0)


class ResolveNegotiationRequest(BaseModel):
    accept: bool
    refund_amount: float = Field(default=0.0, ge=0)
    note: str = ""
    actor_name: Optional[str] = None


class ContractMessageCreate(BaseModel):
    sender_role: str
    sender_name: str
    message: str = Field(..., min_length=1)
    proposed_refund_amount: Optional[float] = Field(default=None, ge=0)


class ContractMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contract_id: int
    sender_role: str
    sender_name: str
    message: str
    proposed_refund_amount: Optional[float]
    created_at: datetime


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    recipient_role: str
    recipient_id: Optional[int] = None
    category: str
    title: str
    message: str
    contract_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    is_read: bool
    created_at: datetime


class NotificationInboxOut(BaseModel):
    unread_count: int
    items: List[NotificationOut]


class WaitlistCreate(BaseModel):
    customer_id: Optional[int] = None
    customer_name: str = Field(..., min_length=2)
    customer_phone: str = Field(..., min_length=8)
    desired_start_datetime: datetime
    desired_end_datetime: datetime
    note: Optional[str] = None


class WaitlistOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: int
    customer_id: Optional[int] = None
    customer_name: str
    customer_phone: str
    desired_start_datetime: datetime
    desired_end_datetime: datetime
    note: Optional[str]
    status: str
    created_at: datetime


class VehicleScheduleSlotOut(BaseModel):
    contract_id: int
    contract_code: str
    status: ContractStatus
    start_datetime: datetime
    expected_end_datetime: datetime
    actual_handover_at: Optional[datetime] = None


class ReturnVehicleRequest(BaseModel):
    actual_return_date: date
    return_odometer: int = Field(..., ge=0)
    return_fuel_percent: int = Field(default=100, ge=0, le=100)
    late_hours: int = Field(default=0, ge=0)
    damage_fee: float = Field(default=0.0, ge=0)
    cleaning_fee: float = Field(default=0.0, ge=0)
    need_maintenance: bool = False
    maintenance_description: Optional[str] = None
    return_notes: Optional[str] = None
    return_photos: List[str] = Field(default_factory=list)


class IncidentCreateRequest(BaseModel):
    contract_id: int
    incident_type: IncidentType = IncidentType.OTHER
    severity: str = "MEDIUM"  # LOW | MEDIUM | HIGH
    description: str = Field(..., min_length=5)
    evidence_urls: List[str] = Field(default_factory=list)
    claimed_amount: float = Field(default=0.0, ge=0)
    reporter_role: Optional[str] = None
    reporter_name: Optional[str] = None


class IncidentResolveRequest(BaseModel):
    status: IncidentStatus  # UNDER_REVIEW | RESOLVED | CLOSED
    admin_resolution_note: str = Field(..., min_length=3)
    resolved_compensation_amount: float = Field(default=0.0, ge=0)
    resolved_by: Optional[str] = None


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contract_id: int
    vehicle_id: int
    reporter_role: str
    reporter_name: str
    incident_type: IncidentType
    severity: str
    description: str
    evidence_urls: List[str] = Field(default_factory=list, validation_alias="evidence_urls_json")
    claimed_amount: float
    status: IncidentStatus
    admin_resolution_note: Optional[str] = None
    resolved_compensation_amount: float = 0.0
    resolved_by: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime] = None
    contract_code: Optional[str] = None
    vehicle_plate: Optional[str] = None
    vehicle_name: Optional[str] = None
    customer_name: Optional[str] = None

    @field_validator("evidence_urls", mode="before")
    @classmethod
    def parse_evidence(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        return v


class ContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    contract_code: str
    vehicle_id: int
    customer_id: int
    rental_type: RentalType
    pricing_mode: PricingMode
    chauffeur_package: ChauffeurPackage = ChauffeurPackage.NONE
    pickup_location: Optional[str] = None
    dropoff_location: Optional[str] = None
    estimated_trip_km: int = 0
    overnight_nights: int = 0
    overnight_fee: float = 0.0
    start_date: date
    expected_end_date: date
    start_datetime: Optional[datetime] = None
    expected_end_datetime: Optional[datetime] = None
    actual_return_date: Optional[date]
    actual_handover_at: Optional[datetime] = None
    actual_return_at: Optional[datetime] = None
    approval_deadline_at: Optional[datetime] = None
    deposit_deadline_at: Optional[datetime] = None
    base_rental_fee: float
    duration_discount: float = 0.0
    driver_fee: float
    insurance_fee: float
    platform_service_fee: float = 0.0
    delivery_address: Optional[str]
    delivery_distance_km: int
    delivery_fee: float
    promo_code: Optional[str]
    discount_amount: float
    collateral_type: str
    deposit_amount: float
    remaining_amount_on_pickup: float = 0.0
    deposit_proof_image_url: Optional[str] = None
    deposit_confirmed: bool = False
    pricing_breakdown: Optional[dict] = Field(default=None, validation_alias="pricing_breakdown_json")
    settlement_breakdown: Optional[dict] = Field(default=None, validation_alias="settlement_breakdown_json")

    @field_validator("pricing_breakdown", "settlement_breakdown", mode="before")
    @classmethod
    def parse_breakdown_json(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
        return v

    handover_odometer: int
    handover_fuel_percent: int
    handover_notes: Optional[str]
    handover_photos: List[str] = Field(default_factory=list)
    customer_handover_confirmed: bool = False
    owner_handover_confirmed: bool = False
    return_odometer: Optional[int]
    return_fuel_percent: Optional[int]
    return_notes: Optional[str]
    return_photos: List[str] = Field(default_factory=list)
    cancel_mode: Optional[str] = None
    cancelled_by: Optional[str] = None
    cancel_reason: Optional[str] = None
    refund_amount: float = 0.0
    owner_penalty_points_applied: int = 0
    cancelled_at: Optional[datetime] = None

    @field_validator("handover_photos", "return_photos", mode="before")
    @classmethod
    def parse_photo_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []
        return v

    late_hours: int
    extra_km_charge: float
    late_fee_charge: float
    fuel_fee_charge: float
    damage_fee_charge: float
    cleaning_fee_charge: float
    total_extra_fee: float
    total_amount: float
    amount_due_on_return: float
    status: ContractStatus
    created_at: datetime
    vehicle: Optional[VehicleOut] = None
    customer: Optional[CustomerOut] = None
    contact_unlocked: bool = False
    state_logs: List[ContractStateLogOut] = []
    extensions: List[TripExtensionOut] = []
    reviews: List[ReviewOut] = []
    incidents: List[IncidentOut] = []


class ExtraFeePreview(BaseModel):
    rental_days: int
    extra_days: int = 0
    extra_days_charge: float
    late_hours: int = 0
    overtime_rounded_to_day: bool = False
    overtime_hour_charge: float = 0.0
    driven_km: int
    allowed_km: int
    extra_km: int
    extra_km_charge: float
    late_fee_charge: float
    fuel_missing_percent: int = 0
    fuel_fee_charge: float
    damage_fee_charge: float
    cleaning_fee_charge: float
    early_return_unused_days: int = 0
    early_return_fee: float = 0.0
    total_extra_fee: float
    total_amount: float
    deposit_amount: float
    amount_due_on_return: float
    additional_payment_required: float = 0.0
    excess_deposit_refund: float = 0.0
    breakdown_lines: List[BreakdownLineOut] = []


class OwnerRevenueContractItemOut(BaseModel):
    contract_id: int
    contract_code: str
    vehicle_id: int
    vehicle_name: str
    license_plate: str
    customer_name: str
    completed_date: date
    gross_amount: float
    platform_service_fee: float
    extra_fees: float
    net_owner_earning: float


class OwnerRevenueReportOut(BaseModel):
    driver_id: int
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    completed_trips: int
    active_trips: int
    gross_revenue: float
    platform_service_fees: float
    extra_fees_collected: float
    net_earnings: float
    items: List[OwnerRevenueContractItemOut] = []


class DashboardSummary(BaseModel):
    vehicle_status_counts: Dict[str, int]
    contract_status_counts: Dict[str, int] = Field(default_factory=dict)
    total_vehicles: int
    active_contracts: int
    completed_contracts: int
    pending_license_count: int = 0
    pending_vehicle_count: int = 0
    open_incidents_count: int = 0
    total_platform_fees: float = 0.0
    total_revenue: float
    total_extra_fees: float


class DirectMessageSendRequest(BaseModel):
    target_user_id: Optional[int] = None
    message: str = Field(..., min_length=1, max_length=2000)
    image_url: Optional[str] = None


class DirectMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    sender_role: str
    sender_name: str
    message: str
    image_url: Optional[str] = None
    is_read: bool
    created_at: datetime


class DirectMessageThreadSummaryOut(BaseModel):
    user_id: int
    username: str
    role: str
    full_name: str
    avatar_url: Optional[str] = None
    phone: Optional[str] = None
    unread_count: int = 0
    last_message: Optional[str] = None
    last_sender_role: Optional[str] = None
    last_message_at: Optional[datetime] = None
