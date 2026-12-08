import asyncio
from datetime import date, datetime
import json

from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, transaction_scope
from app.core.security import (
    Principal,
    assert_can_view_customer_kyc,
    create_access_token,
    create_kyc_view_token,
    decode_access_token,
    decode_kyc_view_token,
    sanitize_contract_out,
    sanitize_vehicle_out,
)
from app.dal.auth_dal import AuthDAL
from app.dal.license_dal import LicenseRuleDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.report_dal import ReportDAL
from app.main import (
    format_validation_errors_vi,
    handle_db_integrity_error,
    handle_sqlalchemy_error,
)
from app.models.entities import DriverProfile
from app.models.enums import (
    ChauffeurPackage,
    ContractStatus,
    IncidentStatus,
    IncidentType,
    ListingStatus,
    PricingMode,
    RentalType,
)
from app.routers.contracts import confirm_deposit
from app.routers.reports import get_owner_revenue_report
from app.routers.vehicles import update_vehicle_listing_settings
from app.schemas.schemas import (
    BookingApprovalRequest,
    ContractCreateRequest,
    CustomerRegisterRequest,
    DepositConfirmRequest,
    DepositSubmitRequest,
    HandoverConfirmRequest,
    IncidentCreateRequest,
    IncidentResolveRequest,
    QuoteRequest,
    ReturnVehicleRequest,
    VehicleCreate,
    VehicleListingReviewRequest,
    VehicleListingSettingsUpdate,
)
from app.services.incident_service import IncidentService
from app.services.license_service import LicenseService
from app.services.pricing import QuoteOptions, compute_quote
from app.services.rental_service import RentalService
from app.services.vehicle_service import VehicleService


@pytest.fixture()
def phase3_db(tmp_path):
    db_file = tmp_path / "phase3_test.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, expire_on_commit=False
    )
    with SessionFactory() as db:
        with transaction_scope(db):
            PolicyDAL(db).ensure_default_policies()
            PromoDAL(db).ensure_sample_promos()
            LicenseRuleDAL(db).ensure_default_rules()
    yield SessionFactory
    engine.dispose()


def _seed_driver(db, name: str, phone: str) -> DriverProfile:
    with transaction_scope(db):
        return AuthDAL(db).create_driver(
            DriverProfile(
                full_name=name,
                phone=phone,
                id_card=f"079{phone[-9:]}",
                license_class="D2",
            )
        )


# =========================================================================================
# 3.1 THUÊ CÓ TÀI XẾ: GÓI NỘI THÀNH (GIỜ/NGÀY), LIÊN TỈNH (KM/CHUYẾN), QUA ĐÊM, MIỄN THẾ CHẤP
# =========================================================================================
def test_chauffeur_packages_overnight_and_zero_collateral(phase3_db):
    with phase3_db() as db:
        driver = _seed_driver(db, "Tài Xế Chuyên Nghiệp", "0908111222")
        v_svc = VehicleService(db)
        r_svc = RentalService(db)

        car = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51H-301.99",
                brand="Kia",
                model="Carnival Signature",
                year=2025,
                seats=7,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=driver.id,
                driver_name=driver.full_name,
                driver_phone=driver.phone,
                vehicle_address="88 Nguyễn Văn Trỗi, Quận Phú Nhuận, TP.HCM",
                daily_rate=1_800_000,
                monthly_rate=38_000_000,
                driver_daily_fee=600_000,
                chauffeur_hourly_rate=180_000,
                chauffeur_intercity_per_km=14_000,
                driver_overnight_fee=400_000,
            )
        )
        v_svc.review_vehicle_listing(car.id, VehicleListingReviewRequest(approve=True))

        # 1. Gói Nội thành theo giờ (5 giờ: 08:00 -> 13:00 cùng ngày)
        q_hourly = r_svc.calculate_quote(
            QuoteRequest(
                vehicle_id=car.id,
                rental_type=RentalType.WITH_DRIVER,
                chauffeur_package=ChauffeurPackage.CITY_HOURLY,
                start_date=date(2026, 12, 18),
                expected_end_date=date(2026, 12, 18),
                start_time="08:00",
                end_time="13:00",
                include_insurance=False,
            )
        )
        # 5 giờ * (180k xe/giờ + 180k tài xế/giờ)
        assert q_hourly.base_rental_fee == 5 * 180_000
        assert q_hourly.driver_fee == 5 * 180_000
        assert q_hourly.collateral_required is False

        # 2. Gói Liên tỉnh theo km: thiếu km dự kiến -> báo lỗi tiếng Việt rõ ràng 400
        with pytest.raises(HTTPException) as exc_km:
            r_svc.calculate_quote(
                QuoteRequest(
                    vehicle_id=car.id,
                    rental_type=RentalType.WITH_DRIVER,
                    chauffeur_package=ChauffeurPackage.INTERCITY_KM,
                    estimated_trip_km=0,
                    start_date=date(2026, 12, 19),
                    expected_end_date=date(2026, 12, 20),
                )
            )
        assert exc_km.value.status_code == 400

        # 3. Đặt chuyến Liên tỉnh theo km (250km, 2 đêm lưu trú qua đêm) — khách KHÔNG cần GPLX, tự động miễn thế chấp
        contract = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Đi Đà Lạt",
                customer_phone="0912888999",
                customer_id_card="079095888999",
                rental_type=RentalType.WITH_DRIVER,
                chauffeur_package=ChauffeurPackage.INTERCITY_KM,
                pickup_location="Sân bay Tân Sơn Nhất, TP.HCM",
                dropoff_location="Quảng trường Lâm Viên, Đà Lạt",
                estimated_trip_km=250,
                overnight_nights=2,
                collateral_type="MONEY",  # Cố tình gửi MONEY -> Backend phải ép về NONE cho WITH_DRIVER
                start_date=date(2026, 12, 21),
                expected_end_date=date(2026, 12, 22),
                start_time="07:00",
                end_time="19:00",
            )
        )
        assert contract.collateral_type == "NONE"
        assert contract.chauffeur_package == ChauffeurPackage.INTERCITY_KM
        assert contract.pickup_location == "Sân bay Tân Sơn Nhất, TP.HCM"
        assert contract.dropoff_location == "Quảng trường Lâm Viên, Đà Lạt"
        assert contract.base_rental_fee == 250 * 14_000
        assert contract.overnight_nights == 2
        assert contract.overnight_fee == 2 * 400_000


