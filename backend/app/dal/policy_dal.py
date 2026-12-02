from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import DEFAULT_POLICY_CONFIGS
from app.dal.base_dal import BaseDAL
from app.models.entities import PolicyConfig, PromoCode


class PolicyDAL(BaseDAL[PolicyConfig]):
    """Data Access Layer cho bảng cấu hình chính sách động (`policy_configs`)."""

    def __init__(self, db: Session):
        super().__init__(PolicyConfig, db)

    def list_all_ordered(self) -> List[PolicyConfig]:
        stmt = select(PolicyConfig).order_by(PolicyConfig.key.asc())
        return list(self.db.execute(stmt).scalars().all())

    def get_by_key(self, key: str) -> Optional[PolicyConfig]:
        stmt = select(PolicyConfig).where(PolicyConfig.key == key)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_policy_map(self) -> Dict[str, float]:
        """Đọc tất cả thông số chính sách từ DB, fallback về cấu hình mặc định nếu chưa được seed."""
        policy_map: Dict[str, float] = {
            key: val for key, (val, _) in DEFAULT_POLICY_CONFIGS.items()
        }
        rows = self.db.execute(select(PolicyConfig)).scalars().all()
        for row in rows:
            policy_map[row.key] = float(row.value_float)
        return policy_map

    def get_float(self, key: str) -> float:
        row = self.get_by_key(key)
        if row is not None:
            return float(row.value_float)
        default_entry = DEFAULT_POLICY_CONFIGS.get(key)
        return float(default_entry[0]) if default_entry else 0.0

    def upsert_policy(
        self, key: str, value_float: float, description: Optional[str] = None
    ) -> PolicyConfig:
        row = self.get_by_key(key)
        if row:
            row.value_float = value_float
            if description is not None:
                row.description = description
            row.updated_at = datetime.now()
            return self.update(row)
        default_desc = DEFAULT_POLICY_CONFIGS.get(key, (0.0, ""))[1]
        entity = PolicyConfig(
            key=key,
            value_float=value_float,
            description=description if description is not None else default_desc,
            updated_at=datetime.now(),
        )
        return self.create(entity)

    def ensure_default_policies(self) -> None:
        existing_keys = set(
            self.db.execute(select(PolicyConfig.key)).scalars().all()
        )
        for key, (val, desc) in DEFAULT_POLICY_CONFIGS.items():
            if key not in existing_keys:
                self.db.add(
                    PolicyConfig(
                        key=key,
                        value_float=val,
                        description=desc,
                        updated_at=datetime.now(),
                    )
                )
        self.db.flush()


class PromoDAL(BaseDAL[PromoCode]):
    """Data Access Layer cho bảng mã khuyến mãi (`promo_codes`)."""

    def __init__(self, db: Session):
        super().__init__(PromoCode, db)

    def list_active(self) -> List[PromoCode]:
        stmt = (
            select(PromoCode)
            .where(PromoCode.is_active.is_(True))
            .order_by(PromoCode.code.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_by_code(self, code: str, for_update: bool = False) -> Optional[PromoCode]:
        clean = code.strip().upper()
        stmt = select(PromoCode).where(PromoCode.code == clean)
        bind = self.db.get_bind()
        if for_update and bind is not None and bind.dialect.name != "sqlite":
            stmt = stmt.with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def increment_usage(self, promo: PromoCode) -> PromoCode:
        promo.used_count = (promo.used_count or 0) + 1
        return self.update(promo)

    def ensure_sample_promos(self) -> None:
        existing = set(self.db.execute(select(PromoCode.code)).scalars().all())
        samples = [
            PromoCode(
                code="CHITUONG10",
                description="Giảm 10% tối đa 300.000đ cho mọi chuyến xe tại Bãi Xe Chí Tường",
                discount_type="PERCENT",
                discount_percent=10.0,
                discount_amount_fixed=0.0,
                max_discount_amount=300000.0,
                min_order_value=500000.0,
                usage_limit=500,
                used_count=0,
                is_active=True,
            ),
            PromoCode(
                code="MIOTO10",
                description="Ưu đãi 10% tối đa 300.000đ cho khách hàng thân thiết",
                discount_type="PERCENT",
                discount_percent=10.0,
                discount_amount_fixed=0.0,
                max_discount_amount=300000.0,
                min_order_value=500000.0,
                usage_limit=500,
                used_count=0,
                is_active=True,
            ),
            PromoCode(
                code="VIP20",
                description="Giảm 20% tối đa 800.000đ cho đơn từ 2.000.000đ",
                discount_type="PERCENT",
                discount_percent=20.0,
                discount_amount_fixed=0.0,
                max_discount_amount=800000.0,
                min_order_value=2000000.0,
                usage_limit=200,
                used_count=0,
                is_active=True,
            ),
            PromoCode(
                code="GIAM150K",
                description="Giảm trực tiếp 150.000đ cho đơn từ 1.000.000đ",
                discount_type="FIXED",
                discount_percent=0.0,
                discount_amount_fixed=150000.0,
                max_discount_amount=150000.0,
                min_order_value=1000000.0,
                usage_limit=300,
                used_count=0,
                is_active=True,
            ),
        ]
        for s in samples:
            if s.code not in existing:
                self.db.add(s)
        self.db.flush()
