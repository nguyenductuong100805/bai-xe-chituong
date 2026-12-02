from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import hashlib
import threading

from fastapi import HTTPException
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.config import hash_password, verify_password
from app.core.database import Base, transaction_scope
from app.dal.policy_dal import PolicyDAL, PromoDAL
from app.dal.vehicle_dal import VehicleDAL
from app.routers.contracts import approve_booking_request, return_vehicle_and_checkout
from app.models.entities import (
    ContractStateLog,
    Customer,
    DriverProfile,
    PromoCode,
    RentalContract,
    Vehicle,
    VehicleWaitlist,
)
from app.models.enums import (
    ContractStatus,
    LicenseVerificationStatus,
    PricingMode,
    RentalType,
    VehicleStatus,
)
from app.schemas.schemas import (
    BookingApprovalRequest,
    BookingRejectionRequest,
    CancelContractRequest,
    ContractCreateRequest,
    DepositConfirmRequest,
    DepositSubmitRequest,
    HandoverConfirmRequest,
    ResolveNegotiationRequest,
    ReturnVehicleRequest,
)
from app.services.cancellation import compute_refund
from app.services.pricing import QuoteOptions, compute_quote
from app.services.rental_service import RentalService
from app.services.settlement import compute_settlement
from app.state_machine.booking_sm import (
    BookingStateMachine,
    BookingTrigger,
    InvalidBookingTransitionError,
)


@pytest.fixture()
def sqlite_file_factory(tmp_path):
    """Tạo SQLite file-backed engine để kiểm thử đa luồng (concurrent race condition) & TestClient."""
    db_file = tmp_path / "phase1_test.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 10},
    )
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, expire_on_commit=False
    )
    with SessionFactory() as seed_db:
        with transaction_scope(seed_db):
            PolicyDAL(seed_db).ensure_default_policies()
            PromoDAL(seed_db).ensure_sample_promos()
            # Tạo sẵn hồ sơ khách hàng đã xác thực GPLX hạng B cho các kịch bản thuê tự lái Giai đoạn 1
            for phone in (
                "0901111111",
                "0902222222",
                "0909409409",
                "0903333333",
                "0988000001",
                "0988000002",
                "0906666666",
                "0907778889",
                "0908889990",
            ):
                seed_db.add(
                    Customer(
                        full_name=f"Khách Đã Xác Thực {phone[-4:]}",
                        phone=phone,
                        id_card=f"079{phone[-9:]}",
                        driver_license=f"790{phone[-9:]}",
                        license_class="B",
                        license_status=LicenseVerificationStatus.VERIFIED,
                    )
                )
    yield SessionFactory, engine
    engine.dispose()


def _make_vehicle(
    session,
    plate: str = "51H-888.88",
    instant_book: bool = True,
    driver_id: int | None = None,
    daily_rate: float = 1_000_000.0,
) -> Vehicle:
    v = Vehicle(
        license_plate=plate,
        brand="Mazda",
        model="CX-5",
        year=2025,
        seats=5,
        color="Trắng",
        instant_book=instant_book,
        rental_type=RentalType.SELF_DRIVE,
        driver_id=driver_id,
        daily_rate=daily_rate,
        monthly_rate=22_000_000.0,
        insurance_daily_fee=100_000.0,
        delivery_available=True,
        delivery_free_km=5,
        delivery_fee_per_km=15_000.0,
        daily_km_limit=250,
        extra_km_fee=5_000.0,
        late_hour_fee=100_000.0,
        current_odometer=5_000,
        status=VehicleStatus.AVAILABLE,
    )
    session.add(v)
    session.commit()
    session.refresh(v)
    return v


