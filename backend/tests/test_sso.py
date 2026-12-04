"""Exercise the OIDC redirect/token/JWKS flow against a local provider double."""

import base64
import hashlib
import importlib.util
import json
import time
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from joserfc import jwt
from joserfc.jwk import RSAKey
from requests import Response
from requests.exceptions import ConnectionError
from sqlalchemy import inspect, text

from app.extensions import db
from app.models import AuthSource, Role, User
from app.services.employees import create_person_with_employment
from app.services.sso import init_sso

ISSUER = "https://sso.example.test"
BASE_URL = "http://localhost"


@pytest.fixture(scope="module")
def signing_key():
    return RSAKey.generate_key(2048, parameters={"kid": "test-key"})


@pytest.fixture()
def provider(app, seed_company, signing_key, monkeypatch):
    app.config.update(
        SSO_ENABLED=True, LDAP_ENABLED=True, SECRET_KEY="test-session-key",
        ESASSO_ISSUER=ISSUER, ESASSO_CLIENT_ID="bookhr", ESASSO_CLIENT_SECRET="server-only-secret",
        APP_BASE_URL=BASE_URL, SSO_COMPANY_ID=seed_company.id,
    )
    init_sso(app)
    state = {"claims": {}, "profile": {}, "requests": [], "omit_id_token": False}

    def send(session, request, **kwargs):
        state["requests"].append(request)
        assert kwargs["verify"]  # True or an environment-provided CA bundle
        assert kwargs["timeout"] == 10
        path = urlsplit(request.url).path
        if path == "/.well-known/openid-configuration":
            payload = {
                "issuer": ISSUER, "authorization_endpoint": ISSUER + "/authorize",
                "token_endpoint": ISSUER + "/token", "jwks_uri": ISSUER + "/jwks",
                "userinfo_endpoint": ISSUER + "/userinfo",
                "id_token_signing_alg_values_supported": ["RS256"],
            }
        elif path == "/jwks":
            payload = {"keys": [signing_key.as_dict(private=False)]}
        elif path == "/token":
            body = parse_qs(request.body)
            verifier = body["code_verifier"][0]
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            assert challenge == state["authorization"]["code_challenge"][0]
            assert body["redirect_uri"] == [BASE_URL + "/api/auth/sso/callback"]
            assert "client_secret" not in request.url
            now = int(time.time())
            claims = {
                "iss": ISSUER, "sub": "subject-1", "aud": "bookhr", "iat": now,
                "exp": now + 300, "nonce": state["authorization"]["nonce"][0],
                "preferred_username": "ivanov", "name": "Иванов Иван Иванович", "role": ["8_otdel"],
                **state["claims"],
            }
            payload = {"access_token": "private-access-token", "token_type": "Bearer"}
            if not state["omit_id_token"]:
                payload["id_token"] = jwt.encode({"alg": "RS256", "kid": "test-key"}, claims, state.get("key", signing_key))
        elif path == "/userinfo":
            payload = {"sub": "subject-1", "preferred_username": "ivanov", "name": "Иванов Иван Иванович", **state["profile"]}
        else:
            raise AssertionError(f"Unexpected outbound request: {path}")
        response = Response()
        response.status_code = 200
        response.headers["Content-Type"] = "application/json"
        response._content = json.dumps(payload).encode()
        response.request = request
        return response

    monkeypatch.setattr("requests.sessions.Session.send", send)
    return state


def start(client, provider, target=None):
    response = client.get("/api/auth/sso/login", query_string={"next": target} if target else {})
    assert response.status_code == 302
    provider["authorization"] = parse_qs(urlsplit(response.location).query)
    params = provider["authorization"]
    assert params["code_challenge_method"] == ["S256"]
    assert params["response_type"] == ["code"]
    assert params["response_mode"] == ["query"]
    assert params["scope"] == ["openid profile roles"]
    return params["state"][0]


def complete(client, provider, target=None):
    state = start(client, provider, target)
    return client.get("/api/auth/sso/callback?" + urlencode({"code": "auth-code", "state": state}))


def existing_user(app, source="ldap", role="hr", **kwargs):
    with app.app_context():
        db_role = Role(name=role)
        db.session.add(db_role)
        db.session.flush()
        user = User(username="ivanov", full_name="Old Name", role_id=db_role.id, auth_source=source, **kwargs)
        user.set_password("Secret12345")
        db.session.add(user)
        db.session.commit()
        return user.id


def test_sso_disabled(client):
    assert client.get("/api/auth/config").get_json()["data"] == {"sso_enabled": False}
    assert client.get("/api/auth/sso/login").status_code == 404
    assert client.get("/api/auth/sso/callback").status_code == 404


