from contextlib import contextmanager
import os
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

import app.core.config  # noqa: F401  (Đảm bảo nạp biến môi trường từ .env trước khi khởi tạo engine)

_default_sqlite = (
    "sqlite:////tmp/car_rental.db"
    if os.environ.get("VERCEL")
    else "sqlite:///./car_rental.db"
)
DATABASE_URL = os.environ.get("DATABASE_URL", _default_sqlite)
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)

_is_sqlite = DATABASE_URL.startswith("sqlite")
_engine_kwargs = {"echo": False}
if _is_sqlite:
    _engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 10}
elif os.environ.get("VERCEL"):
    # Trên Vercel Serverless + Supabase Pooler: dùng NullPool để giải phóng kết nối ngay sau mỗi request,
    # chống triệt để lỗi nghẽn MaxClientsInSessionMode làm rớt request khi nhiều tab/người dùng truy cập.
    _engine_kwargs["poolclass"] = NullPool
    _engine_kwargs["connect_args"] = {"connect_timeout": 8}
else:
    _engine_kwargs["pool_pre_ping"] = True
    _engine_kwargs["pool_size"] = 5
    _engine_kwargs["max_overflow"] = 10
    _engine_kwargs["pool_recycle"] = 180
    _engine_kwargs["connect_args"] = {"connect_timeout": 8}


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    # Áp dụng cho mọi SQLite Engine (kể cả Engine tạo trong pytest)
    module_name = type(dbapi_connection).__module__
    if "sqlite" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.close()


engine = create_engine(DATABASE_URL, **_engine_kwargs)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all Code-First SQLAlchemy ORM models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transaction_scope(db: Session, immediate: bool = False) -> Generator[Session, None, None]:
    """
    Explicit Transaction manager cho tầng Service/DAL:
    - Commit toàn bộ khi thành công, rollback toàn bộ nếu có bất kỳ exception nào.
    - Khi `immediate=True` trên SQLite: phát lệnh `BEGIN IMMEDIATE` để khóa ghi ngay từ bước
      kiểm tra lịch trống (chống 2 request song song cùng lọt qua tạo đơn trùng khung giờ).
    - Trên PostgreSQL (Supabase), kết hợp với `SELECT ... FOR UPDATE` trong DAL để khóa dòng xe.
    """
    try:
        bind = db.get_bind()
        if immediate and bind is not None and bind.dialect.name == "sqlite":
            if db.in_transaction() and not db.new and not db.dirty and not db.deleted:
                db.rollback()
            conn = db.connection()
            raw_dbapi = getattr(conn.connection, "dbapi_connection", None)
            if raw_dbapi is not None and not raw_dbapi.in_transaction:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
