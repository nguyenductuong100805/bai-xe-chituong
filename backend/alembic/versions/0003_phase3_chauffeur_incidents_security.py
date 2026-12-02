"""Phase 3: Chauffeur packages, incidents & disputes, owner revenue reporting, and security configs

Revision ID: 0003_phase3_complete
Revises: 0002_phase2_reputation
Create Date: 2026-12-02

"""
from datetime import datetime
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

from app.core.config import DEFAULT_POLICY_CONFIGS
from app.core.database import Base

revision: str = "0003_phase3_complete"
down_revision: Union[str, None] = "0002_phase2_reputation"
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

    # 1. Tạo bảng mới (incidents)
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)

    # 2. Bổ sung các cột mới vào bảng hiện hữu (vehicles, rental_contracts) không làm mất dữ liệu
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

    # 3. Seed cấu hình chính sách Giai đoạn 3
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
    op.drop_table("incidents")
