from datetime import date

from pydantic import BaseModel


class PaymentReport(BaseModel):
    total: int
    by_status: dict[str, int]
    gross_amount_paise: int
    succeeded_amount_paise: int
    net_commission_paise: int


class WorkflowReport(BaseModel):
    total: int
    by_status: dict[str, int]
    amount_paise: int


class ReconciliationReport(BaseModel):
    total_runs: int
    total_lines: int
    total_exceptions: int


class OperationsReport(BaseModel):
    start_date: date
    end_date: date
    payments: PaymentReport
    refunds: WorkflowReport
    disputes: WorkflowReport
    settlements: WorkflowReport
    reconciliation: ReconciliationReport