# =========================================================================================
# 1.1 KIỂM THỬ BOOKING STATE MACHINE, ĐỒNG BỘ VEHICLE_SM, HẾT HẠN TỰ ĐỘNG & HÀNG CHỜ
# =========================================================================================
def test_booking_sm_manual_approval_and_vehicle_sync(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        car = _make_vehicle(db, plate="51H-111.11", instant_book=False)
        svc = RentalService(db)

        # 1. Đặt xe tắt instant_book -> REQUESTED (chưa giữ lịch cứng -> người thứ 2 vẫn gửi REQUESTED được)
        c1 = svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách 1",
                customer_phone="0901111111",
                customer_id_card="079111111111",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 10),
                expected_end_date=date(2026, 12, 11),
            )
        )
        c2 = svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách 2",
                customer_phone="0902222222",
                customer_id_card="079222222222",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 10),
                expected_end_date=date(2026, 12, 11),
            )
        )
        assert c1.status == ContractStatus.REQUESTED
        assert c2.status == ContractStatus.REQUESTED

        # Chưa CONFIRMED thì KHÔNG ĐƯỢC bàn giao xe (HTTP 409)
        with pytest.raises(HTTPException) as exc_info:
            svc.confirm_handover(c1.id, HandoverConfirmRequest(actor_role="ADMIN"))
        assert exc_info.value.status_code == 409

        # 2. Chủ xe duyệt c1 -> c1 sang AWAITING_DEPOSIT, đồng thời c2 trùng giờ tự động bị REJECTED
        c1 = svc.approve_booking_request(
            c1.id, BookingApprovalRequest(actor_role="DRIVER", actor_name="Chủ Xe")
        )
        assert c1.status == ContractStatus.AWAITING_DEPOSIT
        c2_refreshed = svc.contract_dal.get_by_id(c2.id)
        assert c2_refreshed.status == ContractStatus.REJECTED

        # 3. Khách nộp bill cọc -> DEPOSIT_SUBMITTED
        c1 = svc.submit_deposit_proof(
            c1.id,
            DepositSubmitRequest(
                deposit_proof_image_url="https://example.com/bill.jpg",
                actor_name="Khách 1",
            ),
        )
        assert c1.status == ContractStatus.DEPOSIT_SUBMITTED

        # Vẫn chưa CONFIRMED -> cố tình bàn giao phải trả 409 và xe vẫn AVAILABLE
        with pytest.raises(HTTPException) as exc_info2:
            svc.confirm_handover(c1.id, HandoverConfirmRequest(actor_role="ADMIN"))
        assert exc_info2.value.status_code == 409
        db.refresh(car)
        assert car.status == VehicleStatus.AVAILABLE

        # 4. Chủ xe đối soát cọc -> CONFIRMED
        c1 = svc.confirm_deposit(c1.id, DepositConfirmRequest(actor_role="DRIVER"))
        assert c1.status == ContractStatus.CONFIRMED
        assert c1.deposit_confirmed is True

        # 5. Bàn giao xe 2 bên: CONFIRMED -> ACTIVE đồng bộ xe AVAILABLE -> RENTED trong 1 transaction
        svc.confirm_handover(c1.id, HandoverConfirmRequest(actor_role="CUSTOMER", handover_odometer=5100))
        db.refresh(car)
        assert car.status == VehicleStatus.AVAILABLE  # mới 1 bên xác nhận -> chưa chạy
        c1 = svc.confirm_handover(c1.id, HandoverConfirmRequest(actor_role="DRIVER"))
        assert c1.status == ContractStatus.ACTIVE
        db.refresh(car)
        assert car.status == VehicleStatus.RENTED

        # Đang ACTIVE không thể hủy ngang (HTTP 409)
        with pytest.raises(HTTPException) as exc_cancel_active:
            svc.cancel_contract(
                c1.id, CancelContractRequest(mode="IMMEDIATE", reason="Đổi ý giữa chừng")
            )
        assert exc_cancel_active.value.status_code == 409

        # Kiểm tra bảng log chuyển đổi trạng thái đơn có đầy đủ lịch sử
        logs = db.execute(
            select(ContractStateLog)
            .where(ContractStateLog.contract_id == c1.id)
            .order_by(ContractStateLog.id.asc())
        ).scalars().all()
        statuses_chain = [lg.to_status for lg in logs]
        assert statuses_chain == [
            ContractStatus.REQUESTED,
            ContractStatus.AWAITING_DEPOSIT,
            ContractStatus.DEPOSIT_SUBMITTED,
            ContractStatus.CONFIRMED,
            ContractStatus.ACTIVE,
        ]


