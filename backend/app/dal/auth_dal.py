from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.dal.base_dal import BaseDAL
from app.models.entities import Customer, DriverProfile, RentalContract, Review, UserAccount, Vehicle
from app.models.enums import ContractStatus

CONFIRMED_AND_BEYOND_FOR_KYC = (
    ContractStatus.CONFIRMED,
    ContractStatus.PENDING_HANDOVER,
    ContractStatus.NEGOTIATING_CANCEL,
    ContractStatus.ACTIVE,
    ContractStatus.COMPLETED,
)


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

    def get_account_by_customer_id(self, customer_id: int) -> Optional[UserAccount]:
        stmt = select(UserAccount).where(UserAccount.customer_id == customer_id).limit(1)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_account_by_driver_id(self, driver_id: int) -> Optional[UserAccount]:
        stmt = select(UserAccount).where(UserAccount.driver_id == driver_id).limit(1)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_customers_with_accounts(
        self,
    ) -> List[tuple[Customer, Optional[int], Optional[str], Optional[str]]]:
        stmt = (
            select(Customer, UserAccount.id, UserAccount.username, UserAccount.avatar_url)
            .outerjoin(UserAccount, UserAccount.customer_id == Customer.id)
            .order_by(Customer.id.desc())
        )
        return list(self.db.execute(stmt).all())

    def list_drivers_with_accounts(
        self,
    ) -> List[tuple[DriverProfile, Optional[int], Optional[str], Optional[str]]]:
        stmt = (
            select(DriverProfile, UserAccount.id, UserAccount.username, UserAccount.avatar_url)
            .outerjoin(UserAccount, UserAccount.driver_id == DriverProfile.id)
            .order_by(DriverProfile.id.desc())
        )
        return list(self.db.execute(stmt).all())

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

    def sync_avatar_across_records(self, user: UserAccount, avatar_url: Optional[str]) -> None:
        """
        Đồng bộ ảnh đại diện xuyên suốt:
        - user_accounts.avatar_url
        - customers.avatar_url (nếu là khách hàng)
        - driver_profiles.avatar_url (nếu là tài xế / chủ xe)
        - reviews.author_avatar_url (mọi nhận xét cũ của tài khoản này)
        """
        clean_avatar = avatar_url.strip() if avatar_url and avatar_url.strip() else None
        user.avatar_url = clean_avatar
        self.db.add(user)

        if user.customer_id:
            cust = self.get_customer_by_id(user.customer_id)
            if cust:
                cust.avatar_url = clean_avatar
                self.db.add(cust)

        if user.driver_id:
            drv = self.get_driver_by_id(user.driver_id)
            if drv:
                drv.avatar_url = clean_avatar
                self.db.add(drv)

        if user.username:
            self.db.execute(
                update(Review)
                .where(Review.author_username == user.username)
                .values(author_avatar_url=clean_avatar)
            )
        self.db.flush()

    def driver_has_confirmed_contract_with_customer(self, driver_id: int, customer_id: int) -> bool:
        """
        Kiểm tra xem chủ xe (driver_id) có sở hữu xe trong ít nhất 1 hợp đồng
        với khách hàng (customer_id) ở trạng thái >= CONFIRMED hay không.
        """
        stmt = (
            select(RentalContract.id)
            .join(Vehicle, Vehicle.id == RentalContract.vehicle_id)
            .where(
                Vehicle.driver_id == driver_id,
                RentalContract.customer_id == customer_id,
                RentalContract.status.in_(CONFIRMED_AND_BEYOND_FOR_KYC),
            )
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none() is not None
