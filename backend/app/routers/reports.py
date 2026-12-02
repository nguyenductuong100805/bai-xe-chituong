from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import Principal, require_roles
from app.dal.report_dal import ReportDAL
from app.schemas.schemas import DashboardSummary, OwnerRevenueReportOut
from app.services.rental_service import RentalService

router = APIRouter(prefix="/api/reports", tags=["Revenue & Admin Reports"])


@router.get("/owner-revenue", response_model=OwnerRevenueReportOut)
def get_owner_revenue_report(
    driver_id: Optional[int] = Query(default=None),
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    principal: Principal = Depends(require_roles("DRIVER", "ADMIN")),
    db: Session = Depends(get_db),
):
    if start_date and end_date and end_date < start_date:
        raise HTTPException(
            status_code=400,
            detail="Ngày kết thúc kỳ báo cáo phải lớn hơn hoặc bằng ngày bắt đầu.",
        )

    if principal.role == "DRIVER":
        if driver_id is not None and driver_id != principal.driver_id:
            raise HTTPException(
                status_code=403,
                detail="Bạn chỉ được phép xem báo cáo doanh thu của chính tài khoản chủ xe của mình.",
            )
        target_driver_id = principal.driver_id
    else:
        target_driver_id = driver_id

    if not target_driver_id:
        raise HTTPException(
            status_code=400,
            detail="Không xác định được hồ sơ chủ xe cần thống kê doanh thu.",
        )

    RentalService(db).expire_overdue_contracts()
    return ReportDAL(db).get_owner_revenue_report(
        driver_id=target_driver_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/admin-dashboard", response_model=DashboardSummary)
def get_admin_dashboard_report(
    principal: Principal = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    RentalService(db).expire_overdue_contracts()
    return ReportDAL(db).get_admin_dashboard_summary()