def test_invalid_transition_returns_http_409(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        car = _make_vehicle(db, plate="51H-409.00", instant_book=True)
        contract = RentalService(db).create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Test 409",
                customer_phone="0909409409",
                customer_id_card="079099409409",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 20),
                expected_end_date=date(2026, 12, 21),
            )
        )
        assert contract.status == ContractStatus.AWAITING_DEPOSIT

        # 1. State machine raise InvalidBookingTransitionError tường minh
        with pytest.raises(InvalidBookingTransitionError):
            BookingStateMachine.transition(ContractStatus.AWAITING_DEPOSIT, BookingTrigger.APPROVE_REQUEST)
        with pytest.raises(InvalidBookingTransitionError):
            BookingStateMachine.transition(ContractStatus.COMPLETED, BookingTrigger.START_TRIP)

        # 2. Router endpoint trả đúng HTTP 409 Conflict khi chuyển sai trạng thái
        with pytest.raises(HTTPException) as exc1:
            approve_booking_request(
                contract_id=contract.id,
                payload=BookingApprovalRequest(actor_role="DRIVER"),
                db=db,
            )
        assert exc1.value.status_code == 409

        with pytest.raises(HTTPException) as exc2:
            return_vehicle_and_checkout(
                contract_id=contract.id,
                payload=ReturnVehicleRequest(
                    actual_return_date=date(2026, 12, 21),
                    return_odometer=5200,
                ),
                db=db,
            )
        assert exc2.value.status_code == 409


def test_auto_expiration_and_waitlist_notification(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        car = _make_vehicle(db, plate="51H-222.22", instant_book=True)
        svc = RentalService(db)

        # Tạo đơn AWAITING_DEPOSIT
        c = svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Quên Cọc",
                customer_phone="0903333333",
                customer_id_card="079333333333",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 15),
                expected_end_date=date(2026, 12, 16),
            )
        )
        assert c.status == ContractStatus.AWAITING_DEPOSIT

        # Khách khác đăng ký Hàng chờ trùng khung giờ
        wait_item = VehicleWaitlist(
            vehicle_id=car.id,
            customer_name="Khách Hàng Chờ",
            customer_phone="0904444444",
            desired_start_datetime=datetime(2026, 12, 15, 8, 0),
            desired_end_datetime=datetime(2026, 12, 16, 20, 0),
            status="WAITING",
        )
        svc.contract_dal.add_waitlist(wait_item)
        db.commit()

        # Giả lập thời gian vượt quá deposit_deadline_at
        future_time = c.deposit_deadline_at + timedelta(minutes=5)
        expired_n = svc.expire_overdue_contracts(now=future_time)
        assert expired_n == 1

        db.refresh(c)
        db.refresh(wait_item)
        assert c.status == ContractStatus.EXPIRED
        assert wait_item.status == "NOTIFIED"


