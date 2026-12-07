"""EsaSso OIDC client using the existing Bookhr username."""

from __future__ import annotations

from urllib.parse import urlsplit

from authlib.integrations.flask_client import OAuth
from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models import AuthSource, Company, Role, RoleName, User


class SsoAccessDenied(ValueError):
    """The verified identity cannot be used in Bookhr."""


def init_sso(app):
    if not app.config["SSO_ENABLED"]:
        return
    for key in ("ESASSO_ISSUER", "ESASSO_CLIENT_ID", "ESASSO_CLIENT_SECRET", "APP_BASE_URL"):
        if not app.config[key]:
            raise ValueError(f"{key} is required when SSO_ENABLED=true")
    for key in ("ESASSO_ISSUER", "APP_BASE_URL"):
        url = urlsplit(app.config[key])
        if url.scheme not in {"http", "https"} or not url.netloc or url.username or url.password or url.query or url.fragment:
            raise ValueError(f"{key} must be an absolute HTTP(S) URL without credentials, query or fragment")
        if key == "APP_BASE_URL" and url.path not in {"", "/"}:
            raise ValueError("APP_BASE_URL must be the frontend origin without a path")
        if key == "ESASSO_ISSUER" and url.scheme != "https":
            raise ValueError("ESASSO_ISSUER must use HTTPS")
    if "openid" not in app.config["ESASSO_SCOPE"].split():
        raise ValueError("ESASSO_SCOPE must include openid")
    if not app.config["ESASSO_USERNAME_CLAIM"] or app.config["ESASSO_TIMEOUT"] <= 0:
        raise ValueError("SSO requires a username claim and a positive timeout")
    if not app.config["SECRET_KEY"] or app.config["SECRET_KEY"] == "dev-secret-change-me":
        raise ValueError("Set a strong SECRET_KEY before enabling SSO")
    oauth = OAuth(app)
    oauth.register(
        name="esasso",
        server_metadata_url=f'{app.config["ESASSO_ISSUER"].rstrip("/")}/.well-known/openid-configuration',
        client_id=app.config["ESASSO_CLIENT_ID"],
        client_secret=app.config["ESASSO_CLIENT_SECRET"],
        client_kwargs={
            "scope": app.config["ESASSO_SCOPE"],
            "code_challenge_method": "S256",
            "verify": False if app.config["ESASSO_INSECURE_TLS"] else (app.config["ESASSO_CA_FILE"] or True),
            "default_timeout": app.config["ESASSO_TIMEOUT"],
        },
    )
    app.extensions["bookhr_sso"] = oauth


def sso_client():
    return current_app.extensions["bookhr_sso"].esasso


def safe_next_path(value):
    """Only a local SPA path; reject browser-normalized external URLs."""
    if not isinstance(value, str) or not value.startswith("/") or value.startswith("//"):
        return None
    if "\\" in value or any(ord(char) < 32 or ord(char) == 127 for char in value):
        return None
    path = urlsplit(value).path
    if path.startswith(("/api/", "/login", "/auth/callback")):
        return None
    return value


def _username_value(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value and len(value) <= 64 else None


def verified_userinfo(client, token):
    # Authlib validates the ID token signature, audience, issuer, expiry and nonce.
    # Do not accept a bare access token/UserInfo as an OIDC login.
    claims = token.get("userinfo")
    if not token.get("id_token") or not claims or not claims.get("sub"):
        raise SsoAccessDenied("Missing verified OIDC identity")
    if claims.get("iss") != current_app.config["ESASSO_ISSUER"]:
        raise SsoAccessDenied("Unexpected issuer")
    username_claim = current_app.config["ESASSO_USERNAME_CLAIM"]
    roles_claim = current_app.config["ESASSO_ROLES_CLAIM"]
    needs_username = _username_value(claims.get(username_claim)) is None
    name = claims.get("name")
    needs_name = not isinstance(name, str) or not name.strip()
    needs_roles = current_app.config["ESASSO_REQUIRED_ROLE"] and roles_claim not in claims
    if needs_username or needs_name or needs_roles:
        profile = client.userinfo(token=token)
        if profile.get("sub") != claims["sub"]:
            raise SsoAccessDenied("UserInfo subject mismatch")
        # Core identity always comes from the signed ID token.
        claims = {**profile, **{key: value for key, value in claims.items() if value is not None}}
        # Empty/invalid profile fields in ID token must not mask valid UserInfo.
        # The subject match above ties both responses to the same SSO identity.
        if needs_username:
            claims[username_claim] = profile.get(username_claim)
        if needs_name:
            claims["name"] = profile.get("name")
    return claims


def resolve_sso_user(claims):
    """Find or create an account by the verified corporate login."""
    config = current_app.config
    required = config["ESASSO_REQUIRED_ROLE"]
    if required:
        roles = claims.get(config["ESASSO_ROLES_CLAIM"], [])
        if isinstance(roles, str):
            roles = [roles]
        if not isinstance(roles, list) or required not in roles:
            raise SsoAccessDenied("Required SSO group is missing")

    username = _username_value(claims.get(config["ESASSO_USERNAME_CLAIM"]))
    if username is None:
        raise SsoAccessDenied("Missing or invalid username claim")
    if username.casefold() == config["SSO_LOCAL_ADMIN_USERNAME"].casefold():
        raise SsoAccessDenied("Reserved local administrator")
    matches = User.query.filter(func.lower(User.username) == username.lower()).with_for_update().all()
    if len(matches) > 1:
        raise SsoAccessDenied("Ambiguous existing username")
    user = matches[0] if matches else None
    # Legacy LDAP logins did not update auth_source on existing accounts.
    # The verified corporate username is the account key, including for those
    # still labelled local. The reserved local administrator was rejected above.
    if user is None:
        if db.session.get(Company, config["SSO_COMPANY_ID"]) is None:
            raise SsoAccessDenied("SSO company is not configured")
        role = Role.query.filter_by(name=RoleName.VIEWER.value).first()
        if role is None:
            role = Role(name=RoleName.VIEWER.value)
            db.session.add(role)
            db.session.flush()
        user = User(username=username, full_name=username, role_id=role.id,
                    company_id=config["SSO_COMPANY_ID"], auth_source=AuthSource.SSO.value, is_active=True)
        db.session.add(user)
    if not user.is_active or user.is_locked():
        raise SsoAccessDenied("Account disabled or locked")
    full_name = claims.get("name")
    if isinstance(full_name, str) and full_name.strip():
        user.full_name = full_name.strip()[:256]
    user.auth_source = AuthSource.SSO.value
    user.password_hash = None
    user.must_change_password = False
    user.reset_failed_login()
    db.session.flush()
    return user