# =========================================================================================
# 3.2 & 3.3 SỰ CỐ / TRANH CHẤP, PHÂN XỬ ADMIN, BÁO CÁO DOANH THU CHỦ XE & DASHBOARD ADMIN
# =========================================================================================
def test_incidents_adjudication_owner_revenue_and_admin_dashboard(phase3_db):
    with phase3_db() as db:
        owner_a = _seed_driver(db, "Chủ Xe A", "0901000111")
        owner_b = _seed_driver(db, "Chủ Xe B", "0901000222")
        v_svc = VehicleService(db)
        r_svc = RentalService(db)
        inc_svc = IncidentService(db)

        car_a = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-777.01",
                brand="Mazda",
                model="CX-5",
                year=2024,
                seats=5,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=owner_a.id,
                driver_name=owner_a.full_name,
                driver_phone=owner_a.phone,
                daily_rate=1_000_000,
                monthly_rate=22_000_000,
                driver_daily_fee=400_000,
            )
        )
        v_svc.review_vehicle_listing(car_a.id, VehicleListingReviewRequest(approve=True))

        # Tạo hợp đồng -> xác nhận cọc -> bàn giao -> hoàn tất trả xe
        c = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car_a.id,
                customer_name="Khách Doanh Thu",
                customer_phone="0905123456",
                customer_id_card="079095123456",
                rental_type=RentalType.WITH_DRIVER,
                chauffeur_package=ChauffeurPackage.CITY_DAILY,
                pickup_location="Quận 1, TP.HCM",
                dropoff_location="Quận 7, TP.HCM",
                start_date=date(2026, 12, 10),
                expected_end_date=date(2026, 12, 11),
                start_time="08:00",
                end_time="08:00",
            )
        )
        assert c.status == ContractStatus.REQUESTED
        c = r_svc.approve_booking_request(c.id, BookingApprovalRequest(actor_role="DRIVER"))
        assert c.status == ContractStatus.AWAITING_DEPOSIT
        c = r_svc.confirm_deposit(c.id, DepositConfirmRequest(actor_role="DRIVER"))
        r_svc.confirm_handover(c.id, HandoverConfirmRequest(actor_role="CUSTOMER"))
        c = r_svc.confirm_handover(c.id, HandoverConfirmRequest(actor_role="DRIVER"))
        assert c.status == ContractStatus.ACTIVE

        # 1. Khách gửi báo cáo sự cố/khiếu nại khi chuyến đang chạy
        cust_principal = Principal(
            user_id=101,
            username="khach_dt",
            role="CUSTOMER",
            customer_id=c.customer_id,
        )
        owner_a_principal = Principal(
            user_id=201,
            username="chuxe_a",
            role="DRIVER",
            driver_id=owner_a.id,
        )
        owner_b_principal = Principal(
            user_id=202,
            username="chuxe_b",
            role="DRIVER",
            driver_id=owner_b.id,
        )
        admin_principal = Principal(
            user_id=1,
            username="admin_root",
            role="ADMIN",
        )

        inc = inc_svc.create_incident(
            IncidentCreateRequest(
                contract_id=c.id,
                incident_type=IncidentType.ACCIDENT,
                severity="MEDIUM",
                description="Xe bị quẹt nhẹ cản sau khi đỗ tại trung tâm thương mại.",
                evidence_urls=["https://example.com/scratch1.jpg"],
                claimed_amount=500_000,
            ),
            principal=cust_principal,
        )
        assert inc.status == IncidentStatus.OPEN

        # Dashboard ghi nhận ngay 1 sự cố đang mở
        dash_before = ReportDAL(db).get_admin_dashboard_summary()
        assert dash_before["open_incidents_count"] == 1
        assert dash_before["contract_status_counts"]["ACTIVE"] == 1

        # Chủ xe cố tình tự phân xử sự cố -> bị chặn 403
        with pytest.raises(HTTPException) as exc_forbid:
            inc_svc.resolve_incident(
                inc.id,
                IncidentResolveRequest(
                    status=IncidentStatus.RESOLVED,
                    admin_resolution_note="Tự xử",
                    resolved_compensation_amount=500_000,
                ),
                principal=owner_a_principal,
            )
        assert exc_forbid.value.status_code == 403

        # Admin phân xử chính thức -> RESOLVED & đóng cảnh báo sự cố mở
        resolved_inc = inc_svc.resolve_incident(
            inc.id,
            IncidentResolveRequest(
                status=IncidentStatus.RESOLVED,
                admin_resolution_note="Bảo hiểm chi trả 70%, khách hỗ trợ 300.000đ khấu trừ cọc.",
                resolved_compensation_amount=300_000,
            ),
            principal=admin_principal,
        )
        assert resolved_inc.status == IncidentStatus.RESOLVED
        assert resolved_inc.resolved_compensation_amount == 300_000
        assert resolved_inc.resolved_at is not None

        # 2. Nghiệm thu hoàn tất chuyến xe -> kiểm tra Báo cáo doanh thu chủ xe
        completed = r_svc.return_vehicle_and_checkout(
            c.id,
            ReturnVehicleRequest(
                actual_return_date=date(2026, 12, 11),
                return_odometer=c.handover_odometer + 120,
                cleaning_fee=100_000,
            ),
        )
        assert completed.status == ContractStatus.COMPLETED

        # Chủ xe B không được xem báo cáo doanh thu của Chủ xe A (403)
        with pytest.raises(HTTPException) as exc_rev_403:
            get_owner_revenue_report(
                driver_id=owner_a.id,
                start_date=None,
                end_date=None,
                principal=owner_b_principal,
                db=db,
            )
        assert exc_rev_403.value.status_code == 403

        # Chủ xe A xem báo cáo doanh thu chính xác: Thực nhận = Tổng thu - Phí sàn
        rev_report = get_owner_revenue_report(
            driver_id=owner_a.id,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 31),
            principal=owner_a_principal,
            db=db,
        )
        assert rev_report["completed_trips"] == 1
        assert rev_report["gross_revenue"] == round(completed.total_amount)
        assert rev_report["platform_service_fees"] == round(completed.platform_service_fee)
        assert rev_report["extra_fees_collected"] == 100_000
        assert rev_report["net_earnings"] == round(
            completed.total_amount - completed.platform_service_fee
        )

        dash_after = ReportDAL(db).get_admin_dashboard_summary()
        assert dash_after["open_incidents_count"] == 0
        assert dash_after["completed_contracts"] == 1
        assert dash_after["total_platform_fees"] == completed.platform_service_fee