# =========================================================================================
# 1.2 KIỂM THỬ CHỐNG ĐẶT TRÙNG LỊCH (2 REQUEST SONG SONG + NGÀY CHỦ XE CHẶN)
# =========================================================================================
def test_concurrent_double_booking_only_one_succeeds(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as setup_db:
        car = _make_vehicle(setup_db, plate="51H-777.77", instant_book=True)
        vehicle_id = car.id

    barrier = threading.Barrier(2)

    def _book_worker(idx: int):
        session = SessionFactory()
        try:
            barrier.wait(timeout=5)
            svc = RentalService(session)
            res = svc.create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=vehicle_id,
                    customer_name=f"Khách Song Song {idx}",
                    customer_phone=f"098800000{idx}",
                    customer_id_card=f"07909900000{idx}",
                    rental_type=RentalType.SELF_DRIVE,
                    start_date=date(2026, 12, 24),
                    expected_end_date=date(2026, 12, 26),
                    start_time="08:00",
                    end_time="20:00",
                )
            )
            return ("SUCCESS", res.id)
        except HTTPException as exc:
            return ("CONFLICT", exc.status_code)
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_book_worker, 1), pool.submit(_book_worker, 2)]
        results = [f.result() for f in futures]

    successes = [r for r in results if r[0] == "SUCCESS"]
    conflicts = [r for r in results if r[0] == "CONFLICT" and r[1] == 409]

    assert len(successes) == 1, f"Kỳ vọng đúng 1 đơn thành công nhưng nhận được: {results}"
    assert len(conflicts) == 1, f"Kỳ vọng đơn còn lại bị chặn 409 nhưng nhận được: {results}"

    with SessionFactory() as check_db:
        all_contracts = check_db.execute(
            select(RentalContract).where(RentalContract.vehicle_id == vehicle_id)
        ).scalars().all()
        assert len(all_contracts) == 1


