-- =========================================================================================
-- GIAI ĐOẠN 3 + BẢN NÂNG CẤP TOÀN DIỆN BÃI XE CHÍ TƯỜNG — SUPABASE POSTGRESQL
-- (CHẠY TRONG 1 LẦN BẤM RUN DUY NHẤT TRÊN SUPABASE SQL EDITOR!)
-- Bao gồm:
--   1. Gói thuê xe có tài xế (Nội thành giờ/ngày, Liên tỉnh km/chuyến, Lưu trú qua đêm, Miễn thế chấp)
--   2. Bảng Sự cố & Khiếu nại (incidents) kèm RLS & Index
--   3. Ảnh đại diện (avatar_url) cho Tài khoản, Khách hàng, Tài xế & Thông tin tài khoản người đánh giá
--   4. Mã giảm giá CHITUONG10 & Cấu hình chính sách bảo mật Signed URL
--   5. Tự động làm sạch lỗi lặp tên hãng + tên xe trên dữ liệu xe hiện có
-- =========================================================================================

-- 1. Mở rộng bảng vehicles: biểu phí gói thuê có tài xế & lưu trú qua đêm
ALTER TABLE public.vehicles
    ADD COLUMN IF NOT EXISTS chauffeur_hourly_rate DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS chauffeur_intercity_per_km DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS driver_overnight_fee DOUBLE PRECISION NOT NULL DEFAULT 350000.0;

-- 2. Mở rộng bảng rental_contracts: gói thuê có tài xế, điểm đón - điểm đến, km dự kiến, phụ phí qua đêm
ALTER TABLE public.rental_contracts
    ADD COLUMN IF NOT EXISTS chauffeur_package VARCHAR(30) NOT NULL DEFAULT 'NONE',
    ADD COLUMN IF NOT EXISTS pickup_location VARCHAR(255) NULL,
    ADD COLUMN IF NOT EXISTS dropoff_location VARCHAR(255) NULL,
    ADD COLUMN IF NOT EXISTS estimated_trip_km INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS overnight_nights INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS overnight_fee DOUBLE PRECISION NOT NULL DEFAULT 0.0;

-- 3. Bổ sung ảnh đại diện (avatar_url) cho tài khoản, khách hàng, tài xế & tài khoản người đánh giá (reviews)
ALTER TABLE public.vehicles
    ALTER COLUMN image_url TYPE TEXT,
    ALTER COLUMN walkaround_video_url TYPE TEXT;

ALTER TABLE public.user_accounts
    ADD COLUMN IF NOT EXISTS avatar_url TEXT NULL;

ALTER TABLE public.customers
    ADD COLUMN IF NOT EXISTS avatar_url TEXT NULL;

ALTER TABLE public.driver_profiles
    ADD COLUMN IF NOT EXISTS avatar_url TEXT NULL;

ALTER TABLE public.reviews
    ADD COLUMN IF NOT EXISTS author_username VARCHAR(60) NULL,
    ADD COLUMN IF NOT EXISTS author_avatar_url TEXT NULL;

-- Đồng bộ chéo avatar_url giữa user_accounts <-> customers / driver_profiles / reviews nếu có sẵn
UPDATE public.customers c
SET avatar_url = u.avatar_url
FROM public.user_accounts u
WHERE u.customer_id = c.id AND c.avatar_url IS NULL AND u.avatar_url IS NOT NULL;

UPDATE public.driver_profiles d
SET avatar_url = u.avatar_url
FROM public.user_accounts u
WHERE u.driver_id = d.id AND d.avatar_url IS NULL AND u.avatar_url IS NOT NULL;

UPDATE public.user_accounts u
SET avatar_url = c.avatar_url
FROM public.customers c
WHERE u.customer_id = c.id AND u.avatar_url IS NULL AND c.avatar_url IS NOT NULL;

UPDATE public.user_accounts u
SET avatar_url = d.avatar_url
FROM public.driver_profiles d
WHERE u.driver_id = d.id AND u.avatar_url IS NULL AND d.avatar_url IS NOT NULL;

UPDATE public.reviews r
SET author_avatar_url = u.avatar_url
FROM public.user_accounts u
WHERE r.author_username = u.username AND u.avatar_url IS NOT NULL;

-- 4. Tạo bảng quản lý Sự cố & Tranh chấp (incidents)
CREATE TABLE IF NOT EXISTS public.incidents (
    id SERIAL PRIMARY KEY,
    contract_id INTEGER NOT NULL REFERENCES public.rental_contracts(id) ON DELETE CASCADE,
    vehicle_id INTEGER NOT NULL REFERENCES public.vehicles(id) ON DELETE CASCADE,
    reporter_role VARCHAR(20) NOT NULL,
    reporter_name VARCHAR(120) NOT NULL,
    incident_type VARCHAR(30) NOT NULL DEFAULT 'OTHER',
    severity VARCHAR(20) NOT NULL DEFAULT 'MEDIUM',
    description TEXT NOT NULL,
    evidence_urls_json TEXT NULL,
    claimed_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    admin_resolution_note TEXT NULL,
    resolved_compensation_amount DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    resolved_by VARCHAR(120) NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMP WITHOUT TIME ZONE NULL
);

