from datetime import date
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import DbDep, Principal, require_permissions
from app.modules.reports import service
from app.modules.reports.schemas import OperationsReport

router = APIRouter(prefix="/admin/reports", tags=["operational-reports"])

CanReadReports: TypeAlias = Annotated[Principal, Depends(require_permissions("reports:read"))]  # noqa: UP040


@router.get("/operations", response_model=OperationsReport)
def operational_report(
    _: CanReadReports,
    db: DbDep,
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
) -> OperationsReport:
    return service.operations_report(db, start_date=start_date, end_date=end_date)


@router.get("/operations/export")
def export_operational_report(
    _: CanReadReports,
    db: DbDep,
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
) -> Response:
    report = service.operations_report(db, start_date=start_date, end_date=end_date)
    filename = f"operations-{start_date.isoformat()}-{end_date.isoformat()}.csv"
    return Response(
        content=service.operations_report_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
