from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dal.base_dal import BaseDAL
from app.models.entities import Customer, DriverProfile, UserAccount


class AuthDAL(BaseDAL[UserAccount]):
    """Data Access Layer cho UserAccount, Customer và DriverProfile (không truy vấn trực tiếp ở Router)."""

    def __init__(self, db: Session):
        super().__init__(UserAccount, db)

    def get_by_username(self, username: str) -> Optional[UserAccount]:
        stmt = select(UserAccount).where(UserAccount.username == username.strip())
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_username_and_role(self, username: str, role: str) -> Optional[UserAccount]:
        stmt = select(UserAccount).where(
            UserAccount.username == username.strip(),
            UserAccount.role == role.upper(),
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_customer_by_id(self, customer_id: int) -> Optional[Customer]:
        stmt = select(Customer).where(Customer.id == customer_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_customer_by_phone(self, phone: str) -> Optional[Customer]:
        stmt = select(Customer).where(Customer.phone == phone.strip())
        return self.db.execute(stmt).scalar_one_or_none()

    def create_customer(self, customer: Customer) -> Customer:
        self.db.add(customer)
        self.db.flush()
        self.db.refresh(customer)
        return customer

    def update_customer(self, customer: Customer) -> Customer:
        self.db.add(customer)
        self.db.flush()
        self.db.refresh(customer)
        return customer

    def list_customers_desc(self) -> List[Customer]:
        stmt = select(Customer).order_by(Customer.id.desc())
        return list(self.db.execute(stmt).scalars().all())

    def get_driver_by_id(self, driver_id: int) -> Optional[DriverProfile]:
        stmt = select(DriverProfile).where(DriverProfile.id == driver_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_driver_by_phone(self, phone: str) -> Optional[DriverProfile]:
        stmt = select(DriverProfile).where(DriverProfile.phone == phone.strip())
        return self.db.execute(stmt).scalar_one_or_none()

    def create_driver(self, driver: DriverProfile) -> DriverProfile:
        self.db.add(driver)
        self.db.flush()
        self.db.refresh(driver)
        return driver

    def update_driver(self, driver: DriverProfile) -> DriverProfile:
        self.db.add(driver)
        self.db.flush()
        self.db.refresh(driver)
        return driver

    def add_driver_penalty_points(self, driver_id: int, points: int) -> Optional[DriverProfile]:
        driver = self.get_driver_by_id(driver_id)
        if driver and points > 0:
            driver.penalty_points = (driver.penalty_points or 0) + points
            self.db.add(driver)
            self.db.flush()
        return driver

    def list_drivers_desc(self) -> List[DriverProfile]:
        stmt = select(DriverProfile).order_by(DriverProfile.id.desc())
        return list(self.db.execute(stmt).scalars().all())
