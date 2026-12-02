from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dal.base_dal import BaseDAL
from app.models.entities import LicenseClassRule

DEFAULT_LICENSE_CLASS_RULES = [
    (
        "CAR_UP_TO_8_PAX",
        2,
        9,
        "B",
        20,
        True,
        "Ô tô chở người đến 08 chỗ (không kể chỗ người lái, tổng ≤ 9 chỗ): tối thiểu hạng B (chấp nhận B số tự động nếu xe số tự động)",
    ),
    (
        "PASSENGER_9_TO_16_PAX",
        10,
        17,
        "D1",
        50,
        False,
        "Ô tô chở người trên 08 chỗ đến 16 chỗ (không kể chỗ người lái): tối thiểu hạng D1",
    ),
    (
        "PASSENGER_17_TO_29_PAX",
        18,
        30,
        "D2",
        60,
        False,
        "Ô tô chở người trên 16 chỗ đến 29 chỗ (không kể chỗ người lái): tối thiểu hạng D2",
    ),
    (
        "PASSENGER_OVER_29_PAX",
        31,
        60,
        "D",
        70,
        False,
        "Ô tô chở người trên 29 chỗ (không kể chỗ người lái): tối thiểu hạng D",
    ),
]


class LicenseRuleDAL(BaseDAL[LicenseClassRule]):
    """Data Access Layer cho bảng quy tắc hạng GPLX theo Luật TTATGTĐB 2024 (`license_class_rules`)."""

    def __init__(self, db: Session):
        super().__init__(LicenseClassRule, db)

    def list_all_ordered(self) -> List[LicenseClassRule]:
        stmt = select(LicenseClassRule).order_by(LicenseClassRule.min_seats.asc())
        return list(self.db.execute(stmt).scalars().all())

    def find_rule_for_seats(self, seats: int) -> Optional[LicenseClassRule]:
        stmt = (
            select(LicenseClassRule)
            .where(
                LicenseClassRule.min_seats <= seats,
                LicenseClassRule.max_seats >= seats,
            )
            .order_by(LicenseClassRule.min_rank_order.asc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def ensure_default_rules(self) -> None:
        existing = set(self.db.execute(select(LicenseClassRule.code)).scalars().all())
        for code, min_s, max_s, min_cls, rank_ord, allow_auto, desc in DEFAULT_LICENSE_CLASS_RULES:
            if code not in existing:
                self.db.add(
                    LicenseClassRule(
                        code=code,
                        min_seats=min_s,
                        max_seats=max_s,
                        min_license_class=min_cls,
                        min_rank_order=rank_ord,
                        allow_auto_restricted_for_automatic_car=allow_auto,
                        description=desc,
                    )
                )
        self.db.flush()
