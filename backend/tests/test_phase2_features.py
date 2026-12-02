from datetime import date, datetime, timedelta

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, transaction_scope
from app.dal.contract_dal import ContractDAL
from app.dal.license_dal import LicenseRuleDAL
from app.dal.notification_dal import NotificationDAL
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.vehicle_dal import VehicleDAL
from app.models.entities import DriverProfile, VehicleWaitlist
from app.models.enums import (
    ContractStatus,
    ExtensionStatus,
    LicenseVerificationStatus,
    ListingStatus,
    RentalType,
)
from app.schemas.schemas import (
    BookingApprovalRequest,
    ContractCreateRequest,
    ContractMessageCreate,
    ContractReviewCreateRequest,
    DepositConfirmRequest,
    ExtensionCreateRequest,
    ExtensionResolveRequest,
    HandoverConfirmRequest,
    ReturnVehicleRequest,
    VehicleCreate,
    VehicleListingReviewRequest,
    VehicleListingSettingsUpdate,
)
from app.services.license_service import LicenseService
from app.services.rental_service import RentalService
from app.services.vehicle_service import VehicleService


@pytest.fixture()
def phase2_db(tmp_path):
    db_file = tmp_path / "phase2_test.db"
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


# =========================================================================================
# 2.1 & 2.2 XÁC THỰC GPLX & KIỂM TRA HẠNG GPLX THEO LUẬT TTATGTĐB 2024
# =========================================================================================
def test_gplx_verification_and_2024_license_classes(phase2_db):
    with phase2_db() as db:
        v_svc = VehicleService(db)
        r_svc = RentalService(db)
        lic_svc = LicenseService(db)

        auto_5_car = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-100.01",
                brand="Toyota",
                model="Vios AT",
                year=2025,
                seats=5,
                transmission="Số tự động",
                rental_type=RentalType.SELF_DRIVE,
                daily_rate=800_000,
                monthly_rate=18_000_000,
            )
        )
        manual_5_car = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-100.02",
                brand="Toyota",
                model="Vios MT",
                year=2024,
                seats=5,
                transmission="Số sàn",
                rental_type=RentalType.SELF_DRIVE,
                daily_rate=700_000,
                monthly_rate=16_000_000,
            )
        )
        van_16_car = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51B-160.16",
                brand="Ford",
                model="Transit 16 chỗ",
                year=2025,
                seats=16,
                transmission="Số sàn",
                rental_type=RentalType.SELF_DRIVE,
                daily_rate=1_800_000,
                monthly_rate=38_000_000,
            )
        )

        # 1. Khách chưa xác thực GPLX (UNSUBMITTED) -> bị chặn 403 khi đặt Tự lái, nhưng đặt Có tài xế thành công!
        with pytest.raises(HTTPException) as exc_unsub:
            r_svc.create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=auto_5_car.id,
                    customer_name="Khách Chưa Duyệt GPLX",
                    customer_phone="0910000001",
                    customer_id_card="079100000001",
                    rental_type=RentalType.SELF_DRIVE,
                    start_date=date(2026, 12, 10),
                    expected_end_date=date(2026, 12, 11),
                )
            )
        assert exc_unsub.value.status_code == 403

        chauffeur_contract = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=auto_5_car.id,
                customer_name="Khách Thuê Có Tài Xế",
                customer_phone="0910000001",
                customer_id_card="079100000001",
                rental_type=RentalType.WITH_DRIVER,
                start_date=date(2026, 12, 5),
                expected_end_date=date(2026, 12, 6),
            )
        )
        assert chauffeur_contract.id is not None

        # 2. Khách gửi GPLX hạng B_AUTO -> trạng thái PENDING (vẫn chưa được đặt tự lái) -> Admin từ chối -> REJECTED
        customer = r_svc.customer_dal.get_by_phone("0910000001")
        lic_svc.submit_license_for_verification(
            customer.id,
            driver_license_number="790123456789",
            license_class="B_AUTO",
            license_front_url="https://example.com/gplx_front.jpg",
        )
        assert customer.license_status == LicenseVerificationStatus.PENDING

        lic_svc.review_customer_license(
            customer.id, approve=False, reject_reason="Ảnh GPLX bị lóa góc phải"
        )
        assert customer.license_status == LicenseVerificationStatus.REJECTED

        # 3. Admin duyệt xác thực hạng B_AUTO -> đặt xe 5 chỗ Số tự động OK, nhưng đặt Số sàn bị chặn 403!
        lic_svc.review_customer_license(customer.id, approve=True, license_class="B_AUTO")
        assert customer.license_status == LicenseVerificationStatus.VERIFIED

        ok_auto = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=auto_5_car.id,
                customer_name=customer.full_name,
                customer_phone=customer.phone,
                customer_id_card=customer.id_card,
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 12),
                expected_end_date=date(2026, 12, 13),
            )
        )
        assert ok_auto.status == ContractStatus.REQUESTED

        with pytest.raises(HTTPException) as exc_manual:
            r_svc.create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=manual_5_car.id,
                    customer_name=customer.full_name,
                    customer_phone=customer.phone,
                    customer_id_card=customer.id_card,
                    rental_type=RentalType.SELF_DRIVE,
                    start_date=date(2026, 12, 14),
                    expected_end_date=date(2026, 12, 15),
                )
            )
        assert exc_manual.value.status_code == 403

        # 4. Nâng lên hạng B -> đặt Số sàn 5 chỗ OK, nhưng đặt xe 16 chỗ bị chặn (yêu cầu tối thiểu D1 theo Luật 2024)!
        lic_svc.review_customer_license(customer.id, approve=True, license_class="B")
        with pytest.raises(HTTPException) as exc_16_with_b:
            r_svc.create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=van_16_car.id,
                    customer_name=customer.full_name,
                    customer_phone=customer.phone,
                    customer_id_card=customer.id_card,
                    rental_type=RentalType.SELF_DRIVE,
                    start_date=date(2026, 12, 16),
                    expected_end_date=date(2026, 12, 17),
                )
            )
        assert exc_16_with_b.value.status_code == 403

        # 5. Có bằng hạng D1 -> đặt xe 16 chỗ thành công!
        lic_svc.review_customer_license(customer.id, approve=True, license_class="D1")
        ok_16 = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=van_16_car.id,
                customer_name=customer.full_name,
                customer_phone=customer.phone,
                customer_id_card=customer.id_card,
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 16),
                expected_end_date=date(2026, 12, 17),
            )
        )
        assert ok_16.status == ContractStatus.REQUESTED


