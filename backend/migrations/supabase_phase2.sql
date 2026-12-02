-- =========================================================================================
-- GIAI ĐOẠN 2 — MIGRATION CHO SUPABASE POSTGRESQL (CHẠY TRONG 1 LẦN BẤM RUN DUY NHẤT!)
-- Đã thiết kế các trường trạng thái mới dạng VARCHAR + Ràng buộc dữ liệu để KHÔNG dính lỗi
-- 55P04 của PostgreSQL Enum, an toàn 100% với dữ liệu hiện hữu.
-- =========================================================================================

-- 1. Bảng quy tắc ánh xạ loại xe / số chỗ -> hạng GPLX tối thiểu theo Luật TTATGTĐB 2024
CREATE TABLE IF NOT EXISTS public.license_class_rules (
    id SERIAL PRIMARY KEY,
    code VARCHAR(40) NOT NULL UNIQUE,
    min_seats INTEGER NOT NULL,
    max_seats INTEGER NOT NULL,
    min_license_class VARCHAR(20) NOT NULL,
    min_rank_order INTEGER NOT NULL,
    allow_auto_restricted_for_automatic_car BOOLEAN NOT NULL DEFAULT TRUE,
    description VARCHAR(255) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_license_class_rules_code ON public.license_class_rules (code);
ALTER TABLE public.license_class_rules ENABLE ROW LEVEL SECURITY;

-- 2. Bảng yêu cầu gia hạn chuyến khi đơn đang ACTIVE (trip_extensions)
CREATE TABLE IF NOT EXISTS public.trip_extensions (
    id SERIAL PRIMARY KEY,
    contract_id INTEGER NOT NULL REFERENCES public.rental_contracts(id) ON DELETE CASCADE,
    previous_end_date DATE NOT NULL,
    previous_end_datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    requested_end_date DATE NOT NULL,
    requested_end_datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    extra_days INTEGER NOT NULL DEFAULT 1,
    additional_amount DOUBLE PRECISION NOT NULL,
    pricing_breakdown_json TEXT NULL,
    customer_note VARCHAR(255) NULL,
    owner_note VARCHAR(255) NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMP WITHOUT TIME ZONE NULL
);
CREATE INDEX IF NOT EXISTS ix_trip_extensions_contract_id ON public.trip_extensions (contract_id);
CREATE INDEX IF NOT EXISTS ix_trip_extensions_status ON public.trip_extensions (status);
ALTER TABLE public.trip_extensions ENABLE ROW LEVEL SECURITY;

-- 3. Bảng thông báo in-app (notifications)
CREATE TABLE IF NOT EXISTS public.notifications (
    id SERIAL PRIMARY KEY,
    recipient_role VARCHAR(20) NOT NULL,
    recipient_id INTEGER NULL,
    category VARCHAR(40) NOT NULL DEFAULT 'BOOKING_STATE',
    title VARCHAR(180) NOT NULL,
    message TEXT NOT NULL,
    contract_id INTEGER NULL REFERENCES public.rental_contracts(id) ON DELETE SET NULL,
    vehicle_id INTEGER NULL REFERENCES public.vehicles(id) ON DELETE SET NULL,
    dedupe_key VARCHAR(120) NULL UNIQUE,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_notifications_recipient ON public.notifications (recipient_role, recipient_id, is_read);
CREATE INDEX IF NOT EXISTS ix_notifications_contract_id ON public.notifications (contract_id);
CREATE INDEX IF NOT EXISTS ix_notifications_vehicle_id ON public.notifications (vehicle_id);
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

-- 4. Mở rộng bảng vehicles (tách listing_status khỏi trạng thái vận hành status)
ALTER TABLE public.vehicles
    ADD COLUMN IF NOT EXISTS listing_status VARCHAR(30) NOT NULL DEFAULT 'APPROVED',
    ADD COLUMN IF NOT EXISTS listing_reject_reason VARCHAR(255) NULL;
CREATE INDEX IF NOT EXISTS ix_vehicles_listing_status ON public.vehicles (listing_status);

-- 5. Mở rộng bảng customers (xác thực GPLX & hạng GPLX theo Luật 2024 + điểm khách thuê)
ALTER TABLE public.customers
    ADD COLUMN IF NOT EXISTS license_class VARCHAR(20) NULL,
    ADD COLUMN IF NOT EXISTS license_front_url TEXT NULL,
    ADD COLUMN IF NOT EXISTS license_back_url TEXT NULL,
    ADD COLUMN IF NOT EXISTS license_status VARCHAR(30) NOT NULL DEFAULT 'UNSUBMITTED',
    ADD COLUMN IF NOT EXISTS license_reject_reason VARCHAR(255) NULL,
    ADD COLUMN IF NOT EXISTS license_verified_at TIMESTAMP WITHOUT TIME ZONE NULL,
    ADD COLUMN IF NOT EXISTS rating_as_renter DOUBLE PRECISION NOT NULL DEFAULT 5.0;
CREATE INDEX IF NOT EXISTS ix_customers_license_status ON public.customers (license_status);

-- 6. Mở rộng bảng reviews cho đánh giá 2 chiều (CUSTOMER <-> OWNER)
ALTER TABLE public.reviews
    ADD COLUMN IF NOT EXISTS reviewer_role VARCHAR(20) NOT NULL DEFAULT 'CUSTOMER',
    ADD COLUMN IF NOT EXISTS target_customer_id INTEGER NULL REFERENCES public.customers(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_reviews_target_customer_id ON public.reviews (target_customer_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_reviews_contract_reviewer_role
    ON public.reviews (contract_id, reviewer_role)
    WHERE contract_id IS NOT NULL;

-- 7. Seed cấu hình chính sách Giai đoạn 2
INSERT INTO public.policy_configs (key, value_float, description, updated_at) VALUES
    ('review_window_days', 14.0, 'Số ngày tối đa sau khi hoàn tất chuyến đi được phép gửi đánh giá 2 chiều', NOW()),
    ('pickup_return_reminder_hours', 3.0, 'Số giờ trước lúc nhận/trả xe hệ thống gửi thông báo nhắc lịch', NOW())
ON CONFLICT (key) DO NOTHING;

-- 8. Seed bảng ánh xạ hạng GPLX theo Luật Trật tự, an toàn giao thông đường bộ 2024 (hiệu lực 01/01/2025)
INSERT INTO public.license_class_rules (code, min_seats, max_seats, min_license_class, min_rank_order, allow_auto_restricted_for_automatic_car, description) VALUES
    ('CAR_UP_TO_8_PAX', 2, 9, 'B', 20, TRUE, 'Ô tô chở người đến 08 chỗ (không kể chỗ người lái, tổng ≤ 9 chỗ): tối thiểu hạng B (chấp nhận B số tự động nếu xe số tự động)'),
    ('PASSENGER_9_TO_16_PAX', 10, 17, 'D1', 50, FALSE, 'Ô tô chở người trên 08 chỗ đến 16 chỗ (không kể chỗ người lái): tối thiểu hạng D1'),
    ('PASSENGER_17_TO_29_PAX', 18, 30, 'D2', 60, FALSE, 'Ô tô chở người trên 16 chỗ đến 29 chỗ (không kể chỗ người lái): tối thiểu hạng D2'),
    ('PASSENGER_OVER_29_PAX', 31, 60, 'D', 70, FALSE, 'Ô tô chở người trên 29 chỗ (không kể chỗ người lái): tối thiểu hạng D')
ON CONFLICT (code) DO NOTHING;
