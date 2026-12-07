"""Authentication API."""

from __future__ import annotations

import time

from authlib.integrations.base_client.errors import OAuthError
from joserfc.errors import JoseError
from flask import current_app, make_response, redirect, request, session
from flask_login import login_required, login_user, logout_user
from marshmallow import ValidationError
from requests.exceptions import RequestException
from sqlalchemy.exc import IntegrityError

from app.api.helpers import api_response, load_schema
from app.api.schemas import LoginSchema
from app.api.serializers import user_to_dict
from app.extensions import db, limiter
from app.models import AuthSource, Role, RoleName, User
from app.security.csrf import get_or_create_csrf_token, rotate_csrf_token
from app.services.ldap_auth import authenticate_ldap_user
from app.services.viewer_binding import auto_bind_viewer
from app.services.sso import SsoAccessDenied, resolve_sso_user, safe_next_path, sso_client, verified_userinfo


def _clear_sso_flow():
    for key in list(session):
        if key.startswith("_state_esasso_") or key == "sso_next":
            session.pop(key, None)


def _sso_error(reason):
    _clear_sso_flow()
    response = redirect(f'{current_app.config["APP_BASE_URL"]}/login?sso_error={reason}')
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _resolve_role(role_name: str) -> Role:
    role = Role.query.filter_by(name=role_name).first()
    if role:
        return role

    fallback = Role.query.filter_by(name=RoleName.VIEWER.value).first()
    if fallback:
        return fallback

    fallback = Role(name=RoleName.VIEWER.value)
    db.session.add(fallback)
    db.session.flush()
    return fallback


def _authenticate_local(username: str, password: str) -> User | None:
    user = User.query.filter_by(username=username, is_active=True).first()
    if user is None or user.is_locked() or not user.check_password(password):
        if user:
            user.record_failed_login()
            db.session.commit()
        return None
    return user


def _authenticate_ldap(username: str, password: str) -> User | None:
    local_admin_username = current_app.config["LDAP_LOCAL_ADMIN_USERNAME"]
    if username == local_admin_username:
        return _authenticate_local(username, password)

    ldap_user = authenticate_ldap_user(username, password)
    if ldap_user is None:
        return None

    user = User.query.filter_by(username=ldap_user.username).first()
    if user is None:
        role = _resolve_role(current_app.config["LDAP_DEFAULT_ROLE"])
        user = User(
            username=ldap_user.username,
            full_name=ldap_user.full_name,
            role_id=role.id,
            company_id=1,
            auth_source=AuthSource.LDAP.value,
            is_active=True,
        )
        db.session.add(user)
    else:
        user.full_name = ldap_user.full_name
        if not user.is_active:
            return None

    user.reset_failed_login()
    db.session.commit()
    return user


def register_routes(bp, sso_bp):
    @bp.get("/auth/config")
    def auth_config():
        response = make_response(api_response({"sso_enabled": current_app.config["SSO_ENABLED"]}))
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.get("/auth/sso/login")
    @limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"])
    def sso_login():
        if not current_app.config["SSO_ENABLED"]:
            return api_response(message="SSO is disabled", status=404)
        _clear_sso_flow()
        session["sso_next"] = safe_next_path(request.args.get("next"))
        try:
            response = sso_client().authorize_redirect(
                f'{current_app.config["APP_BASE_URL"]}/auth/callback',
                response_mode="query",
            )
        except (OAuthError, RequestException, ValueError, RuntimeError) as exc:
            current_app.logger.warning("SSO authorization failed (%s)", type(exc).__name__)
            return _sso_error("unavailable")
        response.headers["Cache-Control"] = "no-store"
        return response

    @sso_bp.get("/callback")
    @bp.get("/auth/sso/callback")
    @limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"])
    def sso_callback():
        if not current_app.config["SSO_ENABLED"]:
            return api_response(message="SSO is disabled", status=404)
        try:
            state = request.args.get("state", "")
            pending = session.get(f"_state_esasso_{state}", {})
            if not pending or pending.get("exp", 0) <= time.time():
                raise OAuthError(error="invalid_state")
            client = sso_client()
            token = client.authorize_access_token(
                claims_options={"iss": {"essential": True, "value": current_app.config["ESASSO_ISSUER"]}},
            )
            user = resolve_sso_user(verified_userinfo(client, token))
            auto_bind_viewer(user)
            db.session.commit()
        except (SsoAccessDenied, IntegrityError) as exc:
            db.session.rollback()
            # SsoAccessDenied messages are fixed internal reasons without claim values.
            # Database errors can contain account data, so keep their details out of logs.
            reason = str(exc) if isinstance(exc, SsoAccessDenied) else "Account data conflict"
            current_app.logger.warning("SSO account access denied (%s): %s", type(exc).__name__, reason)
            return _sso_error("denied")
        except (OAuthError, JoseError, RequestException, ValueError, RuntimeError, KeyError) as exc:
            db.session.rollback()
            claim = getattr(exc, "claim", None) if isinstance(exc, JoseError) else None
            if not isinstance(claim, str) or claim not in {
                "iss", "sub", "aud", "exp", "iat", "nbf", "nonce",
                "auth_time", "amr", "azp", "at_hash", "acr",
            }:
                claim = "unknown"
            current_app.logger.warning("SSO callback failed (%s, claim=%s)", type(exc).__name__, claim)
            return _sso_error("failed")
        target = safe_next_path(session.get("sso_next"))
        if target is None:
            target = "/" if user.can_edit() else "/employees"
        # Keep only Bookhr's session. OIDC tokens and claims never go into the cookie.
        session.clear()
        login_user(user)
        session.permanent = True
        rotate_csrf_token()
        response = redirect(f'{current_app.config["APP_BASE_URL"]}{target}')
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @bp.get("/csrf")
    def csrf_token():
        return api_response({"csrf_token": get_or_create_csrf_token()})

    @bp.post("/login")
    @limiter.limit(lambda: current_app.config["LOGIN_RATE_LIMIT"])
    def login():
        try:
            payload = load_schema(LoginSchema)
        except ValidationError as exc:
            return api_response(message=str(exc.messages), status=400)

        username = payload["username"].strip()
        password = payload["password"]

        if current_app.config["SSO_ENABLED"]:
            user = None
            if username == current_app.config["SSO_LOCAL_ADMIN_USERNAME"]:
                candidate = _authenticate_local(username, password)
                if candidate and candidate.auth_source == AuthSource.LOCAL.value and candidate.is_admin():
                    user = candidate
        elif current_app.config["LDAP_ENABLED"]:
            user = _authenticate_ldap(username, password)
        else:
            user = _authenticate_local(username, password)

        if user is None:
            return api_response(message="Invalid credentials", status=401)

        user.reset_failed_login()
        auto_bind_viewer(user)
        db.session.commit()
        login_user(user)
        session.permanent = True
        rotate_csrf_token()
        return api_response(
            {
                **user_to_dict(user),
                "csrf_token": get_or_create_csrf_token(),
            }
        )

    @bp.post("/logout")
    def logout():
        logout_user()
        session.clear()
        rotate_csrf_token()
        return api_response(message="Logged out")

    @bp.get("/me")
    @login_required
    def me():
        from flask_login import current_user

        if auto_bind_viewer(current_user):
            db.session.commit()

        return api_response(
            {
                **user_to_dict(current_user),
                "csrf_token": get_or_create_csrf_token(),
            }
        )