CREATE INDEX IF NOT EXISTS ix_incidents_contract_id ON public.incidents (contract_id);
CREATE INDEX IF NOT EXISTS ix_incidents_vehicle_id ON public.incidents (vehicle_id);
CREATE INDEX IF NOT EXISTS ix_incidents_status ON public.incidents (status);
CREATE INDEX IF NOT EXISTS ix_incidents_incident_type ON public.incidents (incident_type);
ALTER TABLE public.incidents ENABLE ROW LEVEL SECURITY;

-- 5. Bổ sung cấu hình chính sách Giai đoạn 3
INSERT INTO public.policy_configs (key, value_float, description, updated_at) VALUES
    ('default_driver_overnight_fee', 350000.0, 'Phụ phí tài xế lưu trú qua đêm mặc định mỗi đêm (VNĐ)', NOW()),
    ('default_chauffeur_hourly_rate', 150000.0, 'Đơn giá thuê xe có tài xế gói nội thành theo giờ mặc định (VNĐ/giờ)', NOW()),
    ('default_chauffeur_intercity_per_km', 12000.0, 'Đơn giá thuê xe có tài xế đi liên tỉnh mặc định (VNĐ/km)', NOW()),
    ('kyc_signed_url_ttl_seconds', 300.0, 'Thời hạn hiệu lực của đường dẫn tạm thời xem ảnh CCCD/GPLX (giây)', NOW())
ON CONFLICT (key) DO NOTHING;

-- 6. Bổ sung mã ưu đãi chính thức CHITUONG10 của Bãi Xe Chí Tường
INSERT INTO public.promo_codes (code, description, discount_type, discount_percent, discount_amount_fixed, max_discount_amount, min_order_value, usage_limit, used_count, is_active)
VALUES ('CHITUONG10', 'Giảm 10% tối đa 300.000đ cho mọi chuyến xe tại Bãi Xe Chí Tường', 'PERCENT', 10.0, 0.0, 300000.0, 500000.0, 500, 0, TRUE)
ON CONFLICT (code) DO NOTHING;

-- 7. Tự động cắt phần hãng xe bị gõ lặp trong cột model & cập nhật tên Bãi Xe Chí Tường cho tài khoản cũ
UPDATE public.vehicles
SET model = BTRIM(SUBSTRING(model FROM CHAR_LENGTH(brand) + 2))
WHERE LOWER(model) LIKE LOWER(brand) || ' %'
  AND CHAR_LENGTH(BTRIM(SUBSTRING(model FROM CHAR_LENGTH(brand) + 2))) > 0;

UPDATE public.user_accounts
SET full_name = REPLACE(full_name, 'Nhà Xe Chí Tường', 'Bãi Xe Chí Tường')
WHERE full_name LIKE '%Nhà Xe Chí Tường%';

-- 8. Bảng Tin nhắn riêng 1-1 giữa Ban quản trị (Admin) và Chủ xe / Khách hàng (direct_messages)
CREATE TABLE IF NOT EXISTS public.direct_messages (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.user_accounts(id) ON DELETE CASCADE,
    sender_role VARCHAR(20) NOT NULL,
    sender_name VARCHAR(120) NOT NULL,
    message TEXT NOT NULL,
    image_url TEXT NULL,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_direct_messages_user_created ON public.direct_messages (user_id, created_at);
CREATE INDEX IF NOT EXISTS ix_direct_messages_user_unread ON public.direct_messages (user_id, is_read);
ALTER TABLE public.direct_messages ENABLE ROW LEVEL SECURITY;

-- Chuyển toàn bộ xe về quy trình chuẩn: Chủ xe xem giờ lấy xe & duyệt trước -> Khách mới chuyển cọc sau
UPDATE public.vehicles SET instant_book = FALSE WHERE instant_book = TRUE;

-- 9. Khởi tạo bucket riêng tư 'kyc-documents' trên Supabase Storage (an toàn nếu đã tồn tại)
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'storage' AND table_name = 'buckets') THEN
        INSERT INTO storage.buckets (id, name, public)
        VALUES ('kyc-documents', 'kyc-documents', FALSE)
        ON CONFLICT (id) DO UPDATE SET public = FALSE;
    END IF;
EXCEPTION WHEN OTHERS THEN
    NULL;
END $$;