def test_real_oidc_flow_creates_viewer_and_binds_employee(client, app, provider, seed_company):
    with app.app_context():
        _, employment = create_person_with_employment(seed_company.id, "Иванов Иван Иванович", date(2020, 1, 1), "Инженер")
        db.session.commit()
        employment_id = employment.id
    response = complete(client, provider, "/onboarding?q=hello")
    assert response.location == BASE_URL + "/onboarding?q=hello"
    me = client.get("/api/me").get_json()["data"]
    assert me["username"] == "ivanov"
    assert me["role"] == "viewer"
    assert me["csrf_token"]
    with client.session_transaction() as session:
        cookie_data = json.dumps(dict(session))
        for secret in ("private-access-token", "server-only-secret", "auth-code", "subject-1", "code_verifier"):
            assert secret not in cookie_data
    with app.app_context():
        user = User.query.one()
        assert user.sso_subject == "subject-1" and user.sso_issuer == ISSUER
        assert user.auth_source == "sso"
        assert user.employment_id == employment_id
        assert user.password_hash is None
    assert client.get("/api/users").status_code == 403
    assert client.post("/api/logout").status_code == 200
    assert client.get("/api/me").status_code == 401


def test_migration_preserves_role_company_and_binding(client, app, provider, seed_company):
    with app.app_context():
        _, employment = create_person_with_employment(seed_company.id, "Иванов Иван Иванович", date(2020, 1, 1), "Инженер")
        db.session.commit()
        employment_id = employment.id
    uid = existing_user(app, company_id=seed_company.id, employment_id=employment_id)
    assert complete(client, provider).location == BASE_URL + "/"
    with app.app_context():
        user = db.session.get(User, uid)
        assert User.query.count() == 1
        assert user.role_name == "hr" and user.company_id == seed_company.id
        assert user.employment_id == employment_id and user.auth_source == "sso"
    client.post("/api/logout")
    provider["claims"]["preferred_username"] = "renamed-login"
    assert complete(client, provider).location == BASE_URL + "/"
    assert client.get("/api/me").get_json()["data"]["id"] == uid


@pytest.mark.parametrize("claims", [
    {"nonce": "wrong"}, {"nonce": "wrong", "nonce_supported": False},
    {"aud": "other-app"}, {"iss": "https://other.example.test"},
    {"exp": 1}, {"preferred_username": None}, {"sub": ""},
])
def test_rejects_bad_identity(client, app, provider, claims):
    provider["claims"].update(claims)
    if claims.get("preferred_username", True) is None:
        provider["profile"]["preferred_username"] = None
    response = complete(client, provider)
    assert "sso_error=" in response.location
    assert client.get("/api/me").status_code == 401
    with app.app_context():
        assert User.query.count() == 0


def test_rejects_invalid_signature(client, provider):
    provider["key"] = RSAKey.generate_key(2048, parameters={"kid": "test-key"})
    assert complete(client, provider).location.endswith("sso_error=failed")
    assert client.get("/api/me").status_code == 401


def test_rejects_missing_id_token(client, provider):
    provider["omit_id_token"] = True
    assert complete(client, provider).location.endswith("sso_error=denied")


def test_rejects_missing_state_and_replay(client, provider):
    assert client.get("/api/auth/sso/callback?code=bad").location.endswith("sso_error=failed")
    state = start(client, provider)
    assert client.get("/api/auth/sso/callback?code=bad&state=wrong").location.endswith("sso_error=failed")
    assert client.get(f"/api/auth/sso/callback?code=bad&state={state}").location.endswith("sso_error=failed")
    state = start(client, provider)
    url = f"/api/auth/sso/callback?code=good&state={state}"
    assert client.get(url).location == BASE_URL + "/employees"
    assert client.get(url).location.endswith("sso_error=failed")


def test_cancelled_and_unavailable(client, provider, monkeypatch):
    start(client, provider)
    response = client.get("/api/auth/sso/callback?error=access_denied&error_description=private-text")
    assert response.location.endswith("sso_error=failed")
    assert b"private-text" not in response.data
    def offline(*args, **kwargs):
        raise ConnectionError("private-provider-details")
    monkeypatch.setattr("requests.sessions.Session.send", offline)
    # Metadata was cached; token exchange is still an outgoing request.
    state = start(client, provider)
    assert client.get(f"/api/auth/sso/callback?code=x&state={state}").location.endswith("sso_error=failed")


@pytest.mark.parametrize("target", ["//evil.test", "/\\evil.test", "https://evil.test", "/api/auth/sso/login", "/login", "/\nevil.test"])
def test_rejects_external_or_looping_redirects(client, provider, target):
    assert complete(client, provider, target).location == BASE_URL + "/employees"


@pytest.mark.parametrize("roles", ["8_otdel", ["8_otdel", "admin"]])
def test_required_group_is_not_an_app_role(client, app, provider, roles):
    app.config["ESASSO_REQUIRED_ROLE"] = "8_otdel"
    provider["claims"]["role"] = roles
    assert complete(client, provider).location == BASE_URL + "/employees"
    assert client.get("/api/me").get_json()["data"]["role"] == "viewer"


