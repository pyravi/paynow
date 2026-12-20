import hashlib
import hmac
import uuid
from dataclasses import dataclass
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.modules.bbps.models import ProviderRuntimeConfig

PaymentState = Literal["SUCCESS", "FAILED", "PENDING", "UNKNOWN"]


@dataclass(frozen=True)
class Biller:
    code: str
    name: str
    category: str
    customer_reference_label: str


@dataclass(frozen=True)
class BillDetails:
    bill_reference: str
    amount_paise: int
    summary: str


@dataclass(frozen=True)
class ProviderResult:
    status: PaymentState
    provider_reference: str | None


class ProviderTimeout(Exception):
    """The provider outcome is uncertain; the payment must remain reserved for inquiry."""


class BbpsProvider(Protocol):
    def categories(self) -> list[str]: ...

    def billers(self, category: str | None = None) -> list[Biller]: ...

    def fetch_bill(self, biller_code: str, customer_reference: str) -> BillDetails: ...

    def pay(
        self,
        payment_id: uuid.UUID,
        biller_code: str,
        customer_reference: str,
        bill_reference: str,
        amount_paise: int,
    ) -> ProviderResult: ...

    def inquire(self, payment_id: uuid.UUID, provider_reference: str | None) -> ProviderResult: ...

    def refund(self, payment_id: uuid.UUID, provider_reference: str | None) -> ProviderResult: ...

    def inquire_refund(self, payment_id: uuid.UUID, provider_reference: str | None) -> ProviderResult: ...

    def verify_webhook(self, payload: bytes, signature: str) -> bool: ...


class MockBbpsProvider:
    """Local-only provider fixture. Production provider endpoints are intentionally not invented."""

    _billers = (
        Biller("MOCK-ELECTRICITY", "Mock Electricity Board", "Electricity", "Consumer number"),
        Biller("MOCK-WATER", "Mock Water Utility", "Water", "Account number"),
        Biller("MOCK-MOBILE", "Mock Mobile Recharge", "Mobile", "Mobile number"),
    )

    def __init__(self) -> None:
        self._payments: dict[uuid.UUID, ProviderResult] = {}
        self._refunds: dict[uuid.UUID, ProviderResult] = {}

    def categories(self) -> list[str]:
        return sorted({biller.category for biller in self._billers})

    def billers(self, category: str | None = None) -> list[Biller]:
        if category is None:
            return list(self._billers)
        return [biller for biller in self._billers if biller.category.casefold() == category.casefold()]

    def fetch_bill(self, biller_code: str, customer_reference: str) -> BillDetails:
        if biller_code not in {biller.code for biller in self._billers}:
            raise NotFound("Biller not found")
        if len(customer_reference.strip()) < 4 or len(customer_reference) > 100:
            raise Conflict("Customer reference must be between 4 and 100 characters")
        digest = hashlib.sha256(f"{biller_code}:{customer_reference.strip()}".encode()).hexdigest()[:16].upper()
        return BillDetails(
            bill_reference=f"MOCK-BILL-{digest}",
            amount_paise=124_000,
            summary="Mock bill due",
        )

    def pay(
        self,
        payment_id: uuid.UUID,
        biller_code: str,
        customer_reference: str,
        bill_reference: str,
        amount_paise: int,
    ) -> ProviderResult:
        del biller_code, customer_reference, bill_reference, amount_paise
        result = self._payments.get(payment_id)
        if result is None:
            result = ProviderResult("SUCCESS", f"MOCK-PAY-{payment_id.hex[:20].upper()}")
            self._payments[payment_id] = result
        return result

    def inquire(self, payment_id: uuid.UUID, provider_reference: str | None) -> ProviderResult:
        del provider_reference
        return self._payments.get(payment_id, ProviderResult("UNKNOWN", None))

    def refund(self, payment_id: uuid.UUID, provider_reference: str | None) -> ProviderResult:
        del provider_reference
        result = self._refunds.get(payment_id)
        if result is None:
            result = ProviderResult("SUCCESS", f"MOCK-REFUND-{payment_id.hex[:18].upper()}")
            self._refunds[payment_id] = result
        return result

    def inquire_refund(self, payment_id: uuid.UUID, provider_reference: str | None) -> ProviderResult:
        del provider_reference
        return self._refunds.get(payment_id, ProviderResult("UNKNOWN", None))

    def verify_webhook(self, payload: bytes, signature: str) -> bool:
        expected = hmac.new(get_settings().app_secret_key.encode(), payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature)


_mock_provider = MockBbpsProvider()


def get_provider(db: Session | None = None) -> BbpsProvider:
    settings = get_settings()
    config = db.scalar(select(ProviderRuntimeConfig).where(ProviderRuntimeConfig.id == 1)) if db is not None else None
    mode = config.provider_mode if config is not None else settings.bbps_provider
    if mode == "disabled":
        raise Conflict("BBPS is disabled until a provider is selected and integrated")
    if settings.is_production:
        raise Conflict("The mock BBPS provider cannot be used in production")
    return _mock_provider


def mock_webhook_signature(payload: bytes) -> str:
    """Test/development helper for signing mock provider callbacks."""
    return hmac.new(get_settings().app_secret_key.encode(), payload, hashlib.sha256).hexdigest()
