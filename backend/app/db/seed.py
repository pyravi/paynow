"""Idempotent development seed. Refuses to run in production.

python -m app.db.seed
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import RequestContext
from app.db.session import SessionLocal
from app.modules.identity import repository as identity_repo
from app.modules.identity import service as identity
from app.modules.identity.models import Permission, Role
from app.modules.merchants import service as merchants
from app.modules.merchants.schemas import MerchantCreate, OwnerIn, ProfileIn, StatusChange

PERMISSIONS = {
    "merchants:read": "View merchants",
    "merchants:create": "Register merchants",
    "merchants:update": "Edit merchant details",
    "merchants:status": "Activate, suspend or close merchants (checker action)",
    "audit:read": "View audit logs",
    "profile:read_own": "View own merchant profile",
    "profile:update_own": "Edit own merchant profile",
}

ROLES: dict[str, tuple[str, str, list[str]]] = {
    "SUPER_ADMIN": ("Super Admin", "ADMIN", list(PERMISSIONS)[:5]),
    "OPS_MAKER": ("Operations Maker", "ADMIN", ["merchants:read", "merchants:create", "merchants:update"]),
    "OPS_CHECKER": ("Operations Checker", "ADMIN", ["merchants:read", "merchants:status", "audit:read"]),
    "MERCHANT_OWNER": ("Merchant Owner", "MERCHANT", ["profile:read_own", "profile:update_own"]),
    "MERCHANT_STAFF": ("Merchant Staff", "MERCHANT", ["profile:read_own"]),
}

SYSTEM_CTX = RequestContext(request_id="seed")


def seed_rbac(db: Session) -> None:
    perms = {p.code: p for p in db.scalars(select(Permission)).all()}
    for code, description in PERMISSIONS.items():
        if code not in perms:
            perms[code] = Permission(code=code, description=description)
            db.add(perms[code])
    roles = {r.code: r for r in db.scalars(select(Role)).all()}
    for code, (name, user_type, codes) in ROLES.items():
        role = roles.get(code) or Role(code=code, name=name, user_type=user_type)
        role.permissions = [perms[c] for c in codes]
        db.add(role)
    db.flush()


def ensure_user(db: Session, *, email: str, full_name: str, password: str, role: str):  # type: ignore[no-untyped-def]
    user = identity_repo.get_user_by_email(db, email)
    if user is None:
        user = identity.create_user(
            db,
            email=email,
            full_name=full_name,
            mobile=None,
            password=password,
            user_type="ADMIN",
            role_codes=[role],
        )
    return user


def main() -> None:
    settings = get_settings()
    if settings.is_production:
        raise SystemExit("Refusing to seed data in production.")
    pwd = settings.seed_admin_password
    with SessionLocal() as db:
        seed_rbac(db)
        admin = ensure_user(
            db, email="admin@bbps.example.com", full_name="Dev Super Admin", password=pwd, role="SUPER_ADMIN"
        )
        ensure_user(db, email="maker@bbps.example.com", full_name="Dev Ops Maker", password=pwd, role="OPS_MAKER")
        ensure_user(db, email="checker@bbps.example.com", full_name="Dev Ops Checker", password=pwd, role="OPS_CHECKER")
        db.commit()

        demo = [
            (
                "Sharma Telecom Pvt Ltd",
                "Sharma Recharge Point",
                "9876500001",
                "owner1@demo-merchant.example.com",
                "Anita Sharma",
                "Delhi",
                "110005",
                True,
            ),
            (
                "Gupta Digital Services",
                "Gupta CSC",
                "9876500002",
                "owner2@demo-merchant.example.com",
                "Rahul Gupta",
                "Jaipur",
                "302001",
                True,
            ),
            (
                "Verma Utilities LLP",
                None,
                "9876500003",
                "owner3@demo-merchant.example.com",
                "Neha Verma",
                "Lucknow",
                "226001",
                False,
            ),
        ]
        for legal, trade, mobile, email, owner, city, pin, activate in demo:
            if identity_repo.get_user_by_email(db, email):
                continue
            m = merchants.create_merchant(
                db,
                actor=admin,
                ctx=SYSTEM_CTX,
                data=MerchantCreate(
                    legal_name=legal,
                    trade_name=trade,
                    email=email.replace("owner", "contact"),
                    mobile=mobile,
                    profile=ProfileIn(contact_person=owner, city=city, pincode=pin),
                    owner=OwnerIn(full_name=owner, email=email, password=pwd),
                ),
            )
            if activate:
                merchants.change_status(
                    db, actor=admin, merchant_id=m.id, data=StatusChange(status="ACTIVE"), ctx=SYSTEM_CTX
                )
    print("Seed complete. Dev logins (password from SEED_ADMIN_PASSWORD):")
    print(
        "  admin@bbps.example.com, maker@bbps.example.com, checker@bbps.example.com, owner1@demo-merchant.example.com"
    )


if __name__ == "__main__":
    main()