def test_denies_missing_group(client, app, provider):
    app.config["ESASSO_REQUIRED_ROLE"] = "another-group"
    assert complete(client, provider).location.endswith("sso_error=denied")
    assert client.get("/api/me").status_code == 401


def test_userinfo_fallback_and_subject_check(client, provider):
    provider["claims"]["preferred_username"] = None
    provider["profile"]["sub"] = "different-subject"
    assert complete(client, provider).location.endswith("sso_error=denied")
    # Missing claim must be filled from UserInfo with the same subject.
    provider["claims"]["preferred_username"] = None
    provider["claims"]["name"] = None
    provider["profile"]["sub"] = "subject-1"
    assert complete(client, provider).location == BASE_URL + "/employees"


@pytest.mark.parametrize("options", [{"source": "local"}, {"is_active": False}, {"sso_subject": "other", "sso_issuer": ISSUER}])
def test_does_not_take_over_or_reactivate_accounts(client, app, provider, options):
    existing_user(app, **options)
    assert complete(client, provider).location.endswith("sso_error=denied")
    assert client.get("/api/me").status_code == 401


def test_sso_replaces_password_and_ldap_login(client, app, provider, monkeypatch):
    existing_user(app)
    monkeypatch.setattr("app.api.auth.authenticate_ldap_user", lambda *a: pytest.fail("LDAP called in SSO mode"))
    assert client.post("/api/login", json={"username": "ivanov", "password": "Secret12345"}).status_code == 401
    with app.app_context():
        role = Role(name="admin")
        db.session.add(role)
        db.session.flush()
        user = User(username="admin", full_name="Local Admin", role_id=role.id, auth_source="local")
        user.set_password("Secret12345")
        db.session.add(user)
        db.session.commit()
    assert client.post("/api/login", json={"username": "admin", "password": "Secret12345"}).status_code == 200
    client.post("/api/logout")
    provider["claims"]["preferred_username"] = "admin"
    assert complete(client, provider).location.endswith("sso_error=denied")


def test_identity_migration_round_trip_preserves_users(app):
    uid = existing_user(app)
    spec = importlib.util.spec_from_file_location("sso_migration", Path(__file__).parents[1] / "migrations/versions/0028_user_sso_identity.py")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    db.session.remove()
    with db.engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            migration.downgrade()
            assert "sso_subject" not in {c["name"] for c in inspect(connection).get_columns("users")}
            migration.upgrade()
            assert connection.execute(text("SELECT id FROM users")).scalar() == uid
            assert connection.execute(text("SELECT auth_source FROM users")).scalar() == AuthSource.LDAP.value


def test_expired_state_is_rejected_before_token_exchange(client, provider):
    state = start(client, provider)
    with client.session_transaction() as session:
        session[f"_state_esasso_{state}"]["exp"] = 1
        session.modified = True
    assert client.get(f"/api/auth/sso/callback?state={state}&code=x").location.endswith("sso_error=failed")
    assert not any(urlsplit(request.url).path == "/token" for request in provider["requests"])


def test_custom_username_claim_and_locked_user(client, app, provider):
    app.config["ESASSO_USERNAME_CLAIM"] = "sAMAccountName"
    provider["claims"]["sAMAccountName"] = "ivanov"
    uid = existing_user(app)
    with app.app_context():
        user = db.session.get(User, uid)
        for _ in range(5):
            user.record_failed_login()
        db.session.commit()
    assert complete(client, provider).location.endswith("sso_error=denied")
    with app.app_context():
        user = db.session.get(User, uid)
        user.reset_failed_login()
        db.session.commit()
    assert complete(client, provider).location == BASE_URL + "/"
    assert client.get("/api/me").get_json()["data"]["id"] == uid


def test_logout_csrf_and_token_rotation(client, app, provider):
    initial = client.get("/api/csrf").get_json()["data"]["csrf_token"]
    complete(client, provider)
    csrf = client.get("/api/me").get_json()["data"]["csrf_token"]
    assert csrf != initial
    app.config["TESTING"] = False
    assert client.post("/api/logout").status_code == 403
    assert client.post("/api/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert client.get("/api/me").status_code == 401


def test_migration_compiles_for_postgresql():
    from io import StringIO
    spec = importlib.util.spec_from_file_location("sso_pg", Path(__file__).parents[1] / "migrations/versions/0028_user_sso_identity.py")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    output = StringIO()
    context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output})
    with Operations.context(context):
        migration.upgrade()
        migration.downgrade()
    assert "ADD CONSTRAINT uq_users_sso_identity UNIQUE (sso_issuer, sso_subject)" in output.getvalue()
