"""API blueprint registration."""

from flask import Blueprint
from app.api import onboarding, personal_document_errors

from app.api import attention, attestations, auth, employees, events, import_api, modules, notifications, rewards, search, stats, users


def register_blueprints(app):
    api = Blueprint("api", __name__, url_prefix="/api")
    sso = Blueprint("sso", __name__, url_prefix="/auth")

    auth.register_routes(api, sso)
    onboarding.register_routes(api)
    personal_document_errors.register_routes(api)
    employees.register_routes(api)
    events.register_routes(api)
    modules.register_routes(api)
    attestations.register_routes(api)
    rewards.register_routes(api)
    import_api.register_routes(api)
    notifications.register_routes(api)
    stats.register_routes(api)
    attention.register_routes(api)
    search.register_routes(api)
    users.register_routes(api)

    app.register_blueprint(api)
    app.register_blueprint(sso)
