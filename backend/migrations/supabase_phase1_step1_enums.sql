-- =========================================================================================
-- BƯỚC 1 / 2: THÊM GIÁ TRỊ MỚI CHO ENUM (BẤM RUN RIÊNG PHẦN NÀY TRƯỚC ĐỂ POSTGRES COMMIT ENUM)
-- Lý do: Supabase SQL Editor tự bọc cả lần bấm Run vào 1 transaction, nên PostgreSQL yêu cầu
-- commit ALTER TYPE ADD VALUE trước rồi mới dùng giá trị mới trong lệnh INSERT/UPDATE ở Bước 2.
-- =========================================================================================

ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS 'REQUESTED';
ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS 'AWAITING_DEPOSIT';
ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS 'DEPOSIT_SUBMITTED';
ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS 'CONFIRMED';
ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS 'EXPIRED';
ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS 'REJECTED';
