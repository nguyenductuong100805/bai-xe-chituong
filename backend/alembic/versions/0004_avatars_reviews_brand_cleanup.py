"""Add account avatars, review author account metadata, and CHITUONG10 promo

Revision ID: 0004_avatars_and_reviews
Revises: 0003_phase3_complete
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

from app.core.database import Base

revision: str = "0004_avatars_and_reviews"
down_revision: Union[str, None] = "0003_phase3_complete"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)

    for table_name, table_obj in Base.metadata.tables.items():
        existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
        for col in table_obj.columns:
            if col.name in existing_cols:
                continue
            compiled_type = col.type.compile(dialect=bind.dialect)
            bind.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col.name} {compiled_type} NULL"))


def downgrade() -> None:
    pass