# =========================================================================================
# 2.3, 2.4 & 2.5 DUYỆT XE MỚI (`listing_status`), `instant_book` & LỊCH CHỦ XE (`car_calendar`)
# =========================================================================================
def test_vehicle_listing_approval_pause_and_bulk_calendar(phase2_db):
    with phase2_db() as db:
        driver = DriverProfile(
            full_name="Đối Tác Chủ Xe",
            phone="0933111222",
            id_card="079333111222",
            license_class="B",
        )
        db.add(driver)
        db.commit()
        db.refresh(driver)

        v_svc = VehicleService(db)
        # Đối tác đăng xe -> tự động vào PENDING_REVIEW, ẩn khỏi tìm kiếm công khai (public_only=True)
        partner_car = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-200.01",
                brand="Kia",
                model="Carnival",
                year=2025,
                seats=7,
                driver_id=driver.id,
                owner_name=driver.full_name,
                daily_rate=1_500_000,
                monthly_rate=30_000_000,
            )
        )
        assert partner_car.listing_status == ListingStatus.PENDING_REVIEW
        assert len(v_svc.list_vehicles(public_only=True)) == 0

        # Admin duyệt -> APPROVED -> hiện lên trang tìm kiếm!
        v_svc.review_vehicle_listing(
            partner_car.id, VehicleListingReviewRequest(approve=True)
        )
        assert len(v_svc.list_vehicles(public_only=True)) == 1

        # Chủ xe bấm Tạm ẩn (PAUSED) & tắt instant_book -> ẩn khỏi tìm kiếm!
        updated = v_svc.update_listing_settings(
            partner_car.id,
            VehicleListingSettingsUpdate(instant_book=False, action="PAUSE"),
        )
        assert updated.listing_status == ListingStatus.PAUSED
        assert updated.instant_book is False
        assert len(v_svc.list_vehicles(public_only=True)) == 0

        # Mở nhận khách lại -> hiện trở lại!
        v_svc.update_listing_settings(
            partner_car.id, VehicleListingSettingsUpdate(action="RESUME")
        )
        assert len(v_svc.list_vehicles(public_only=True)) == 1

        # Thiết lập lịch giá riêng cho cả khoảng 3 ngày liên tiếp
        with transaction_scope(db):
            entries = VehicleDAL(db).upsert_calendar_range(
                vehicle_id=partner_car.id,
                start_date=date(2026, 12, 24),
                end_date=date(2026, 12, 26),
                is_blocked=False,
                custom_daily_rate=1_900_000,
                note="Giá Giáng sinh",
            )
        assert len(entries) == 3


