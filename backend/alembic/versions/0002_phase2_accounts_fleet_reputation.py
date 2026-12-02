"""Phase 2: GPLX verification & 2024 license classes, vehicle listing review, trip extensions, 2-way reviews, notifications

Revision ID: 0002_phase2_reputation
Revises: 0001_phase1_booking
Create Date: 2026-12-02

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

from app.core.config import DEFAULT_POLICY_CONFIGS
from app.core.database import Base

revision: str = "0002_phase2_reputation"
down_revision: Union[str, None] = "0001_phase1_booking"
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
        val = col.default.arg if (col.default and col.default.arg is not None) else ""
        if hasattr(val, "value"):
            val = val.value
        return f" DEFAULT '{val}'"
    return ""


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    # 1. Tạo các bảng mới (license_class_rules, trip_extensions, notifications)
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)

    # 2. Bổ sung các cột mới vào bảng hiện hữu (vehicles, customers, reviews) không làm mất dữ liệu
    for table_name, table_obj in Base.metadata.tables.items():
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        for col in table_obj.columns:
            if col.name in existing_cols:
                continue
            compiled_type = col.type.compile(dialect=bind.dialect)
            default_clause = _sql_default_for_column(col, dialect) if not col.nullable else ""
            if col.nullable:
                sql = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {compiled_type} NULL"
            else:
                sql = f"ALTER TABLE {table_name} ADD COLUMN {col.name} {compiled_type} NOT NULL{default_clause}"
            bind.execute(text(sql))

    # 3. Seed cấu hình chính sách mới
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

    # 4. Seed bảng ánh xạ hạng GPLX theo Luật TTATGTĐB 2024
    default_rules = [
        (
            "CAR_UP_TO_8_PAX",
            2,
            9,
            "B",
            20,
            1 if dialect != "postgresql" else True,
            "Ô tô chở người đến 08 chỗ (không kể chỗ người lái, tổng ≤ 9 chỗ): tối thiểu hạng B (chấp nhận B số tự động nếu xe số tự động)",
        ),
        (
            "PASSENGER_9_TO_16_PAX",
            10,
            17,
            "D1",
            50,
            0 if dialect != "postgresql" else False,
            "Ô tô chở người trên 08 chỗ đến 16 chỗ (không kể chỗ người lái): tối thiểu hạng D1",
        ),
        (
            "PASSENGER_17_TO_29_PAX",
            18,
            30,
            "D2",
            60,
            0 if dialect != "postgresql" else False,
            "Ô tô chở người trên 16 chỗ đến 29 chỗ (không kể chỗ người lái): tối thiểu hạng D2",
        ),
        (
            "PASSENGER_OVER_29_PAX",
            31,
            60,
            "D",
            70,
            0 if dialect != "postgresql" else False,
            "Ô tô chở người trên 29 chỗ (không kể chỗ người lái): tối thiểu hạng D",
        ),
    ]
    for code, min_s, max_s, min_cls, rank_ord, allow_auto, desc in default_rules:
        exists = bind.execute(
            text("SELECT COUNT(1) FROM license_class_rules WHERE code = :c"), {"c": code}
        ).scalar()
        if not exists:
            bind.execute(
                text(
                    "INSERT INTO license_class_rules "
                    "(code, min_seats, max_seats, min_license_class, min_rank_order, allow_auto_restricted_for_automatic_car, description) "
                    "VALUES (:c, :mins, :maxs, :mcls, :rord, :auto_ok, :d)"
                ),
                {
                    "c": code,
                    "mins": min_s,
                    "maxs": max_s,
                    "mcls": min_cls,
                    "rord": rank_ord,
                    "auto_ok": allow_auto,
                    "d": desc,
                },
            )


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("trip_extensions")
    op.drop_table("license_class_rules")
