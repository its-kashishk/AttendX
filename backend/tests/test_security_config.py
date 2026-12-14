import pytest

from app.auth.passwords import MAX_BYTES, hash_password, password_problems, verify_password
from app.core.config import ConfigError, Settings
from conftest import PASSWORD, login


def test_known_default_secret_refused():
    with pytest.raises(ConfigError):
        Settings(_env_file=None, SECRET_KEY="dev-secret-key-change-in-production-min-32-chars-long").validate_secret()


def test_missing_and_short_secret_refused():
    with pytest.raises(ConfigError):
        Settings(_env_file=None, SECRET_KEY="").validate_secret()
    with pytest.raises(ConfigError):
        Settings(_env_file=None, SECRET_KEY="short-but-not-default").validate_secret()


def test_env_file_is_loaded(tmp_path, monkeypatch):
    monkeypatch.delenv("ACCESS_TOKEN_EXPIRE_MINUTES", raising=False)
    env = tmp_path / ".env"
    env.write_text("SECRET_KEY=" + "x" * 40 + "\nACCESS_TOKEN_EXPIRE_MINUTES=33\n")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    s = Settings(_env_file=str(env))
    assert s.ACCESS_TOKEN_EXPIRE_MINUTES == 33 and s.SECRET_KEY == "x" * 40


def test_tests_never_use_application_database():
    from app.core.config import DEFAULT_DB_PATH, get_settings
    from app.database.database import engine
    assert get_settings().sqlite_path != DEFAULT_DB_PATH
    assert str(DEFAULT_DB_PATH) not in str(engine.url)


def test_password_policy_and_bcrypt_limit():
    assert password_problems("short")
    assert password_problems("alllowercase1!")
    assert not password_problems(PASSWORD)
    assert password_problems("Aa1!" + "x" * MAX_BYTES)   # > 72 bytes rejected, never truncated silently
    h = hash_password(PASSWORD)
    assert verify_password(PASSWORD, h) and not verify_password(PASSWORD + "x", h)


def test_unauthenticated_is_401(client):
    assert client.get("/api/students/").status_code == 401
    assert client.get("/api/students/", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_login_response_never_contains_hash(client, world):
    r = client.post("/api/auth/login", json={"email": "admin@college.edu", "password": PASSWORD})
    assert "hashed_password" not in r.text and "$2b$" not in r.text
    users = client.get("/api/users/", headers=world["h"]["admin"]).text
    assert "hashed_password" not in users and "$2b$" not in users


def test_logout_revokes_token(client, world):
    h = login(client, "f1@college.edu")
    assert client.get("/api/auth/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_password_change_invalidates_old_tokens(client, world):
    h = world["h"]["f1"]
    bad = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "weak"}, headers=h)
    assert bad.status_code == 422
    r = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "N3w!Password99"}, headers=h)
    assert r.status_code == 200
    assert client.get("/api/auth/me", headers=h).status_code == 401
    login(client, "f1@college.edu", "N3w!Password99")


def test_deactivated_user_token_rejected(client, world):
    uid = world["users"]["f2"].id
    assert client.post(f"/api/users/{uid}/deactivate", headers=world["h"]["admin"]).status_code == 200
    assert client.get("/api/auth/me", headers=world["h"]["f2"]).status_code == 401
    r = client.post("/api/auth/login", json={"email": "f2@college.edu", "password": PASSWORD})
    assert r.status_code == 403


def test_login_rate_limit(client, world):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"email": "f1@college.edu", "password": "wrong"}).status_code == 401
    r = client.post("/api/auth/login", json={"email": "f1@college.edu", "password": PASSWORD})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_audit_log_has_login_entries_without_secrets(client, world, db):
    from app.models import AuditLog
    client.post("/api/auth/login", json={"email": "f1@college.edu", "password": "wrong-pass"})
    rows = db.query(AuditLog).all()
    actions = {r.action for r in rows}
    assert {"auth.login", "auth.login_failed"} <= actions
    blob = " ".join(f"{r.details} {r.reason}" for r in rows)
    assert "wrong-pass" not in blob and PASSWORD not in blob and "Bearer" not in blob
