"""Import every model module so Alembic and metadata see all tables."""

from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.bbps import models as bbps_models  # noqa: F401
from app.modules.commissions import models as commission_models  # noqa: F401
from app.modules.disputes import models as dispute_models  # noqa: F401
from app.modules.funding import models as funding_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.kyc import models as kyc_models  # noqa: F401
from app.modules.ledger import models as ledger_models  # noqa: F401
from app.modules.merchants import models as merchant_models  # noqa: F401
from app.modules.payouts import models as payout_models  # noqa: F401
from app.modules.reconciliation import models as reconciliation_models  # noqa: F401
from app.modules.settlements import models as settlement_models  # noqa: F401