# =========================================================================================
# 3.4 BẢO MẬT: RBAC + QUYỀN SỞ HỮU, CHE SĐT/ĐỊA CHỈ TRƯỚC CONFIRMED & SIGNED URL CCCD/GPLX
# =========================================================================================
def test_rbac_ownership_sensitive_masking_and_kyc_signed_urls(phase3_db):
    with phase3_db() as db:
        owner_a = _seed_driver(db, "Chủ Xe Chính Chủ", "0909111222")
        owner_b = _seed_driver(db, "Chủ Xe Khác", "0909333444")
        v_svc = VehicleService(db)
        r_svc = RentalService(db)
        lic_svc = LicenseService(db)

        car_a = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51L-888.68",
                brand="Hyundai",
                model="SantaFe",
                year=2025,
                seats=7,
                rental_type=RentalType.SELF_DRIVE,
                driver_id=owner_a.id,
                driver_name=owner_a.full_name,
                driver_phone=owner_a.phone,
                vehicle_address="Số 15 Lê Lợi, Phường Bến Nghé, Quận 1, TP.HCM",
                daily_rate=1_500_000,
                monthly_rate=32_000_000,
            )
        )
        v_svc.review_vehicle_listing(car_a.id, VehicleListingReviewRequest(approve=True))

        # Tạo khách hàng, nộp ảnh GPLX và được Admin duyệt hợp lệ
        from app.models.entities import Customer

        with transaction_scope(db):
            cust = AuthDAL(db).create_customer(
                Customer(
                    full_name="Nguyễn Văn Bảo Mật",
                    phone="0988777666",
                    id_card="079205112233",
                )
            )
        lic_svc.submit_license_for_verification(
            customer_id=cust.id,
            driver_license_number="790123456789",
            license_class="B",
            license_front_url="kyc-local://sample_front.jpg",
            license_back_url="kyc-local://sample_back.jpg",
        )
        lic_svc.review_customer_license(cust.id, approve=True, license_class="B")

        # Kiểm tra Access Token ký HMAC hoạt động chính xác
        token_a = create_access_token(
            user_id=10, username="owner_a", role="DRIVER", driver_id=owner_a.id
        )
        p_owner_a = decode_access_token(token_a)
        p_owner_b = Principal(user_id=11, username="owner_b", role="DRIVER", driver_id=owner_b.id)
        p_cust = Principal(user_id=20, username="cust_bm", role="CUSTOMER", customer_id=cust.id)
        p_other_cust = Principal(user_id=21, username="cust_stranger", role="CUSTOMER", customer_id=9999)
        p_admin = Principal(user_id=1, username="admin", role="ADMIN")

        # 1. Trên trang công khai, khách hàng xem xe: địa chỉ bãi xe chính xác & SĐT chủ xe phải bị che!
        pub_vehicle = sanitize_vehicle_out(car_a, p_cust)
        assert "Số 15 Lê Lợi" not in (pub_vehicle.vehicle_address or "")
        assert "****" in (pub_vehicle.driver_phone or "")

        # Chủ xe A xem xe của chính mình -> thấy đầy đủ địa chỉ gốc
        own_vehicle = sanitize_vehicle_out(car_a, p_owner_a)
        assert own_vehicle.vehicle_address == "Số 15 Lê Lợi, Phường Bến Nghé, Quận 1, TP.HCM"

        # 2. Chủ xe B cố tình sửa cài đặt xe của Chủ xe A -> chặn 403!
        with pytest.raises(HTTPException) as exc_veh_403:
            update_vehicle_listing_settings(
                vehicle_id=car_a.id,
                payload=VehicleListingSettingsUpdate(action="PAUSE"),
                principal=p_owner_b,
                db=db,
            )
        assert exc_veh_403.value.status_code == 403

        # 3. Khách tạo đơn đặt xe trực tuyến -> luôn vào REQUESTED trước -> Chủ xe duyệt chốt lịch -> AWAITING_DEPOSIT
        contract = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car_a.id,
                customer_name=cust.full_name,
                customer_phone=cust.phone,
                customer_id_card=cust.id_card,
                customer_driver_license="790123456789",
                rental_type=RentalType.SELF_DRIVE,
                require_owner_approval_first=True,
                start_date=date(2026, 12, 25),
                expected_end_date=date(2026, 12, 27),
            )
        )
        assert contract.status == ContractStatus.REQUESTED
        contract = r_svc.approve_booking_request(
            contract.id,
            BookingApprovalRequest(actor_role="DRIVER", note="Ok chốt lịch giao xe 08:00"),
        )
        assert contract.status == ContractStatus.AWAITING_DEPOSIT
        contract = r_svc.submit_deposit_proof(
            contract.id,
            DepositSubmitRequest(deposit_proof_image_url="https://example.com/receipt.jpg"),
        )
        assert contract.status == ContractStatus.DEPOSIT_SUBMITTED

        # Trước khi CONFIRMED:
        # - Khách xem đơn: địa chỉ bãi xe và SĐT chủ xe bị che, contact_unlocked = False
        masked_for_cust = sanitize_contract_out(contract, p_cust)
        assert masked_for_cust.contact_unlocked is False
        assert "Số 15 Lê Lợi" not in (masked_for_cust.vehicle.vehicle_address or "")
        assert "****" in (masked_for_cust.vehicle.driver_phone or "")

        # - Chủ xe A xem đơn: SĐT khách bị che, chưa được xem ảnh GPLX của khách (403)!
        masked_for_owner = sanitize_contract_out(contract, p_owner_a)
        assert masked_for_owner.contact_unlocked is False
        assert "****" in masked_for_owner.customer.phone
        assert masked_for_owner.customer.license_front_url is None

        with pytest.raises(HTTPException) as exc_kyc_early:
            assert_can_view_customer_kyc(db, p_owner_a, cust.id)
        assert exc_kyc_early.value.status_code == 403

        # - Chủ xe B cố tình xác nhận cọc đơn của Chủ xe A -> chặn 403!
        with pytest.raises(HTTPException) as exc_contract_403:
            confirm_deposit(
                contract_id=contract.id,
                payload=DepositConfirmRequest(actor_role="DRIVER"),
                principal=p_owner_b,
                db=db,
            )
        assert exc_contract_403.value.status_code == 403

        # 4. Chủ xe A xác nhận tiền cọc -> đơn chuyển sang CONFIRMED!
        confirmed_out = confirm_deposit(
            contract_id=contract.id,
            payload=DepositConfirmRequest(actor_role="DRIVER"),
            principal=p_owner_a,
            db=db,
        )
        assert confirmed_out.status == ContractStatus.CONFIRMED
        assert confirmed_out.contact_unlocked is True
        assert confirmed_out.customer.phone == "0988777666"

        # Khách xem lại đơn đã CONFIRMED -> thấy đầy đủ SĐT chủ xe & địa chỉ bãi xe chính xác!
        fresh_contract = RentalService(db).contract_dal.get_detailed(contract.id)
        unlocked_for_cust = sanitize_contract_out(fresh_contract, p_cust)
        assert unlocked_for_cust.contact_unlocked is True
        assert unlocked_for_cust.vehicle.vehicle_address == "Số 15 Lê Lợi, Phường Bến Nghé, Quận 1, TP.HCM"
        assert unlocked_for_cust.vehicle.driver_phone == "0909111222"
        # Đường dẫn ảnh GPLX gốc vẫn không lộ trực tiếp trong ContractOut
        assert unlocked_for_cust.customer.license_front_url is None

        # 5. Quyền xem ảnh GPLX qua Signed URL sau khi CONFIRMED:
        # - Chủ hồ sơ (p_cust), Chủ xe A của đơn CONFIRMED (p_owner_a), và Admin (p_admin) đều hợp lệ
        assert_can_view_customer_kyc(db, p_cust, cust.id)
        assert_can_view_customer_kyc(db, p_owner_a, cust.id)
        assert_can_view_customer_kyc(db, p_admin, cust.id)

        # - Chủ xe B và Khách lạ vẫn bị chặn tuyệt đối (403)
        with pytest.raises(HTTPException) as exc_kyc_b:
            assert_can_view_customer_kyc(db, p_owner_b, cust.id)
        assert exc_kyc_b.value.status_code == 403

        with pytest.raises(HTTPException) as exc_kyc_stranger:
            assert_can_view_customer_kyc(db, p_other_cust, cust.id)
        assert exc_kyc_stranger.value.status_code == 403

        # - Kiểm tra Signed Token còn hạn hợp lệ vs hết hạn bị từ chối 403
        valid_kyc_tok = create_kyc_view_token(customer_id=cust.id, side="front", ttl_seconds=300)
        decoded = decode_kyc_view_token(valid_kyc_tok)
        assert decoded["cid"] == cust.id

        expired_tok = create_kyc_view_token(customer_id=cust.id, side="front", ttl_seconds=-10)
        # create_kyc_view_token có min 30s bảo vệ; giả lập token đã quá hạn
        import base64, hashlib, hmac
        from app.core.config import APP_SECRET_KEY

        exp_payload = base64.urlsafe_b64encode(
            json.dumps({"typ": "kyc_view", "cid": cust.id, "side": "front", "exp": 1000}).encode()
        ).rstrip(b"=").decode()
        exp_sig = (
            base64.urlsafe_b64encode(
                hmac.new(APP_SECRET_KEY.encode(), exp_payload.encode(), hashlib.sha256).digest()
            )
            .rstrip(b"=")
            .decode()
        )
        with pytest.raises(HTTPException) as exc_expired:
            decode_kyc_view_token(f"{exp_payload}.{exp_sig}")
        assert exc_expired.value.status_code == 403