# =========================================================================================
# 2.6, 2.7 & 2.8 GIA HẠN CHUYẾN, ĐÁNH GIÁ 2 CHIỀU + CHỈ SỐ CHỦ XE & THÔNG BÁO IN-APP
# =========================================================================================
def test_trip_extension_two_way_reviews_owner_metrics_and_notifications(phase2_db):
    with phase2_db() as db:
        driver = DriverProfile(
            full_name="Chủ Xe 5 Sao",
            phone="0944555666",
            id_card="079444555666",
            license_class="B",
        )
        db.add(driver)
        db.commit()
        db.refresh(driver)

        v_svc = VehicleService(db)
        r_svc = RentalService(db)
        lic_svc = LicenseService(db)

        car = v_svc.create_vehicle(
            VehicleCreate(
                license_plate="51K-300.01",
                brand="VinFast",
                model="VF8 Plus",
                year=2025,
                seats=5,
                driver_id=driver.id,
                owner_name=driver.full_name,
                daily_rate=1_200_000,
                weekend_rate=1_200_000,
                monthly_rate=25_000_000,
            )
        )
        v_svc.review_vehicle_listing(car.id, VehicleListingReviewRequest(approve=True))

        # Tạo & xác thực GPLX cho khách hàng 1 & 2
        c_temp = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Chính",
                customer_phone="0977111222",
                customer_id_card="079777111222",
                rental_type=RentalType.WITH_DRIVER,
                start_date=date(2026, 11, 1),
                expected_end_date=date(2026, 11, 1),
            )
        )
        r_svc.approve_booking_request(c_temp.id, BookingApprovalRequest(actor_role="DRIVER"))
        cust1 = r_svc.customer_dal.get_by_phone("0977111222")
        lic_svc.review_customer_license(cust1.id, approve=True, license_class="B")

        # Tạo chuyến tự lái: 2026-12-10 -> 2026-12-11, xác nhận cọc -> bàn giao sang ACTIVE
        trip = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name=cust1.full_name,
                customer_phone=cust1.phone,
                customer_id_card=cust1.id_card,
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 10),
                expected_end_date=date(2026, 12, 11),
                deposit_proof_image_url="https://example.com/bill_vf8.jpg",
            )
        )
        r_svc.approve_booking_request(trip.id, BookingApprovalRequest(actor_role="DRIVER"))
        r_svc.confirm_deposit(trip.id, DepositConfirmRequest(actor_role="DRIVER"))

        # Kiểm tra quét nhắc lịch sắp nhận xe (còn 2 giờ trước start_datetime 08:00 ngày 10/12)
        rem_created = r_svc.scan_upcoming_reminders(now=datetime(2026, 12, 10, 6, 0))
        assert rem_created >= 1
        # Gọi lần 2 cùng ngày không tạo trùng nhờ dedupe_key
        assert r_svc.scan_upcoming_reminders(now=datetime(2026, 12, 10, 6, 30)) == 0

        # Bàn giao xe -> ACTIVE
        r_svc.confirm_handover(trip.id, HandoverConfirmRequest(actor_role="ADMIN", handover_odometer=1000))

        # Gửi tin nhắn -> sinh thông báo MESSAGE cho chủ xe
        r_svc.post_contract_message(
            trip.id,
            ContractMessageCreate(
                sender_role="CUSTOMER",
                sender_name=cust1.full_name,
                message="Mình xin gia hạn thêm 1 ngày nhé!",
            ),
        )

        # Khách gửi yêu cầu gia hạn đến ngày 2026-12-12 -> chủ xe đồng ý
        old_total = trip.total_amount
        ext = r_svc.request_extension(
            trip.id,
            ExtensionCreateRequest(
                requested_end_date=date(2026, 12, 12),
                requested_end_time="20:00",
                note="Đi thêm Vũng Tàu 1 ngày",
            ),
        )
        assert ext.status == ExtensionStatus.PENDING
        assert ext.extra_days == 1

        trip = r_svc.resolve_extension(
            trip.id,
            ext.id,
            ExtensionResolveRequest(approve=True, actor_name=driver.full_name),
        )
        assert trip.expected_end_date == date(2026, 12, 12)
        assert trip.total_amount == old_total + ext.additional_amount

        # Nếu có đơn khác giữ lịch ngày 2026-12-13 -> yêu cầu gia hạn tiếp sang 2026-12-13 phải bị chặn 409!
        next_c = r_svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Kế Tiếp",
                customer_phone="0977333444",
                customer_id_card="079777333444",
                rental_type=RentalType.WITH_DRIVER,
                start_date=date(2026, 12, 13),
                expected_end_date=date(2026, 12, 14),
            )
        )
        r_svc.approve_booking_request(next_c.id, BookingApprovalRequest(actor_role="DRIVER"))
        with pytest.raises(HTTPException) as exc_ext_conflict:
            r_svc.request_extension(
                trip.id,
                ExtensionCreateRequest(requested_end_date=date(2026, 12, 13)),
            )
        assert exc_ext_conflict.value.status_code == 409

        # Chưa COMPLETED thì chưa được đánh giá (409)
        with pytest.raises(HTTPException) as exc_early_rev:
            r_svc.submit_two_way_review(
                trip.id,
                ContractReviewCreateRequest(
                    reviewer_role="CUSTOMER", author_name=cust1.full_name, rating=5, comment="Tốt"
                ),
            )
        assert exc_early_rev.value.status_code == 409

        # Nghiệm thu trả xe -> COMPLETED
        trip = r_svc.return_vehicle_and_checkout(
            trip.id,
            ReturnVehicleRequest(
                actual_return_date=date(2026, 12, 12),
                return_odometer=1350,
                return_fuel_percent=100,
            ),
        )
        assert trip.status == ContractStatus.COMPLETED

        # Đánh giá 2 chiều: Khách -> Xe (5 sao) & Chủ xe -> Khách (4 sao)
        rev_cust = r_svc.submit_two_way_review(
            trip.id,
            ContractReviewCreateRequest(
                reviewer_role="CUSTOMER",
                author_name=cust1.full_name,
                rating=5,
                comment="Xe VF8 rất êm, chủ xe nhiệt tình!",
            ),
        )
        rev_owner = r_svc.submit_two_way_review(
            trip.id,
            ContractReviewCreateRequest(
                reviewer_role="OWNER",
                author_name=driver.full_name,
                rating=4,
                comment="Khách trả xe sạch sẽ, đúng giờ.",
            ),
        )
        assert rev_cust.reviewer_role == "CUSTOMER"
        assert rev_owner.reviewer_role == "OWNER"

        # Cùng 1 bên đánh giá lần 2 cho cùng hợp đồng -> chặn 409!
        with pytest.raises(HTTPException) as exc_dup_rev:
            r_svc.submit_two_way_review(
                trip.id,
                ContractReviewCreateRequest(
                    reviewer_role="CUSTOMER",
                    author_name=cust1.full_name,
                    rating=5,
                    comment="Đánh giá trùng",
                ),
            )
        assert exc_dup_rev.value.status_code == 409

        # Kiểm tra chỉ số uy tín chủ xe (Owner Metrics) & Thông báo in-app
        metrics = ContractDAL(db).compute_owner_metrics(driver.id)
        assert metrics["completed_trips"] == 1
        assert metrics["avg_rating"] == 5.0
        assert metrics["total_reviews"] == 1
        assert metrics["response_rate"] == 100.0
        assert metrics["acceptance_rate"] == 100.0

        notif_dal = NotificationDAL(db)
        cust_unread = notif_dal.count_unread("CUSTOMER", recipient_id=cust1.id)
        drv_unread = notif_dal.count_unread("DRIVER", recipient_id=driver.id)
        assert cust_unread >= 3
        assert drv_unread >= 2

        notif_dal.mark_all_read("CUSTOMER", recipient_id=cust1.id)
        assert notif_dal.count_unread("CUSTOMER", recipient_id=cust1.id) == 0
