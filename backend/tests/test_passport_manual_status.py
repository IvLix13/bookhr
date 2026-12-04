from datetime import date
import importlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.extensions import db
from app.models import AuditLog, Company, Passport
from app.services.employees import create_person_with_employment
from app.services.passports import effective_passport_status


def passport(company_id, *, active=True):
    person, employment = create_person_with_employment(company_id, "Паспорт Тест", date(2020, 1, 1), "Инженер")
    item = Passport(person_id=person.id, valid_until=date(2035, 1, 1), is_active=active)
    db.session.add(item)
    db.session.commit()
    return item.id


def update(client, id_, status, expected=None):
    return client.patch(f"/api/passports/{id_}/status", json={"manual_status": status, "expected_manual_status": expected})


@pytest.mark.parametrize("role", ["hr_client", "admin_client"])
def test_manual_states_persist_and_reset_to_automatic(request, role, seed_company):
    client = request.getfixturevalue(role)
    with client.application.app_context():
        id_ = passport(seed_company.id)
    for status, expected in [("extra_1", None), ("extra_2", "extra_1"), (None, "extra_2")]:
        response = update(client, id_, status, expected)
        assert response.status_code == 200, response.get_json()
        row = response.get_json()["data"]
        assert row["status"] == (status or "ok")
        assert row["manual_status"] == status
        assert row["passport_id"] == id_
        assert client.get("/api/passports").get_json()["data"]["items"][0]["status"] == (status or "ok")
        assert client.get("/api/employees").get_json()["data"]["items"][0]["passport_status"] == (status or "ok")
    with client.application.app_context():
        assert AuditLog.query.filter_by(entity_type="passport", entity_id=id_).count() == 3


def test_stale_status_change_does_not_overwrite(hr_client, seed_company):
    with hr_client.application.app_context():
        id_ = passport(seed_company.id)
    assert update(hr_client, id_, "extra_1").status_code == 200
    assert update(hr_client, id_, "extra_2").status_code == 409
    assert hr_client.get("/api/passports").get_json()["data"]["items"][0]["manual_status"] == "extra_1"


def test_status_sort_groups_manual_states_before_pagination(hr_client, seed_company):
    with hr_client.application.app_context():
        first = passport(seed_company.id)
        second = passport(seed_company.id)
        third = passport(seed_company.id)
        db.session.get(Passport, first).manual_status = "extra_2"
        db.session.get(Passport, third).manual_status = "extra_1"
        db.session.commit()
    for direction, ids in [("asc", [third, first, second]), ("desc", [second, first, third])]:
        for page, id_ in enumerate(ids, 1):
            data = hr_client.get(f"/api/passports?sort=status&direction={direction}&per_page=1&page={page}").get_json()["data"]
            assert data["items"][0]["passport_id"] == id_


def test_status_update_requires_explicit_expected_value(hr_client, seed_company):
    with hr_client.application.app_context():
        id_ = passport(seed_company.id)
    assert hr_client.patch(f"/api/passports/{id_}/status", json={"manual_status": "extra_1"}).status_code == 400


@pytest.mark.parametrize("status", ["ok", "expired", "unknown", "", 42])
def test_only_new_manual_states_are_accepted(hr_client, seed_company, status):
    with hr_client.application.app_context():
        id_ = passport(seed_company.id)
    assert update(hr_client, id_, status).status_code == 400


def test_viewer_cannot_change_status(viewer_client, seed_company):
    with viewer_client.application.app_context():
        id_ = passport(seed_company.id)
    assert update(viewer_client, id_, "extra_1").status_code == 403


def test_foreign_and_inactive_passports_are_hidden(hr_client, seed_company):
    with hr_client.application.app_context():
        company = Company(name="Other")
        db.session.add(company)
        db.session.flush()
        foreign = passport(company.id)
        inactive = passport(seed_company.id, active=False)
    for id_ in (foreign, inactive, 99999):
        assert update(hr_client, id_, "extra_1").status_code == 404


def test_manual_status_takes_priority_until_reset():
    item = Passport(valid_until=date(2026, 12, 1), manual_status="extra_1")
    assert effective_passport_status(item, date(2027, 1, 1)) == "extra_1"
    item.manual_status = None
    assert effective_passport_status(item, date(2027, 1, 1)) == "expired"


def test_migration_preserves_passports_and_guards_downgrade():
    migration = importlib.import_module("migrations.versions.0028_passport_manual_status")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE passports (id INTEGER PRIMARY KEY, valid_until DATE NOT NULL)")
        conn.exec_driver_sql("INSERT INTO passports VALUES (1, '2030-01-01')")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert conn.exec_driver_sql("SELECT valid_until, manual_status FROM passports").one() == ("2030-01-01", None)
            migration.downgrade()
            migration.upgrade()
            conn.exec_driver_sql("UPDATE passports SET manual_status='extra_1'")
            with pytest.raises(RuntimeError):
                migration.downgrade()
            conn.exec_driver_sql("UPDATE passports SET manual_status=NULL")
            migration.downgrade()
