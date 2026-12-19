import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import merchant_payload


def test_admin_actions_are_audited_with_before_and_after(make_client, staff):
    maker, checker = make_client(staff["maker"]), make_client(staff["checker"])
    m = maker.post("/api/v1/admin/merchants", json=merchant_payload()).json()
    maker.patch(f"/api/v1/admin/merchants/{m['id']}", json={"trade_name": "Renamed Shop"})
    checker.post(f"/api/v1/admin/merchants/{m['id']}/status", json={"status": "ACTIVE"})

    logs = checker.get("/api/v1/admin/audit-logs", params={"merchant_id": m["id"]}).json()
    actions = [i["action"] for i in logs["items"]]
    assert actions == ["merchant.status_changed", "merchant.updated", "merchant.created"]
    updated = next(i for i in logs["items"] if i["action"] == "merchant.updated")
    assert updated["before"]["trade_name"] == "Test Shop 1" and updated["after"]["trade_name"] == "Renamed Shop"
    assert updated["actor_user_id"] and updated["request_id"]


def test_login_events_are_audited_without_secrets(make_client, staff):
    c = make_client()
    c.post("/api/v1/auth/login", json={"email": staff["admin"], "password": "bad-password-1"})
    c.post("/api/v1/auth/login", json={"email": staff["admin"], "password": "Test-Password-123!"})
    logs = c.get("/api/v1/admin/audit-logs").json()["items"]
    assert {"auth.login", "auth.login_failed"} <= {i["action"] for i in logs}
    assert "Test-Password-123!" not in str(logs) and "bad-password-1" not in str(logs)


def test_audit_log_is_append_only_at_database_level(make_client, staff, db):
    make_client(staff["maker"]).post("/api/v1/admin/merchants", json=merchant_payload())
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE audit_logs SET action = 'tampered'"))
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text("DELETE FROM audit_logs"))
    db.rollback()
