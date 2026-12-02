"""Add direct_messages table for 1-on-1 Admin-User chat and enforce owner-approval-first flow

Revision ID: 0005_direct_messages
Revises: 0004_avatars_and_reviews
Create Date: 2026-12-02

"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import inspect, text

from app.core.database import Base

revision: str = "0005_direct_messages"
down_revision: Union[str, None] = "0004_avatars_and_reviews"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    inspector = inspect(bind)
    if "vehicles" in inspector.get_table_names():
        bind.execute(text("UPDATE vehicles SET instant_book = 0 WHERE instant_book = 1"))


def downgrade() -> None:
    pass