# =========================================================================================
# 3.5 CHỐNG LỘ MÃ LỖI KỸ THUẬT / CÂU LỆNH SQL RA GIAO DIỆN NGƯỜI DÙNG
# =========================================================================================
def test_friendly_vietnamese_errors_never_leak_sql_or_raw_objects():
    # 1. Lỗi nhập thiếu / quá ngắn (tương tự trường hợp nhập CCCD = "0" trên ảnh chụp của user)
    with pytest.raises(ValidationError) as val_exc:
        CustomerRegisterRequest(
            username="ab",
            password="12",
            full_name="A",
            phone="090",
            id_card="0",
        )
    req_exc = RequestValidationError(val_exc.value.errors())
    friendly_text = format_validation_errors_vi(req_exc)
    assert "Số CCCD / Căn cước quá ngắn" in friendly_text
    assert "Số điện thoại quá ngắn" in friendly_text
    assert "[object Object]" not in friendly_text
    assert "string_too_short" not in friendly_text

    # 2. Giả lập lỗi ràng buộc DB có chứa câu lệnh SQL thô -> Handler chỉ trả câu tiếng Việt sạch
    fake_sql_exc = IntegrityError(
        statement="INSERT INTO customers (phone, id_card) VALUES ('0901234567', '079...')",
        params={"phone": "0901234567"},
        orig=Exception("UNIQUE constraint failed: customers.phone"),
    )
    resp_409 = handle_db_integrity_error(None, fake_sql_exc)
    body_409 = json.loads(resp_409.body.decode("utf-8"))
    assert resp_409.status_code == 409
    assert "INSERT INTO" not in body_409["detail"]
    assert "UNIQUE constraint" not in body_409["detail"]
    assert "trùng với dữ liệu đã có" in body_409["detail"]

    resp_500 = handle_sqlalchemy_error(None, fake_sql_exc)
    body_500 = json.loads(resp_500.body.decode("utf-8"))
    assert resp_500.status_code == 500
    assert "INSERT INTO" not in body_500["detail"]


