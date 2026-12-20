import uuid
from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.api.deps import CtxDep, DbDep, Principal, require_permissions
from app.core.errors import NotFound
from app.modules.reconciliation import service
from app.modules.reconciliation.models import ReconciliationRun
from app.modules.reconciliation.schemas import (
    ReconciliationLinePage,
    ReconciliationRunOut,
    ReconciliationRunPage,
)

router = APIRouter(tags=["reconciliation"])

CanRead: TypeAlias = Annotated[Principal, Depends(require_permissions("reconciliation:read"))]  # noqa: UP040
CanImport: TypeAlias = Annotated[Principal, Depends(require_permissions("reconciliation:import"))]  # noqa: UP040


@router.post("/admin/reconciliation/imports", response_model=ReconciliationRunOut, status_code=201)
async def import_provider_statement(
    principal: CanImport,
    db: DbDep,
    ctx: CtxDep,
    file: Annotated[UploadFile, File()],
) -> ReconciliationRunOut:
    content = await file.read(service.MAX_FILE_BYTES + 1)
    return service.import_statement(
        db,
        actor=principal.user,
        filename=file.filename or "provider-statement.csv",
        content=content,
        ctx=ctx,
    )


@router.get("/admin/reconciliation/runs", response_model=ReconciliationRunPage)
def list_runs(
    _: CanRead,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ReconciliationRunPage:
    items, total = service.list_runs(db, page=page, page_size=page_size)
    return ReconciliationRunPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/admin/reconciliation/runs/{run_id}/lines", response_model=ReconciliationLinePage)
def list_lines(
    run_id: uuid.UUID,
    _: CanRead,
    db: DbDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
) -> ReconciliationLinePage:
    if db.get(ReconciliationRun, run_id) is None:
        raise NotFound("Reconciliation run not found")
    items, total = service.list_lines(db, run_id=run_id, page=page, page_size=page_size)
    return ReconciliationLinePage(items=items, total=total, page=page, page_size=page_size)
