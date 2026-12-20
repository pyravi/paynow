import csv
import io
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.modules.bbps.models import BbpsPayment
from app.modules.disputes.models import Dispute, RefundRequest
from app.modules.reconciliation.models import ReconciliationRun
from app.modules.reports.schemas import (
    OperationsReport,
    PaymentReport,
    ReconciliationReport,
    WorkflowReport,
)
from app.modules.settlements.models import ProviderSettlement


def _period(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    if end_date < start_date:
        raise Conflict("End date must be on or after start date")
    if end_date > datetime.now(UTC).date():
        raise Conflict("End date cannot be in the future")
    if (end_date - start_date).days > 365:
        raise Conflict("Report date range cannot exceed 366 days")
    start = datetime.combine(start_date, time.min, tzinfo=UTC)
    end = datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC)
    return start, end


def _workflow_summary(
    db: Session,
    *,
    model: type[RefundRequest] | type[Dispute] | type[ProviderSettlement],
    start: datetime,
    end: datetime,
) -> WorkflowReport:
    if model is RefundRequest:
        stmt = (
            select(
                RefundRequest.status,
                func.count(),
                func.coalesce(func.sum(BbpsPayment.amount_paise), 0),
            )
            .join(BbpsPayment, BbpsPayment.id == RefundRequest.payment_id)
            .where(RefundRequest.created_at >= start, RefundRequest.created_at < end)
            .group_by(RefundRequest.status)
        )
    elif model is Dispute:
        stmt = (
            select(Dispute.status, func.count(), func.coalesce(func.sum(BbpsPayment.amount_paise), 0))
            .join(BbpsPayment, BbpsPayment.id == Dispute.payment_id)
            .where(Dispute.created_at >= start, Dispute.created_at < end)
            .group_by(Dispute.status)
        )
    else:
        stmt = (
            select(
                ProviderSettlement.status,
                func.count(),
                func.coalesce(func.sum(ProviderSettlement.amount_paise), 0),
            )
            .where(ProviderSettlement.created_at >= start, ProviderSettlement.created_at < end)
            .group_by(ProviderSettlement.status)
        )
    rows = db.execute(stmt).all()
    return WorkflowReport(
        total=sum(count for _, count, _ in rows),
        by_status={status: count for status, count, _ in rows},
        amount_paise=sum(amount for _, _, amount in rows),
    )


def operations_report(db: Session, *, start_date: date, end_date: date) -> OperationsReport:
    start, end = _period(start_date, end_date)
    payment_rows = db.execute(
        select(
            BbpsPayment.status,
            func.count(),
            func.coalesce(func.sum(BbpsPayment.amount_paise), 0),
            func.coalesce(
                func.sum(
                    case(
                        (BbpsPayment.status.in_(("SUCCEEDED", "REFUND_PENDING")), BbpsPayment.commission_paise),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .where(BbpsPayment.created_at >= start, BbpsPayment.created_at < end)
        .group_by(BbpsPayment.status)
    ).all()
    reconciliation = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(ReconciliationRun.line_count), 0),
            func.coalesce(func.sum(ReconciliationRun.exception_count), 0),
        ).where(ReconciliationRun.created_at >= start, ReconciliationRun.created_at < end)
    ).one()
    return OperationsReport(
        start_date=start_date,
        end_date=end_date,
        payments=PaymentReport(
            total=sum(count for _, count, _, _ in payment_rows),
            by_status={status: count for status, count, _, _ in payment_rows},
            gross_amount_paise=sum(amount for _, _, amount, _ in payment_rows),
            succeeded_amount_paise=sum(amount for status, _, amount, _ in payment_rows if status == "SUCCEEDED"),
            net_commission_paise=sum(commission for _, _, _, commission in payment_rows),
        ),
        refunds=_workflow_summary(db, model=RefundRequest, start=start, end=end),
        disputes=_workflow_summary(db, model=Dispute, start=start, end=end),
        settlements=_workflow_summary(db, model=ProviderSettlement, start=start, end=end),
        reconciliation=ReconciliationReport(
            total_runs=reconciliation[0],
            total_lines=reconciliation[1],
            total_exceptions=reconciliation[2],
        ),
    )


def operations_report_csv(report: OperationsReport) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("metric", "value"))
    writer.writerow(("start_date", report.start_date.isoformat()))
    writer.writerow(("end_date", report.end_date.isoformat()))
    writer.writerow(("payments.total", report.payments.total))
    for status, count in sorted(report.payments.by_status.items()):
        writer.writerow((f"payments.{status.lower()}", count))
    writer.writerow(("payments.gross_amount_paise", report.payments.gross_amount_paise))
    writer.writerow(("payments.succeeded_amount_paise", report.payments.succeeded_amount_paise))
    writer.writerow(("payments.net_commission_paise", report.payments.net_commission_paise))
    for label, workflow in (
        ("refunds", report.refunds),
        ("disputes", report.disputes),
        ("settlements", report.settlements),
    ):
        writer.writerow((f"{label}.total", workflow.total))
        writer.writerow((f"{label}.amount_paise", workflow.amount_paise))
        for status, count in sorted(workflow.by_status.items()):
            writer.writerow((f"{label}.{status.lower()}", count))
    writer.writerow(("reconciliation.total_runs", report.reconciliation.total_runs))
    writer.writerow(("reconciliation.total_lines", report.reconciliation.total_lines))
    writer.writerow(("reconciliation.total_exceptions", report.reconciliation.total_exceptions))
    return buffer.getvalue()