# =========================================================================================
# 3.6 CHỐNG ĐẶT TRÙNG LỊCH 3 CHIỀU (XE / KHÁCH THUÊ / TÀI XẾ LÁI) & KHỬ TRÙNG TÊN HÃNG XE
# =========================================================================================
def test_prevent_same_customer_or_same_driver_running_two_cars_simultaneously(phase3_db):
    with phase3_db() as db:
        driver_same = _seed_driver(db, "Tài Xế Chí Tường", "0903111999")
        driver_other = _seed_driver(db, "Tài Xế Phụ", "0903222888")
        v_svc = VehicleService(db)
        r_svc = RentalService(db)

        # Khử trùng lặp tên hãng khi tạo xe (VD: brand="Mazda", model="mazda 3" -> model="3")
        car_1 = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="48A-9999",
                brand="Mazda",
                model="mazda 3",
                year=2024,
                seats=5,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=driver_same.id,
                driver_name=driver_same.full_name,
                driver_phone=driver_same.phone,
                daily_rate=1_000_000,
                monthly_rate=22_000_000,
            )
        )
        assert car_1.model == "3"
        v_svc.review_vehicle_listing(car_1.id, VehicleListingReviewRequest(approve=True))

        # Xe thứ 2 cùng 1 tài xế đứng lái
        car_2_same_driver = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="48A-7777",
                brand="Toyota",
                model="Toyota Vios",
                year=2024,
                seats=5,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=driver_same.id,
                driver_name=driver_same.full_name,
                driver_phone=driver_same.phone,
                daily_rate=900_000,
                monthly_rate=20_000_000,
            )
        )
        assert car_2_same_driver.model == "Vios"
        v_svc.review_vehicle_listing(car_2_same_driver.id, VehicleListingReviewRequest(approve=True))

        # Xe thứ 3 của tài xế khác
        car_3_other_driver = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51H-666.88",
                brand="Kia",
                model="Carnival",
                year=2024,
                seats=7,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=driver_other.id,
                driver_name=driver_other.full_name,
                driver_phone=driver_other.phone,
                daily_rate=1_500_000,
                monthly_rate=30_000_000,
            )
        )
        v_svc.review_vehicle_listing(car_3_other_driver.id, VehicleListingReviewRequest(approve=True))

        # Khách A đặt xe 1 ngày 15/12 -> 16/12 thành công
        first_booking = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car_1.id,
                customer_name="Khách Hàng A",
                customer_phone="0348616240",
                customer_id_card="079205001122",
                rental_type=RentalType.WITH_DRIVER,
                start_date=date(2026, 12, 15),
                expected_end_date=date(2026, 12, 16),
                start_time="08:00",
                end_time="18:00",
            )
        )
        assert first_booking.id is not None
        assert first_booking.status == ContractStatus.REQUESTED
        # Chủ xe chốt lịch cho Khách A -> đơn sang AWAITING_DEPOSIT (khóa lịch tài xế driver_same)
        first_booking = r_svc.approve_booking_request(
            first_booking.id, BookingApprovalRequest(actor_role="DRIVER")
        )
        assert first_booking.status == ContractStatus.AWAITING_DEPOSIT

        # 1) Cùng Khách A đang có đơn Có tài xế chưa xong -> ĐẶT THÊM ĐƯỢC xe Có tài xế khác (khác xe, khác tài xế)!
        second_chauffeur = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car_3_other_driver.id,
                customer_name="Khách Hàng A",
                customer_phone="0348616240",
                customer_id_card="079205001122",
                rental_type=RentalType.WITH_DRIVER,
                start_date=date(2026, 12, 20),
                expected_end_date=date(2026, 12, 21),
                start_time="10:00",
                end_time="17:00",
            )
        )
        assert second_chauffeur.id is not None
        assert second_chauffeur.status == ContractStatus.REQUESTED

        # Nhưng cố đặt TRÙNG CÙNG 1 XE đã giữ lịch (car_1 ngày 15/12 -> 16/12) -> vẫn bị chặn 409!
        with pytest.raises(HTTPException) as exc_same_car:
            r_svc.create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=car_1.id,
                    customer_name="Khách Hàng A",
                    customer_phone="0348616240",
                    customer_id_card="079205001122",
                    rental_type=RentalType.WITH_DRIVER,
                    start_date=date(2026, 12, 15),
                    expected_end_date=date(2026, 12, 16),
                    start_time="08:00",
                    end_time="18:00",
                )
            )
        assert exc_same_car.value.status_code == 409

        # Kiểm tra báo giá dài hạn 1 năm (365 ngày) hoạt động chính xác & có chiết khấu dài hạn 15%
        year_quote = compute_quote(
            car_3_other_driver,
            datetime(2026, 1, 1, 8, 0),
            datetime(2027, 1, 1, 8, 0),
            options=QuoteOptions(
                rental_type=RentalType.WITH_DRIVER,
                pricing_mode=PricingMode.DAILY,
                chauffeur_package=ChauffeurPackage.CITY_DAILY,
            ),
        )
        assert year_quote.billable_days == 365
        assert len(year_quote.daily_items) == 365
        assert year_quote.duration_discount > 0

        # 2) Riêng xe Tự lái (SELF_DRIVE): cùng 1 khách hàng đã xác thực GPLX đặt bao nhiêu xe khác nhau cũng được!
        lic_svc = LicenseService(db)
        lic_svc.submit_license_for_verification(
            customer_id=first_booking.customer_id,
            driver_license_number="790888999111",
            license_class="B",
            license_front_url="kyc-local://front_a.jpg",
        )
        lic_svc.review_customer_license(first_booking.customer_id, approve=True, license_class="B")

        self_car_1 = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-111.22",
                brand="Honda",
                model="Civic",
                year=2025,
                seats=5,
                rental_type=RentalType.SELF_DRIVE,
                driver_id=driver_other.id,
                daily_rate=1_100_000,
                monthly_rate=24_000_000,
            )
        )
        self_car_2 = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-333.44",
                brand="Hyundai",
                model="Accent",
                year=2025,
                seats=5,
                rental_type=RentalType.SELF_DRIVE,
                driver_id=driver_other.id,
                daily_rate=850_000,
                monthly_rate=18_000_000,
            )
        )
        v_svc.review_vehicle_listing(self_car_1.id, VehicleListingReviewRequest(approve=True))
        v_svc.review_vehicle_listing(self_car_2.id, VehicleListingReviewRequest(approve=True))

        sd_1 = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=self_car_1.id,
                customer_name="Khách Hàng A",
                customer_phone="0348616240",
                customer_id_card="079205001122",
                customer_driver_license="790888999111",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 15),
                expected_end_date=date(2026, 12, 16),
            )
        )
        sd_2 = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=self_car_2.id,
                customer_name="Khách Hàng A",
                customer_phone="0348616240",
                customer_id_card="079205001122",
                customer_driver_license="790888999111",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 15),
                expected_end_date=date(2026, 12, 16),
            )
        )
        assert sd_1.id is not None and sd_2.id is not None

        # 3) Khách B khác hoàn toàn, nhưng cố đặt xe 2 do CÙNG tài xế driver_same lái trùng giờ -> chặn 409!
        with pytest.raises(HTTPException) as exc_same_driver:
            r_svc.create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=car_2_same_driver.id,
                    customer_name="Khách Hàng B",
                    customer_phone="0919777888",
                    customer_id_card="079205998877",
                    rental_type=RentalType.WITH_DRIVER,
                    start_date=date(2026, 12, 15),
                    expected_end_date=date(2026, 12, 16),
                    start_time="09:00",
                    end_time="15:00",
                )
            )
        assert exc_same_driver.value.status_code == 409
        assert "Tài xế phụ trách xe này đang có lịch lái chuyến" in exc_same_driver.value.detail