def test_owner_blocked_calendar_prevents_booking(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        car = _make_vehicle(db, plate="51H-666.66", instant_book=True)
        with transaction_scope(db):
            VehicleDAL(db).upsert_calendar_entry(
                vehicle_id=car.id,
                calendar_date=date(2026, 12, 29),
                is_blocked=True,
                note="Chủ xe dùng xe đi việc gia đình",
            )

        with pytest.raises(HTTPException) as exc_info:
            RentalService(db).create_contract_and_handover(
                ContractCreateRequest(
                    vehicle_id=car.id,
                    customer_name="Khách Đặt Trúng Ngày Chặn",
                    customer_phone="0906666666",
                    customer_id_card="079666666666",
                    rental_type=RentalType.SELF_DRIVE,
                    start_date=date(2026, 12, 28),
                    expected_end_date=date(2026, 12, 30),
                )
            )
        assert exc_info.value.status_code == 409


# =========================================================================================
# 1.3 KIỂM THỬ BỘ TÍNH GIÁ THỐNG NHẤT (`compute_quote`)
# =========================================================================================
def test_compute_quote_day_types_odd_hours_weekly_discount_and_promos(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        car = _make_vehicle(db, plate="51H-555.55", daily_rate=1_000_000.0)
        policies = PolicyDAL(db).get_policy_map()

        # Đặt giá riêng ngày 2026-09-01 = 1.300.000đ; ngày 2026-09-02 là Quốc khánh (+25% = 1.250.000đ)
        with transaction_scope(db):
            VehicleDAL(db).upsert_calendar_entry(
                vehicle_id=car.id,
                calendar_date=date(2026, 9, 1),
                is_blocked=False,
                custom_daily_rate=1_300_000.0,
            )
        cal_map = VehicleDAL(db).get_calendar_map(car.id, date(2026, 9, 1), date(2026, 9, 5))

        # A) 26 giờ (2026-09-01 08:00 -> 2026-09-02 10:00): 1 ngày CUSTOM (1.3tr) + 2 giờ lẻ (200k) = 1.5tr
        q_odd = compute_quote(
            car,
            datetime(2026, 9, 1, 8, 0),
            datetime(2026, 9, 2, 10, 0),
            QuoteOptions(include_insurance=False, delivery_distance_km=10),
            policies=policies,
            calendar_map=cal_map,
        )
        assert q_odd.billable_days == 1
        assert q_odd.rounded_odd_hours_to_day is False
        assert q_odd.odd_hour_fee == 200_000.0
        assert q_odd.base_rental_fee == 1_500_000.0
        assert q_odd.delivery_fee == 75_000.0  # (10km - 5km miễn phí) * 15.000đ

        # B) 31 giờ (2026-09-01 08:00 -> 2026-09-02 15:00): 7 giờ lẻ > 5h -> làm tròn thành 2 ngày (1.3tr + 1.25tr lễ)
        q_round = compute_quote(
            car,
            datetime(2026, 9, 1, 8, 0),
            datetime(2026, 9, 2, 15, 0),
            QuoteOptions(include_insurance=False),
            policies=policies,
            calendar_map=cal_map,
        )
        assert q_round.billable_days == 2
        assert q_round.rounded_odd_hours_to_day is True
        assert q_round.base_rental_fee == 2_550_000.0

        # C) Thuê 7 ngày -> hưởng giảm giá tuần 5% + áp dụng mã cố định GIAM150K + cọc đúng 30%
        promo_fixed = PromoDAL(db).get_by_code("GIAM150K")
        q_week = compute_quote(
            car,
            datetime(2026, 11, 2, 8, 0),
            datetime(2026, 11, 8, 20, 0),  # 7 ngày (5 ngày thường + T7 + CN = 5tr + 1.1tr + 1.1tr = 7.2tr)
            QuoteOptions(include_insurance=True, promo_code="GIAM150K"),
            policies=policies,
            promo=promo_fixed,
        )
        assert q_week.billable_days == 7
        assert q_week.base_rental_fee == 7_200_000.0
        assert q_week.duration_discount == 360_000.0  # 5% của 7.2tr
        assert q_week.promo_discount == 150_000.0
        assert q_week.deposit_amount == round(q_week.total_amount * 0.30)
        assert q_week.remaining_amount_on_pickup == q_week.total_amount - q_week.deposit_amount

        # D) Mã khuyến mãi vượt quá giới hạn lượt dùng -> raise 400
        exhausted_promo = PromoCode(
            code="HETLUOT",
            description="Đã hết lượt",
            discount_type="PERCENT",
            discount_percent=10.0,
            max_discount_amount=100_000.0,
            usage_limit=2,
            used_count=2,
            is_active=True,
        )
        with pytest.raises(HTTPException) as exc_promo:
            compute_quote(
                car,
                datetime(2026, 11, 2, 8, 0),
                datetime(2026, 11, 3, 20, 0),
                QuoteOptions(promo_code="HETLUOT"),
                policies=policies,
                promo=exhausted_promo,
            )
        assert exc_promo.value.status_code == 400


# =========================================================================================
# 1.4 KIỂM THỬ CHÍNH SÁCH HỦY ĐƠN THEO TỪNG MỐC THỜI GIAN (`compute_refund`) & ĐIỂM PHẠT CHỦ XE
# =========================================================================================
def test_cancellation_tiers_and_owner_penalty(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        driver = DriverProfile(
            full_name="Chủ Xe Uy Tín",
            phone="0911222333",
            id_card="079111222333",
            license_class="B2",
            penalty_points=0,
        )
        db.add(driver)
        db.commit()
        db.refresh(driver)

        car = _make_vehicle(db, plate="51H-333.33", instant_book=True, driver_id=driver.id)
        policies = PolicyDAL(db).get_policy_map()

        booked_at = datetime(2026, 12, 1, 10, 0)
        pickup_at = datetime(2026, 12, 10, 8, 0)

        dummy_contract = RentalContract(
            contract_code="HD-TEST-CANCEL",
            vehicle_id=car.id,
            customer_id=1,
            rental_type=RentalType.SELF_DRIVE,
            pricing_mode=PricingMode.DAILY,
            start_date=pickup_at.date(),
            expected_end_date=date(2026, 12, 12),
            start_datetime=pickup_at,
            expected_end_datetime=datetime(2026, 12, 12, 20, 0),
            base_rental_fee=3_000_000.0,
            deposit_amount=1_000_000.0,
            deposit_confirmed=True,
            handover_odometer=5000,
            total_amount=3_300_000.0,
            status=ContractStatus.CONFIRMED,
            created_at=booked_at,
        )

        # Mốc 1: Khách hủy sau 30 phút kể từ lúc đặt (<= 1 giờ ân hạn) -> hoàn 100% (1.000.000đ)
        r_grace = compute_refund(
            dummy_contract, "CUSTOMER", at=booked_at + timedelta(minutes=30), policies=policies
        )
        assert r_grace.policy_tier == "GRACE_PERIOD_100"
        assert r_grace.refund_amount == 1_000_000.0

        # Mốc 2: Khách hủy sau 5 giờ kể từ lúc đặt, còn 5 ngày trước giờ nhận (>= 2 ngày) -> hoàn 70% (700.000đ)
        r_partial = compute_refund(
            dummy_contract, "CUSTOMER", at=datetime(2026, 12, 5, 8, 0), policies=policies
        )
        assert r_partial.policy_tier == "EARLY_CANCEL_PARTIAL"
        assert r_partial.refund_amount == 700_000.0
        assert r_partial.retained_amount == 300_000.0

        # Mốc 3: Khách hủy sát giờ (chỉ còn 12 giờ trước lúc nhận xe < 2 ngày) -> hoàn 0đ
        r_late = compute_refund(
            dummy_contract, "CUSTOMER", at=datetime(2026, 12, 9, 20, 0), policies=policies
        )
        assert r_late.policy_tier == "LATE_CANCEL_NO_REFUND"
        assert r_late.refund_amount == 0.0

        # Mốc 4: Chủ xe tự ý hủy đơn đã CONFIRMED trên DB -> hoàn 100% cọc cho khách + cộng 10 điểm phạt cho chủ xe
        svc = RentalService(db)
        real_contract = svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Bị Chủ Hủy",
                customer_phone="0907778889",
                customer_id_card="079777888999",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 18),
                expected_end_date=date(2026, 12, 20),
                deposit_proof_image_url="https://example.com/bill2.jpg",
            )
        )
        svc.confirm_deposit(real_contract.id, DepositConfirmRequest(actor_role="DRIVER"))
        cancelled = svc.cancel_contract(
            real_contract.id,
            CancelContractRequest(
                mode="IMMEDIATE",
                cancelled_by="DRIVER",
                reason="Xe bận đột xuất",
                sender_name="Chủ Xe Uy Tín",
            ),
        )
        assert cancelled.status == ContractStatus.CANCELLED
        assert cancelled.refund_amount == cancelled.deposit_amount
        assert cancelled.owner_penalty_points_applied == 10
        db.refresh(driver)
        assert driver.penalty_points == 10

        # Luồng song song: Thương lượng hủy (NEGOTIATING_CANCEL -> chốt hoàn 50%)
        neg_contract = svc.create_contract_and_handover(
            ContractCreateRequest(
                vehicle_id=car.id,
                customer_name="Khách Thương Lượng",
                customer_phone="0908889990",
                customer_id_card="079888999000",
                rental_type=RentalType.SELF_DRIVE,
                start_date=date(2026, 12, 21),
                expected_end_date=date(2026, 12, 22),
                deposit_proof_image_url="https://example.com/bill3.jpg",
            )
        )
        svc.confirm_deposit(neg_contract.id, DepositConfirmRequest(actor_role="DRIVER"))
        neg_contract = svc.cancel_contract(
            neg_contract.id,
            CancelContractRequest(
                mode="NEGOTIATE",
                cancelled_by="CUSTOMER",
                reason="Xin dời lịch đột xuất",
                proposed_refund_amount=300_000.0,
            ),
        )
        assert neg_contract.status == ContractStatus.NEGOTIATING_CANCEL
        resolved = svc.resolve_negotiation(
            neg_contract.id,
            ResolveNegotiationRequest(accept=True, refund_amount=300_000.0, note="Đồng ý hỗ trợ"),
        )
        assert resolved.status == ContractStatus.CANCELLED
        assert resolved.refund_amount == 300_000.0


