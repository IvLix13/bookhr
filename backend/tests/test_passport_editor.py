from datetime import date
import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, text

from app.extensions import db
from app.models import (
    AuditLog, Company, Employment, Event, EventStatus,
    NotificationDelivery, NotificationRule, Passport,
)
from app.services.employees import create_person_with_employment, sync_passport
from app.services.events import transition_event_status
from app.services.passports import compute_passport_status
from app.services.rule_engine import process_passport_rules, recalculate_employment_events
from app.services.statistics import build_dashboard_stats


@pytest.fixture()
def passport(app, seed_company):
    with app.app_context():
        person, employment = create_person_with_employment(
            seed_company.id, "Иванов Паспорт", date(2020, 1, 1), "Инженер",
        )
        item = Passport(person_id=person.id, valid_until=date(2027, 9, 1))
        db.session.add(item)
        db.session.commit()
        return item.id, employment.id


def row(client, passport):
    response = client.get('/api/passports')
    assert response.status_code == 200
    return next(r for r in response.json['data']['items'] if r['id'] == passport[0])


def edit(client, passport, status, **values):
    current = row(client, passport)
    return client.patch(f'/api/passports/{passport[0]}', json={
        'manual_status': status, 'expected_updated_at': current['updated_at'], **values,
    })


@pytest.mark.parametrize('status', ['extra_1', 'extra_2'])
@pytest.mark.parametrize('role_client', ['hr_client', 'admin_client'])
def test_hr_and_admin_set_manual_status_and_employee_matches(request, role_client, passport, app, status):
    client = request.getfixturevalue(role_client)
    response = edit(client, passport, status)
    assert response.status_code == 200
    assert response.json['data']['status'] == status
    assert response.json['data']['valid_until'] == '2027-09-01'
    employees = client.get('/api/employees').json['data']['items']
    assert employees[0]['passport_status'] == status
    with app.app_context():
        assert db.session.get(Passport, passport[0]).manual_status == status
        audit = AuditLog.query.filter_by(entity_type='passport', entity_id=passport[0]).one()
        assert audit.new_value['manual_status'] == status


@pytest.mark.parametrize('status', ['ok', 'expired', 'requires_preparation', 'anything', ''])
def test_automatic_states_cannot_be_set_manually(hr_client, passport, status):
    assert edit(hr_client, passport, status).status_code == 400


def test_viewer_cannot_edit(viewer_client, passport, app):
    response = viewer_client.patch(f'/api/passports/{passport[0]}', json={
        'manual_status': 'extra_1', 'expected_updated_at': 'ignored',
    })
    assert response.status_code == 403
    with app.app_context():
        assert db.session.get(Passport, passport[0]).manual_status is None


def test_other_company_cannot_edit(hr_client, app):
    with app.app_context():
        company = Company(name='Other')
        db.session.add(company)
        db.session.flush()
        person, _ = create_person_with_employment(company.id, 'Другой', date(2020, 1, 1), 'Инженер')
        item = Passport(person_id=person.id, valid_until=date(2027, 1, 1))
        db.session.add(item)
        db.session.commit()
        passport_id = item.id
    assert hr_client.patch(f'/api/passports/{passport_id}', json={
        'manual_status': 'extra_1', 'expected_updated_at': 'ignored',
    }).status_code == 404


@pytest.mark.parametrize('value', [None, '', 'not-a-date', '2030-02-30', '9999-12-31'])
def test_return_to_auto_requires_valid_start_date(hr_client, passport, value):
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    assert edit(hr_client, passport, None, valid_from=value).status_code == 400
    assert row(hr_client, passport)['status'] == 'extra_1'


def test_return_requires_date_even_if_manual_record_has_one(hr_client, passport):
    assert edit(hr_client, passport, 'extra_1', valid_from='2024-02-29').status_code == 200
    assert edit(hr_client, passport, None).status_code == 400


