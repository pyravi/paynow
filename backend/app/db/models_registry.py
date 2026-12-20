"""Import every model module so Alembic and metadata see all tables."""

from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.ledger import models as ledger_models  # noqa: F401
from app.modules.merchants import models as merchant_models  # noqa: F401
