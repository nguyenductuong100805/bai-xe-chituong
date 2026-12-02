-- =========================================================================================
-- BƯỚC 2 / 2: TẠO BẢNG, THÊM CỘT, SEED CHÍNH SÁCH & ĐỒNG BỘ DỮ LIỆU (CHẠY SAU KHI BƯỚC 1 XONG)
-- =========================================================================================

-- 1. Bảng cấu hình tham số chính sách động (policy_configs)
CREATE TABLE IF NOT EXISTS public.policy_configs (
    id SERIAL PRIMARY KEY,
    key VARCHAR(80) NOT NULL UNIQUE,
    value_float DOUBLE PRECISION NOT NULL,
    description VARCHAR(255) NOT NULL DEFAULT '',
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_policy_configs_key ON public.policy_configs (key);
ALTER TABLE public.policy_configs ENABLE ROW LEVEL SECURITY;

-- 2. Bảng lịch xe chủ động của chủ xe (car_calendar: chặn ngày bận & đặt giá riêng theo ngày)
CREATE TABLE IF NOT EXISTS public.car_calendar (
    id SERIAL PRIMARY KEY,
    vehicle_id INTEGER NOT NULL REFERENCES public.vehicles(id) ON DELETE CASCADE,
    calendar_date DATE NOT NULL,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    custom_daily_rate DOUBLE PRECISION NULL,
    note VARCHAR(255) NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_car_calendar_vehicle_date UNIQUE (vehicle_id, calendar_date)
);
CREATE INDEX IF NOT EXISTS ix_car_calendar_vehicle_date ON public.car_calendar (vehicle_id, calendar_date);
ALTER TABLE public.car_calendar ENABLE ROW LEVEL SECURITY;

-- 3. Bảng nhật ký chuyển đổi trạng thái đơn đặt xe (contract_state_logs)
CREATE TABLE IF NOT EXISTS public.contract_state_logs (
    id SERIAL PRIMARY KEY,
    contract_id INTEGER NOT NULL REFERENCES public.rental_contracts(id) ON DELETE CASCADE,
    from_status contractstatus NULL,
    to_status contractstatus NOT NULL,
    trigger VARCHAR(60) NOT NULL,
    actor_role VARCHAR(30) NOT NULL DEFAULT 'SYSTEM',
    actor_name VARCHAR(120) NULL,
    reason TEXT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_contract_state_logs_contract_id ON public.contract_state_logs (contract_id);
ALTER TABLE public.contract_state_logs ENABLE ROW LEVEL SECURITY;

-- 4. Mở rộng bảng vehicles, driver_profiles, user_accounts, promo_codes, rental_contracts
ALTER TABLE public.vehicles
    ADD COLUMN IF NOT EXISTS instant_book BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS weekend_rate DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS holiday_rate DOUBLE PRECISION NULL;

ALTER TABLE public.driver_profiles
    ADD COLUMN IF NOT EXISTS penalty_points INTEGER NOT NULL DEFAULT 0;

ALTER TABLE public.user_accounts
    ALTER COLUMN password_hash TYPE VARCHAR(255);

ALTER TABLE public.promo_codes
    ADD COLUMN IF NOT EXISTS discount_type VARCHAR(20) NOT NULL DEFAULT 'PERCENT',
    ADD COLUMN IF NOT EXISTS discount_amount_fixed DOUBLE PRECISION NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS min_order_value DOUBLE PRECISION NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS valid_from TIMESTAMP WITHOUT TIME ZONE NULL,
    ADD COLUMN IF NOT EXISTS valid_until TIMESTAMP WITHOUT TIME ZONE NULL,
    ADD COLUMN IF NOT EXISTS usage_limit INTEGER NULL,
    ADD COLUMN IF NOT EXISTS used_count INTEGER NOT NULL DEFAULT 0;

ALTER TABLE public.rental_contracts
    ADD COLUMN IF NOT EXISTS approval_deadline_at TIMESTAMP WITHOUT TIME ZONE NULL,
    ADD COLUMN IF NOT EXISTS deposit_deadline_at TIMESTAMP WITHOUT TIME ZONE NULL,
    ADD COLUMN IF NOT EXISTS duration_discount DOUBLE PRECISION NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS platform_service_fee DOUBLE PRECISION NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS remaining_amount_on_pickup DOUBLE PRECISION NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS pricing_breakdown_json TEXT NULL,
    ADD COLUMN IF NOT EXISTS settlement_breakdown_json TEXT NULL,
    ADD COLUMN IF NOT EXISTS cancelled_by VARCHAR(30) NULL,
    ADD COLUMN IF NOT EXISTS owner_penalty_points_applied INTEGER NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS ix_vehicles_driver_id ON public.vehicles (driver_id);
CREATE INDEX IF NOT EXISTS ix_user_accounts_customer_id ON public.user_accounts (customer_id);
CREATE INDEX IF NOT EXISTS ix_user_accounts_driver_id ON public.user_accounts (driver_id);
CREATE INDEX IF NOT EXISTS ix_reviews_contract_id ON public.reviews (contract_id);

-- 5. Seed cấu hình chính sách mặc định
INSERT INTO public.policy_configs (key, value_float, description, updated_at) VALUES
    ('deposit_rate', 0.30, 'Tỷ lệ đặt cọc giữ chỗ mặc định (30% tổng tiền đơn)', NOW()),
    ('platform_service_fee_rate', 0.05, 'Tỷ lệ phí dịch vụ sàn tính trên giá thuê cơ bản (5%)', NOW()),
    ('weekend_surcharge_rate', 0.10, 'Tỷ lệ phụ thu cuối tuần Thứ 7/CN khi chủ xe chưa đặt giá riêng (10%)', NOW()),
    ('holiday_surcharge_rate', 0.25, 'Tỷ lệ phụ thu ngày lễ lớn khi chủ xe chưa đặt giá riêng (25%)', NOW()),
    ('odd_hour_full_day_threshold', 5.0, 'Số giờ lẻ vượt quá ngưỡng này được làm tròn thành 1 ngày thuê', NOW()),
    ('weekly_discount_min_days', 7.0, 'Số ngày thuê tối thiểu để hưởng chiết khấu tuần', NOW()),
    ('weekly_discount_rate', 0.05, 'Tỷ lệ giảm giá thuê theo tuần (5%)', NOW()),
    ('monthly_discount_min_days', 30.0, 'Số ngày thuê tối thiểu để hưởng chiết khấu tháng', NOW()),
    ('monthly_discount_rate', 0.15, 'Tỷ lệ giảm giá thuê theo tháng khi chọn gói ngày (15%)', NOW()),
    ('request_approval_timeout_minutes', 120.0, 'Thời hạn chờ chủ xe duyệt đơn REQUESTED (phút)', NOW()),
    ('deposit_payment_timeout_minutes', 60.0, 'Thời hạn chờ khách chuyển khoản cọc AWAITING_DEPOSIT (phút)', NOW()),
    ('free_cancel_grace_hours', 1.0, 'Số giờ ân hạn sau khi đặt được hủy miễn phí hoàn 100% cọc', NOW()),
    ('partial_refund_min_days', 2.0, 'Số ngày tối thiểu trước giờ nhận xe để được hoàn một phần cọc', NOW()),
    ('partial_refund_rate', 0.70, 'Tỷ lệ hoàn cọc khi khách hủy trước M ngày (70%)', NOW()),
    ('owner_cancel_penalty_points', 10.0, 'Điểm phạt ghi nhận cho chủ xe khi tự ý hủy đơn đã CONFIRMED', NOW()),
    ('overtime_full_day_threshold_hours', 5.0, 'Số giờ trả xe trễ vượt ngưỡng này sẽ tính tròn thêm 1 ngày thuê', NOW()),
    ('early_return_unused_fee_rate', 0.20, 'Tỷ lệ phí giữ lịch trên phần ngày chưa sử dụng khi trả xe sớm (20%)', NOW()),
    ('fuel_fee_per_10_percent', 150000.0, 'Đơn giá bù nhiên liệu thiếu cho mỗi 10% bình xăng/pin (VNĐ)', NOW())
ON CONFLICT (key) DO NOTHING;

-- 6. Seed mã khuyến mãi mẫu (PERCENT & FIXED)
INSERT INTO public.promo_codes (code, description, discount_type, discount_percent, discount_amount_fixed, max_discount_amount, min_order_value, usage_limit, used_count, is_active) VALUES
    ('MIOTO10', 'Giảm 10% tối đa 300.000đ cho mọi chuyến xe', 'PERCENT', 10.0, 0.0, 300000.0, 500000.0, 500, 0, TRUE),
    ('VIP20', 'Giảm 20% tối đa 800.000đ cho đơn từ 2.000.000đ', 'PERCENT', 20.0, 0.0, 800000.0, 2000000.0, 200, 0, TRUE),
    ('GIAM150K', 'Giảm trực tiếp 150.000đ cho đơn từ 1.000.000đ', 'FIXED', 0.0, 150000.0, 150000.0, 1000000.0, 300, 0, TRUE)
ON CONFLICT (code) DO NOTHING;

-- 7. Chuyển đổi dữ liệu cũ đang ở PENDING_HANDOVER sang trạng thái chuẩn mới
INSERT INTO public.contract_state_logs (contract_id, from_status, to_status, trigger, actor_role, actor_name, reason, created_at)
SELECT
    id,
    'PENDING_HANDOVER'::contractstatus,
    CASE
        WHEN deposit_confirmed = TRUE THEN 'CONFIRMED'::contractstatus
        WHEN deposit_proof_image_url IS NOT NULL AND deposit_proof_image_url <> '' THEN 'DEPOSIT_SUBMITTED'::contractstatus
        ELSE 'AWAITING_DEPOSIT'::contractstatus
    END,
    'MIGRATE_PHASE1',
    'SYSTEM',
    'Supabase Migration',
    'Đồng bộ trạng thái PENDING_HANDOVER sang State Machine Giai đoạn 1',
    NOW()
FROM public.rental_contracts
WHERE status = 'PENDING_HANDOVER'::contractstatus;

UPDATE public.rental_contracts
SET
    remaining_amount_on_pickup = GREATEST(0, total_amount - deposit_amount),
    deposit_deadline_at = COALESCE(deposit_deadline_at, NOW() + INTERVAL '24 hours'),
    status = CASE
        WHEN deposit_confirmed = TRUE THEN 'CONFIRMED'::contractstatus
        WHEN deposit_proof_image_url IS NOT NULL AND deposit_proof_image_url <> '' THEN 'DEPOSIT_SUBMITTED'::contractstatus
        ELSE 'AWAITING_DEPOSIT'::contractstatus
    END
WHERE status = 'PENDING_HANDOVER'::contractstatus;