# =========================================================================================
# 3.7 LƯU VĨNH VIỄN ẢNH BẰNG LÁI (KHÔNG DÙNG /TMP) & ĐỒNG BỘ AVATAR XUYÊN SUỐT KHI F5
# =========================================================================================
def test_durable_kyc_upload_and_cross_table_avatar_sync(phase3_db):
    import base64
    from app.routers.auth import (
        AvatarUpdateRequest,
        KycDocumentUploadRequest,
        get_profile,
        register_customer,
        register_driver,
        update_user_avatar,
        upload_kyc_private_document,
        view_kyc_document_by_signed_token,
    )
    from app.schemas.schemas import DriverRegisterRequest, ReviewCreate

    with phase3_db() as db:
        # 1. Đăng ký khách hàng & tải ảnh bằng lái -> lưu dạng bền vững, xem qua Signed Token trả đúng byte ảnh
        cust_auth = register_customer(
            CustomerRegisterRequest(
                username="khach_avt",
                password="password123",
                full_name="Khách Kiểm Tra Avatar",
                phone="0977123456",
                id_card="079205123789",
            ),
            db=db,
        )
        p_cust = Principal(
            user_id=cust_auth.user_id,
            username=cust_auth.username,
            role="CUSTOMER",
            customer_id=cust_auth.customer.id,
        )

        sample_jpeg_bytes = b"\xff\xd8\xff\xe0JFIF_TEST_LICENSE_IMAGE"
        sample_b64 = "data:image/jpeg;base64," + base64.b64encode(sample_jpeg_bytes).decode("ascii")

        uploaded_kyc = upload_kyc_private_document(
            KycDocumentUploadRequest(filename="gplx_front.jpg", content_base64=sample_b64),
            principal=p_cust,
        )
        assert uploaded_kyc["storage_ref"].startswith("data:image/jpeg;base64,")

        LicenseService(db).submit_license_for_verification(
            customer_id=cust_auth.customer.id,
            driver_license_number="790123987654",
            license_class="B",
            license_front_url=uploaded_kyc["storage_ref"],
        )

        signed_tok = create_kyc_view_token(customer_id=cust_auth.customer.id, side="front", ttl_seconds=300)
        img_resp = view_kyc_document_by_signed_token(token=signed_tok, db=db)
        assert img_resp.status_code == 200
        assert img_resp.media_type == "image/jpeg"
        assert img_resp.body == sample_jpeg_bytes

        # 2. Đăng ký tài xế, tạo xe & khách để lại nhận xét -> Đổi Avatar đồng bộ mọi nơi & giữ nguyên sau khi F5 (get_profile)
        drv_auth = register_driver(
            DriverRegisterRequest(
                username="taixe_avt",
                password="password123",
                full_name="Tài Xế Avatar",
                phone="0977654321",
                id_card="079205987123",
                license_class="B",
            ),
            db=db,
        )
        car = VehicleService(db).create_vehicle(
            VehicleCreate(
                license_plate="51H-555.66",
                brand="Toyota",
                model="Camry",
                year=2025,
                seats=5,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=drv_auth.driver.id,
                daily_rate=1_400_000,
                monthly_rate=28_000_000,
            )
        )
        VehicleService(db).add_review(
            car.id,
            ReviewCreate(
                author_name=cust_auth.full_name,
                author_username=cust_auth.username,
                rating=5,
                comment="Xe rất sạch và êm!",
            ),
        )

        # Khách đổi avatar -> lưu ngay vào user_accounts, customers VÀ cập nhật cả nhận xét cũ!
        new_cust_avt = "https://example.com/avatars/khach_new.jpg"
        updated_cust = update_user_avatar(
            user_id=cust_auth.user_id,
            payload=AvatarUpdateRequest(avatar_url=new_cust_avt),
            principal=p_cust,
            db=db,
        )
        assert updated_cust.avatar_url == new_cust_avt
        assert updated_cust.customer.avatar_url == new_cust_avt

        # Mô phỏng F5 (gọi lại get_profile) -> Avatar vẫn giữ nguyên 100%
        refreshed_cust = get_profile(user_id=cust_auth.user_id, principal=p_cust, db=db)
        assert refreshed_cust.avatar_url == new_cust_avt
        assert refreshed_cust.customer.avatar_url == new_cust_avt

        # Tài xế đổi avatar -> xe của tài xế cũng tự động có driver_avatar_url mới
        p_drv = Principal(
            user_id=drv_auth.user_id,
            username=drv_auth.username,
            role="DRIVER",
            driver_id=drv_auth.driver.id,
        )
        new_drv_avt = "https://example.com/avatars/taixe_new.jpg"
        update_user_avatar(
            user_id=drv_auth.user_id,
            payload=AvatarUpdateRequest(avatar_url=new_drv_avt),
            principal=p_drv,
            db=db,
        )
        detail = VehicleService(db).get_vehicle_detail(car.id)
        sanitized_detail = sanitize_vehicle_out(detail, p_cust, is_detail=True)
        assert sanitized_detail.driver_avatar_url == new_drv_avt
        assert sanitized_detail.reviews[0].author_avatar_url == new_cust_avt

        # 3. Kiểm tra kênh Tin nhắn riêng 1-1 giữa Admin và Khách hàng / Chủ xe
        from app.routers.direct_messages import (
            get_direct_unread_count,
            get_my_direct_thread_with_admin,
            get_user_thread_for_admin,
            list_admin_direct_threads,
            send_direct_message,
        )
        from app.schemas.schemas import DirectMessageSendRequest

        p_admin = Principal(user_id=999, username="admin", role="ADMIN")
        threads = list_admin_direct_threads(principal=p_admin, db=db)
        assert len(threads) >= 2

        # Admin gửi tin nhắn riêng cho Khách hàng -> Khách có 1 tin chưa đọc
        send_direct_message(
            payload=DirectMessageSendRequest(
                target_user_id=cust_auth.user_id,
                message="Chào bạn, Admin đã duyệt hồ sơ của bạn nhé!",
            ),
            principal=p_admin,
            db=db,
        )
        assert get_direct_unread_count(principal=p_cust, db=db)["unread_count"] == 1

        # Khách mở hộp thư Admin -> đọc được tin và số chưa đọc về 0
        cust_msgs = get_my_direct_thread_with_admin(principal=p_cust, db=db)
        assert len(cust_msgs) == 1
        assert "Admin đã duyệt hồ sơ" in cust_msgs[0].message
        assert get_direct_unread_count(principal=p_cust, db=db)["unread_count"] == 0

        # Chủ xe nhắn lại cho Admin -> Admin thấy ngay 1 tin chưa đọc
        send_direct_message(
            payload=DirectMessageSendRequest(message="Nhờ Admin kiểm tra xe Camry mới đăng giúp mình!"),
            principal=p_drv,
            db=db,
        )
        assert get_direct_unread_count(principal=p_admin, db=db)["unread_count"] == 1
        drv_msgs = get_user_thread_for_admin(target_user_id=drv_auth.user_id, principal=p_admin, db=db)
        assert len(drv_msgs) == 1
        assert get_direct_unread_count(principal=p_admin, db=db)["unread_count"] == 0

        # 4. Kiểm tra câu lệnh khóa dòng SELECT ... FOR UPDATE trên PostgreSQL không bao giờ sinh LEFT OUTER JOIN
        # (Chống triệt để lỗi psycopg2 FeatureNotSupported khi xác nhận bàn giao xe 2 bên trên Supabase)
        from sqlalchemy import select
        from sqlalchemy.dialects import postgresql
        from sqlalchemy.orm import lazyload
        from app.models.entities import Vehicle

        pg_lock_stmt = (
            select(Vehicle)
            .options(lazyload(Vehicle.driver))
            .where(Vehicle.id == car.id)
            .with_for_update(of=Vehicle)
        )
        compiled_pg_sql = str(pg_lock_stmt.compile(dialect=postgresql.dialect()))
        assert "FOR UPDATE OF vehicles" in compiled_pg_sql
        assert "LEFT OUTER JOIN" not in compiled_pg_sql
        assert "JOIN" not in compiled_pg_sql

        # 5. Kiểm tra API hợp nhất /api/contracts/workspace-sync:
        #    - Trả đầy đủ đơn đặt xe của Tài xế/Chủ xe trong 1 lần gọi duy nhất (không bao giờ mất đơn)
        #    - Lược bỏ ảnh bộ sưu tập nặng ở danh sách chung để tăng tốc, nhưng xem chi tiết xe vẫn đủ 100% ảnh
        from app.routers.contracts import workspace_sync
        from app.routers.vehicles import get_vehicle_detail

        car_with_gallery = VehicleService(db).create_vehicle(
            VehicleCreate(
                license_plate="51H-999.01",
                brand="Mazda",
                model="CX-5",
                year=2025,
                seats=5,
                rental_type=RentalType.WITH_DRIVER,
                driver_id=None,  # Mô phỏng xe cũ chỉ có driver_phone chưa gắn driver_id
                driver_phone=drv_auth.driver.phone,
                driver_name=drv_auth.full_name,
                daily_rate=1_200_000,
                monthly_rate=24_000_000,
                image_url="https://example.com/cx5-main.jpg",
                gallery_images=["https://example.com/cx5-1.jpg", "https://example.com/cx5-2.jpg"],
            )
        )
        VehicleService(db).review_vehicle_listing(
            car_with_gallery.id, VehicleListingReviewRequest(approve=True)
        )
        RentalService(db).create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car_with_gallery.id,
                customer_name=cust_auth.full_name,
                customer_phone=cust_auth.customer.phone,
                customer_id_card=cust_auth.customer.id_card,
                rental_type=RentalType.WITH_DRIVER,
                start_date=date(2026, 12, 24),
                expected_end_date=date(2026, 12, 25),
                require_owner_approval_first=True,
            )
        )

        sync_drv = workspace_sync(principal=p_drv, db=db)
        assert len(sync_drv["contracts"]) == 1  # Tự động gắn lại driver_id cho xe cũ và trả đủ đơn!
        cx5_in_list = next(v for v in sync_drv["vehicles"] if v["id"] == car_with_gallery.id)
        assert cx5_in_list["driver_id"] == drv_auth.driver.id
        assert cx5_in_list["gallery_images"] == []  # Đã lược bỏ khỏi danh sách chung cho siêu nhẹ

        sync_cust = workspace_sync(principal=p_cust, db=db)
        assert len(sync_cust["contracts"]) == 1

        sync_adm = workspace_sync(principal=p_admin, db=db)
        assert sync_adm["dashboard"] is not None
        assert sync_adm["dashboard"]["total_vehicles"] >= 2
        assert len(sync_adm["vehicles"]) >= 2
        assert len(sync_adm["contracts"]) >= 1

        db.expunge_all()  # Mô phỏng phiên HTTP mới khi người dùng bấm xem chi tiết xe
        full_cx5 = get_vehicle_detail(vehicle_id=car_with_gallery.id, principal=p_cust, db=db)
        assert len(full_cx5.gallery_images) == 2  # Vào chi tiết xe vẫn tải đủ 100% bộ ảnh!
