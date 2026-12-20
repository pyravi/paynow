import os

# Must be set before the app (and its settings cache) is imported.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://bbps:bbps@localhost:5432/bbps_test"
)
os.environ["APP_ENV"] = "test"
# Captcha and OTP settings are enabled selectively by tests.
os.environ["CAPTCHA_PROVIDER"] = "none"
os.environ["OTP_LOGIN_ENABLED"] = "true"
os.environ["OTP_DEV_ECHO"] = "true"

from collections.abc import Callable, Iterator  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.seed import ensure_user, seed_rbac  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.identity.models import User  # noqa: E402

PASSWORD = "Test-Password-123!"


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> Iterator[None]:
    """Build the schema from migrations (not create_all) so migrations are tested too."""
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    with SessionLocal() as db:
        seed_rbac(db)
        db.commit()
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def _system_accounts() -> Iterator[None]:
    """System ledger accounts are reference data; the per-test cleanup wipes them, so recreate them."""
    from app.modules.ledger.service import ensure_system_accounts

    with SessionLocal() as session:
        ensure_system_accounts(session)
        session.commit()
    yield


@pytest.fixture(autouse=True)
def _clean_data() -> Iterator[None]:
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, audit_logs, ledger_transactions, ledger_accounts RESTART IDENTITY CASCADE"))


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    """Change configuration for one test (restored afterwards), like editing the settings file."""
    from app.core.config import get_settings

    live = get_settings()

    def apply(**changes: object) -> None:
        for key, value in changes.items():
            monkeypatch.setattr(live, key, value)

    return apply


@pytest.fixture
def db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@pytest.fixture
def make_client() -> Callable[..., TestClient]:
    merchant_tokens: dict[str, str] = {}

    def _make(email: str | None = None, password: str = PASSWORD) -> TestClient:
        client = TestClient(app, headers={"X-Requested-With": "bbps-web"})
        if email:
            with SessionLocal() as db:
                user = db.scalar(select(User).where(User.email == email))
                user_type = user.user_type if user else None
                mobile = user.mobile if user else None
            if user_type == "MERCHANT" and mobile:
                token = merchant_tokens.get(email)
                if token is None:
                    issued = client.post("/api/v1/auth/otp/request", json={"mobile": mobile})
                    assert issued.status_code == 200, issued.text
                    challenge = issued.json()
                    assert challenge["dev_otp"], "Tests require development OTP echo"
                    verified = client.post(
                        "/api/v1/auth/otp/verify",
                        json={"challenge_id": challenge["challenge_id"], "code": challenge["dev_otp"]},
                    )
                    assert verified.status_code == 200, verified.text
                    token = client.cookies.get(get_settings().session_cookie_name)
                    assert token
                    merchant_tokens[email] = token
                else:
                    client.cookies.set(get_settings().session_cookie_name, token)
            else:
                response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
                assert response.status_code == 200, response.text
        return client

    return _make


@pytest.fixture
def staff(db: Session) -> dict[str, str]:
    for email, role in [
        ("admin@t.example.com", "SUPER_ADMIN"),
        ("maker@t.example.com", "OPS_MAKER"),
        ("checker@t.example.com", "OPS_CHECKER"),
    ]:
        ensure_user(db, email=email, full_name=role, password=PASSWORD, role=role)
    db.commit()
    return {"admin": "admin@t.example.com", "maker": "maker@t.example.com", "checker": "checker@t.example.com"}


def merchant_payload(n: int = 1, **over: object) -> dict[str, object]:
    body: dict[str, object] = {
        "legal_name": f"Test Merchant {n} Pvt Ltd",
        "trade_name": f"Test Shop {n}",
        "email": f"merchant{n}@m.example.com",
        "mobile": f"98765000{n:02d}",
        "profile": {"contact_person": "Owner Person", "city": "Delhi", "pincode": "110001"},
        "owner": {
            "full_name": "Owner Person",
            "email": f"owner{n}@m.example.com",
            "mobile": f"98765010{n:02d}",
            "password": PASSWORD,
        },
    }
    body.update(over)
    return body