# =========================================================================================
# 1.5 KIỂM THỬ QUYẾT TOÁN TRẢ XE (`compute_settlement`): QUÁ NGƯỠNG GIỜ, TRẢ SỚM & HOÀN CỌC DƯ
# =========================================================================================
def test_settlement_overtime_day_rounding_and_early_return_refund(sqlite_file_factory):
    SessionFactory, _ = sqlite_file_factory
    with SessionFactory() as db:
        car = _make_vehicle(db, plate="51H-999.00", daily_rate=1_000_000.0)
        policies = PolicyDAL(db).get_policy_map()

        contract = RentalContract(
            contract_code="HD-SETTLE-01",
            vehicle_id=car.id,
            customer_id=1,
            rental_type=RentalType.SELF_DRIVE,
            pricing_mode=PricingMode.DAILY,
            start_date=date(2026, 11, 1),
            expected_end_date=date(2026, 11, 5),  # 5 ngày dự kiến
            base_rental_fee=5_000_000.0,
            duration_discount=0.0,
            driver_fee=0.0,
            insurance_fee=500_000.0,
            platform_service_fee=250_000.0,
            delivery_fee=0.0,
            discount_amount=0.0,
            deposit_amount=2_500_000.0,
            handover_odometer=10_000,
            handover_fuel_percent=100,
            total_amount=5_750_000.0,
            status=ContractStatus.ACTIVE,
        )

        # Case 1: Trả đúng ngày nhưng trễ 6 giờ (> ngưỡng 5 giờ) -> tính tròn thêm 1 ngày thuê (1.000.000đ)
        s_overtime = compute_settlement(
            contract,
            car,
            ReturnVehicleRequest(
                actual_return_date=date(2026, 11, 5),
                return_odometer=11_400,  # 5 ngày + 1 ngày làm tròn = 6 * 250 = 1.500km định mức -> không vượt km!
                return_fuel_percent=85,  # thiếu 15% -> ceil(1.5) * 150k = 300.000đ
                late_hours=6,
                cleaning_fee=150_000.0,
                damage_fee=200_000.0,
            ),
            policies=policies,
        )
        assert s_overtime.overtime_rounded_to_day is True
        assert s_overtime.overtime_hour_charge == 1_000_000.0
        assert s_overtime.extra_km == 0
        assert s_overtime.fuel_fee_charge == 300_000.0
        assert s_overtime.cleaning_fee_charge == 150_000.0
        assert s_overtime.damage_fee_charge == 200_000.0

        # Case 2: Trả sớm vào ngày 2026-11-01 (chỉ đi 1 ngày, trả sớm 4 ngày) -> cọc 2.5tr lớn hơn tổng -> hoàn cọc dư!
        # Tiền thuê điều chỉnh = 1 ngày (1tr) + 20% * 4 ngày chưa dùng (800k) = 1.800.000đ
        # Tổng = 1.8tr + bảo hiểm 500k + phí sàn 250k = 2.550.000đ (nếu cọc 3.000.000đ thì hoàn lại 450.000đ)
        contract.deposit_amount = 3_000_000.0
        s_early = compute_settlement(
            contract,
            car,
            ReturnVehicleRequest(
                actual_return_date=date(2026, 11, 1),
                return_odometer=10_150,
                return_fuel_percent=100,
                late_hours=0,
            ),
            policies=policies,
        )
        assert s_early.early_return_unused_days == 4
        assert s_early.early_return_fee == 800_000.0
        assert s_early.adjusted_base_rental_fee == 1_800_000.0
        assert s_early.total_amount == 2_550_000.0
        assert s_early.excess_deposit_refund == 450_000.0
        assert s_early.additional_payment_required == 0.0


# =========================================================================================
# NGUYÊN TẮC 9: KIỂM THỬ HASH MẬT KHẨU PBKDF2-SHA256 & TƯƠNG THÍCH NGƯỢC SHA-256 CŨ
# =========================================================================================
def test_password_hashing_and_legacy_compatibility():
    hashed = hash_password("MatKhauManh@2026")
    assert hashed.startswith("pbkdf2_sha256$")
    assert verify_password("MatKhauManh@2026", hashed) is True
    assert verify_password("SaiMatKhau", hashed) is False

    # Đảm bảo user cũ trên Supabase đang lưu SHA-256 vẫn đăng nhập bình thường
    legacy_sha256 = hashlib.sha256("123456".encode("utf-8")).hexdigest()
    assert verify_password("123456", legacy_sha256) is True