def test_start_date_calculates_expiry_preparation_and_no_duplicate(hr_client, passport, app):
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    response = edit(hr_client, passport, None, valid_from='2024-02-29')
    assert response.status_code == 200
    updated = response.json['data']
    assert updated['valid_until'] == '2029-02-28'
    assert updated['preparation_date'] == '2028-10-28'
    assert updated['status'] == compute_passport_status(date(2029, 2, 28))
    with app.app_context():
        employment = db.session.get(Employment, passport[1])
        for _ in range(3):
            recalculate_employment_events(employment)
        db.session.commit()
        events = Event.query.filter_by(reference_type='passport', reference_id=passport[0]).all()
        assert len(events) == 1
        assert events[0].event_date == date(2028, 10, 28)


def test_manual_pause_resume_reuses_event_and_replaces_notifications(hr_client, passport, app):
    with app.app_context():
        rule = NotificationRule(company_id=1, event_type='passport', recipient_user_id='hr')
        db.session.add(rule)
        employment = db.session.get(Employment, passport[1])
        process_passport_rules(employment)
        db.session.commit()
        event = Event.query.filter_by(reference_id=passport[0], reference_type='passport').one()
        event_id = event.id
        assert NotificationDelivery.query.filter_by(event_id=event_id).count() == 1
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    with app.app_context():
        assert db.session.get(Event, event_id).status == 'cancelled'
        assert NotificationDelivery.query.filter_by(event_id=event_id).count() == 0
        assert build_dashboard_stats(1)['passports']['extra_1'] == 1
        assert build_dashboard_stats(1)['passports']['ok'] == 0
    # Resume at the same expiry: a cancelled event must not block scheduling.
    assert edit(hr_client, passport, None, valid_from='2022-09-01').status_code == 200
    with app.app_context():
        event = db.session.get(Event, event_id)
        assert event.status == 'planned'
        assert Event.query.filter_by(reference_type='passport', reference_id=passport[0]).count() == 1
        assert NotificationDelivery.query.filter_by(event_id=event_id).count() == 1
    # Changing the issue date moves the same event, including its queue.
    assert edit(hr_client, passport, None, valid_from='2024-02-29').status_code == 200
    with app.app_context():
        event = db.session.get(Event, event_id)
        assert event.event_date == date(2028, 10, 28)
        delivery = NotificationDelivery.query.filter_by(event_id=event_id).one()
        assert delivery.idempotency_key.endswith(':2028-10-28')


def test_manual_mode_survives_daily_rules_and_has_no_expiry_alert(hr_client, passport, app):
    assert edit(hr_client, passport, 'extra_2', valid_from='2015-01-01').status_code == 200
    with app.app_context():
        recalculate_employment_events(db.session.get(Employment, passport[1]))
        db.session.commit()
        assert db.session.get(Passport, passport[0]).manual_status == 'extra_2'
        assert Event.query.filter_by(reference_type='passport', reference_id=passport[0], status='planned').count() == 0
    payload = hr_client.get('/api/attention?categories=passports').json['data']
    assert payload['items'] == []


def test_expired_auto_state_still_derived_from_dates(hr_client, passport):
    response = edit(hr_client, passport, None, valid_from='2015-01-01')
    assert response.status_code == 200
    assert response.json['data']['status'] == 'expired'


def test_suspended_event_cannot_renew_passport(hr_client, passport, app):
    with app.app_context():
        process_passport_rules(db.session.get(Employment, passport[1]))
        db.session.commit()
        event_id = Event.query.filter_by(reference_type='passport', reference_id=passport[0]).one().id
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    response = hr_client.post(f'/api/events/{event_id}/complete', json={})
    assert response.status_code == 409
    with app.app_context():
        assert Passport.query.filter_by(person_id=db.session.get(Passport, passport[0]).person_id).count() == 1
        assert db.session.get(Event, event_id).status == 'cancelled'


def test_rescheduled_overdue_event_returns_to_planned(hr_client, passport, app):
    assert edit(hr_client, passport, None, valid_from='2015-01-01').status_code == 200
    with app.app_context():
        event = Event.query.filter_by(reference_type='passport', reference_id=passport[0]).one()
        assert event.status == 'overdue'
        event_id = event.id
    assert edit(hr_client, passport, None, valid_from='2026-01-01').status_code == 200
    with app.app_context():
        event = db.session.get(Event, event_id)
        assert event.status == 'planned'
        assert event.event_date == date(2030, 9, 1)


