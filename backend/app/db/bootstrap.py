"""Reference data every environment needs (roles, permissions, system ledger accounts). Safe in production.

    python -m app.db.bootstrap

Idempotent. Unlike app.db.seed it creates no users and no demo data.
"""

from app.db.seed import seed_rbac
from app.db.session import SessionLocal
from app.modules.ledger.service import ensure_system_accounts


def main() -> None:
    with SessionLocal() as db:
        seed_rbac(db)
        ensure_system_accounts(db)
        db.commit()
    print("Reference data is in place (roles, permissions, system ledger accounts).")


if __name__ == "__main__":
    main()
