"""Phase 1: Booking state machine, policies, car calendar, unified pricing & settlement

Revision ID: 0001_phase1_booking
Revises:
Create Date: 2026-12-02

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

from app.core.config import DEFAULT_POLICY_CONFIGS
from app.core.database import Base

revision: str = "0001_phase1_booking"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _sql_default_for_column(col: sa.Column, dialect: str) -> str:
    type_name = type(col.type).__name__.upper()
    if "BOOLEAN" in type_name:
        default_bool = True if (col.default and col.default.arg is True) else False
        if dialect == "postgresql":
            return " DEFAULT TRUE" if default_bool else " DEFAULT FALSE"
        return " DEFAULT 1" if default_bool else " DEFAULT 0"
    if "INTEGER" in type_name or "FLOAT" in type_name or "NUMERIC" in type_name:
        val = col.default.arg if (col.default and isinstance(col.default.arg, (int, float))) else 0
        return f" DEFAULT {val}"
    if "STRING" in type_name or "TEXT" in type_name or "ENUM" in type_name:
        val = col.default.arg if (col.default and isinstance(col.default.arg, str)) else ""
        if hasattr(val, "value"):
            val = val.value
        return f" DEFAULT '{val}'"
    return ""


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    inspector = inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Mở rộng enum PostgreSQL (nếu chạy trên Supabase Postgres)
    if dialect == "postgresql" and "rental_contracts" in existing_tables:
        with op.get_context().autocommit_block():
            for enum_val in (
                "REQUESTED",
                "AWAITING_DEPOSIT",
                "DEPOSIT_SUBMITTED",
                "CONFIRMED",
                "EXPIRED",
                "REJECTED",
            ):
                bind.execute(
                    text(f"ALTER TYPE contractstatus ADD VALUE IF NOT EXISTS '{enum_val}'")
                )

    # 2. Tạo các bảng mới chưa có từ ORM metadata
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)

    # 3. Tự động đối chiếu toàn bộ cột trong ORM metadata và bổ sung mọi cột còn thiếu (không mất dữ liệu cũ)
    for table_name, table_obj in Base.metadata.tables.items():
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        for col in table_obj.columns:
            if col.name in existing_cols:
                continue
            compiled_type = col.type.compile(dialect=bind.dialect)
            default_clause = _sql_default_for_column(col, dialect) if not col.nullable else ""
            null_clause = " NULL" if col.nullable else f" NOT NULL{default_clause}"
            if col.nullable:
                sql = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {compiled_type} NULL"
            else:
                sql = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {compiled_type}{null_clause}"
            bind.execute(text(sql))

    if dialect == "postgresql":
        bind.execute(
            text("ALTER TABLE user_accounts ALTER COLUMN password_hash TYPE VARCHAR(255)")
        )

    # 4. Chuyển đổi dữ liệu cũ PENDING_HANDOVER sang trạng thái tương ứng trong State Machine mới
    bind.execute(
        text(
            """
            UPDATE rental_contracts
            SET status = CASE
                WHEN deposit_confirmed = TRUE THEN 'CONFIRMED'
                WHEN deposit_proof_image_url IS NOT NULL AND deposit_proof_image_url <> '' THEN 'DEPOSIT_SUBMITTED'
                ELSE 'AWAITING_DEPOSIT'
            END
            WHERE status = 'PENDING_HANDOVER'
            """
        )
        if dialect == "postgresql"
        else text(
            """
            UPDATE rental_contracts
            SET status = CASE
                WHEN deposit_confirmed = 1 THEN 'CONFIRMED'
                WHEN deposit_proof_image_url IS NOT NULL AND deposit_proof_image_url <> '' THEN 'DEPOSIT_SUBMITTED'
                ELSE 'AWAITING_DEPOSIT'
            END
            WHERE status = 'PENDING_HANDOVER'
            """
        )
    )

    # 5. Khởi tạo bảng cấu hình chính sách mặc định nếu chưa có
    now = datetime.now()
    for key, (val, desc) in DEFAULT_POLICY_CONFIGS.items():
        exists = bind.execute(
            text("SELECT COUNT(1) FROM policy_configs WHERE key = :k"), {"k": key}
        ).scalar()
        if not exists:
            bind.execute(
                text(
                    "INSERT INTO policy_configs (key, value_float, description, updated_at) "
                    "VALUES (:k, :v, :d, :u)"
                ),
                {"k": key, "v": val, "d": desc, "u": now},
            )


def downgrade() -> None:
    op.drop_table("contract_state_logs")
    op.drop_table("car_calendar")
    op.drop_table("policy_configs")