def test_legacy_record_keeps_unknown_start_and_expiry(hr_client, passport):
    response = edit(hr_client, passport, None)
    assert response.status_code == 200
    assert response.json['data']['valid_from'] is None
    assert response.json['data']['valid_until'] == '2027-09-01'


def test_stale_edit_is_rejected(hr_client, passport):
    before = row(hr_client, passport)
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    response = hr_client.patch(f'/api/passports/{passport[0]}', json={
        'manual_status': None, 'valid_from': '2024-01-01',
        'expected_updated_at': before['updated_at'],
    })
    assert response.status_code == 409
    assert row(hr_client, passport)['status'] == 'extra_1'


def test_explicit_cancellation_and_completed_history_not_reopened(hr_client, passport, app):
    with app.app_context():
        process_passport_rules(db.session.get(Employment, passport[1]))
        db.session.commit()
        event = Event.query.filter_by(reference_type='passport', reference_id=passport[0]).one()
        transition_event_status(event, EventStatus.CANCELLED, 'Ручная отмена')
        db.session.commit()
        event_id = event.id
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    assert edit(hr_client, passport, None, valid_from='2022-09-01').status_code == 200
    with app.app_context():
        assert db.session.get(Event, event_id).status == 'cancelled'
        transition_event_status(db.session.get(Event, event_id), EventStatus.PLANNED)
        transition_event_status(db.session.get(Event, event_id), EventStatus.COMPLETED)
        db.session.commit()
    assert edit(hr_client, passport, 'extra_2').status_code == 200
    assert edit(hr_client, passport, None, valid_from='2022-09-01').status_code == 200
    with app.app_context():
        assert db.session.get(Event, event_id).status == 'completed'
        assert Event.query.filter_by(reference_type='passport', reference_id=passport[0]).count() == 1


def test_import_preserves_manual_mode_but_invalidates_unknown_issue_date(hr_client, passport, app):
    assert edit(hr_client, passport, 'extra_1', valid_from='2024-01-01').status_code == 200
    with app.app_context():
        item = db.session.get(Passport, passport[0])
        sync_passport(item.person, date(2029, 1, 1))
        assert item.valid_from == date(2024, 1, 1)
        sync_passport(item.person, date(2030, 1, 1))
        assert item.valid_from is None
        assert item.manual_status == 'extra_1'


def test_status_sort_includes_manual_states_before_pagination(hr_client, passport, app):
    assert edit(hr_client, passport, 'extra_1').status_code == 200
    with app.app_context():
        person, _ = create_person_with_employment(1, 'Другой паспорт', date(2020, 1, 1), 'Инженер')
        db.session.add(Passport(person_id=person.id, valid_until=date(2000, 1, 1)))
        db.session.commit()
    result = hr_client.get('/api/passports?sort=status&direction=asc&per_page=1').json['data']
    assert result['total'] == 2
    assert result['items'][0]['status'] == 'expired'


def test_migrations_preserve_existing_expiry_and_manual_status(app, passport):
    migrations = []
    for filename in ['0028_passport_manual_status', '0029_passport_valid_from']:
        spec = importlib.util.spec_from_file_location(filename, Path(__file__).parents[1] / f'migrations/versions/{filename}.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        migrations.append(module)
    with app.app_context():
        db.session.remove()
        with db.engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                migrations[1].downgrade()
                migrations[0].downgrade()
                migrations[0].upgrade()
                migrations[1].upgrade()
            data = connection.execute(text('SELECT valid_until, valid_from, manual_status FROM passports')).one()
            assert str(data[0]) == '2027-09-01'
            assert data[1] is None and data[2] is None
            assert {'manual_status', 'valid_from'} <= {c['name'] for c in inspect(connection).get_columns('passports')}
