from datetime import date, datetime
import importlib
from io import BytesIO

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from openpyxl import load_workbook

from app.extensions import db
from app.models import AuditLog, Company, Employment, Person, PersonNameHistory, GradeCatalog, EmployeeGradeHistory, Role, RoleName, User
from app.models.onboarding import OnboardingCell, OnboardingColumn, OnboardingPlan
from app.services.purge_employees import purge_all_employees



def deleted(response):
    assert response.status_code == 200, response.get_json()

def deletion_confirmation(client, kind, id_):
    preview = data(client.get(f'/api/onboarding/{kind}/{id_}/delete-preview'))
    return {key: preview[key] for key in ('version', 'snapshot')}


@pytest.mark.parametrize('kind,values', [
    ('stage', {'is_completed': True, 'completed_date': '2026-10-01'}),
    ('checkbox', {'is_in_progress': True}), ('text', {'text_value': 'IT'}),
    ('date', {'date_value': '2026-10-01'}),
])
def test_delete_filled_archived_column(hr_client, seed_company, kind, values):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    data(patch_cell(hr_client, plan, column, **values))
    data(hr_client.patch(f'/api/onboarding/columns/{column["id"]}', json={'version': 1, 'is_archived': True}))
    confirmation = deletion_confirmation(hr_client, 'columns', column['id'])
    deleted(hr_client.delete(f'/api/onboarding/columns/{column["id"]}', json=confirmation))
    assert data(hr_client.get(f'/api/onboarding/plans/{plan["id"]}'))['cells'] == {}
    assert patch_cell(hr_client, plan, column, **values).status_code == 404
    with hr_client.application.app_context():
        assert db.session.get(OnboardingColumn, column['id']) is None
        assert OnboardingCell.query.count() == 0
        audit = AuditLog.query.filter_by(action='delete', entity_type='onboarding_column').one()
        assert audit.old_value['cells'][0][next(iter(values))] == next(iter(values.values()))


def test_delete_empty_column_and_plan(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    for kind, id_ in [('columns', column['id']), ('plans', plan['id'])]:
        confirmation = deletion_confirmation(hr_client, kind, id_)
        deleted(hr_client.delete(f'/api/onboarding/{kind}/{id_}', json=confirmation))
    with hr_client.application.app_context():
        assert db.session.get(Employment, plan['employment_id']) is not None


def test_delete_plan_keeps_employee_and_allows_recreation(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    data(patch_cell(hr_client, plan, column, is_in_progress=True))
    data(hr_client.patch(f'/api/onboarding/plans/{plan["id"]}', json={'version': 1, 'curator_name': 'Куратор'}))
    confirmation = deletion_confirmation(hr_client, 'plans', plan['id'])
    deleted(hr_client.delete(f'/api/onboarding/plans/{plan["id"]}', json=confirmation))
    with hr_client.application.app_context():
        assert db.session.get(Employment, plan['employment_id']) is not None
        assert OnboardingCell.query.count() == 0
        audit = AuditLog.query.filter_by(action='delete', entity_type='onboarding_plan').one()
        assert audit.old_value['curator_name'] == 'Куратор'
    recreated = data(hr_client.post('/api/onboarding/plans', json={'employment_id': plan['employment_id']}), 201)
    assert recreated['cells'] == {}
    assert recreated['curator_name'] is None


@pytest.mark.parametrize('kind', ['plans', 'columns'])
def test_delete_conflicts_on_cell_change(hr_client, seed_company, kind):
    plan, column = setup_plan(hr_client, seed_company.id)
    saved = data(patch_cell(hr_client, plan, column, planned_date='2026-10-01'))
    id_ = plan['id'] if kind == 'plans' else column['id']
    confirmation = deletion_confirmation(hr_client, kind, id_)
    data(patch_cell(hr_client, plan, column, version=saved['version'], planned_date='2026-11-01'))
    assert hr_client.delete(f'/api/onboarding/{kind}/{id_}', json=confirmation).status_code == 409
    fresh = deletion_confirmation(hr_client, kind, id_)
    assert fresh['version'] == confirmation['version']
    assert fresh['snapshot'] != confirmation['snapshot']
    deleted(hr_client.delete(f'/api/onboarding/{kind}/{id_}', json=fresh))


@pytest.mark.parametrize('kind', ['plans', 'columns'])
def test_delete_stale_version_or_missing_confirmation(hr_client, seed_company, kind):
    plan, column = setup_plan(hr_client, seed_company.id)
    id_ = plan['id'] if kind == 'plans' else column['id']
    confirmation = deletion_confirmation(hr_client, kind, id_)
    assert hr_client.delete(f'/api/onboarding/{kind}/{id_}', json={'version': 1}).status_code == 400
    change = {'curator_name': 'Петров'} if kind == 'plans' else {'title': 'Новый этап'}
    data(hr_client.patch(f'/api/onboarding/{kind}/{id_}', json={'version': 1, **change}))
    assert hr_client.delete(f'/api/onboarding/{kind}/{id_}', json=confirmation).status_code == 409


def test_delete_viewer_and_foreign_company(viewer_client, hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    viewer_client.post('/api/login', json={'username': 'viewer_user', 'password': 'secret123'})
    for kind, id_ in [('plans', plan['id']), ('columns', column['id'])]:
        assert viewer_client.get(f'/api/onboarding/{kind}/{id_}/delete-preview').status_code == 403
        assert viewer_client.delete(f'/api/onboarding/{kind}/{id_}', json={}).status_code == 403
    hr_client.post('/api/login', json={'username': 'hr_user', 'password': 'secret123'})
    with hr_client.application.app_context():
        other = Company(name='Other deletion tenant')
        db.session.add(other)
        db.session.commit()
        eid = employee(other.id)
        foreign_plan = OnboardingPlan(employment_id=eid)
        foreign_column = OnboardingColumn(company_id=other.id, title='Foreign', field_type='text', sort_order=0)
        db.session.add_all([foreign_plan, foreign_column])
        db.session.commit()
        pid, cid = foreign_plan.id, foreign_column.id
    for kind, id_ in [('plans', pid), ('columns', cid)]:
        assert hr_client.get(f'/api/onboarding/{kind}/{id_}/delete-preview').status_code == 404
        assert hr_client.delete(f'/api/onboarding/{kind}/{id_}', json={}).status_code == 404
    assert hr_client.delete(f'/api/employees/{eid}', json={'delete_onboarding_plan': True, 'version': 1, 'snapshot': 'a' * 64}).status_code == 404


def test_delete_employee_plan_preserves_other_period(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    data(patch_cell(hr_client, plan, column, planned_date='2026-10-01'))
    with hr_client.application.app_context():
        original = db.session.get(Employment, plan['employment_id'])
        original.status = 'dismissed'
        person_id = original.person_id
        other = Employment(person_id=person_id, company_id=seed_company.id, hire_date=date(2026, 1, 1))
        db.session.add(other)
        db.session.commit()
        other_id = other.id
    other_plan = data(hr_client.post('/api/onboarding/plans', json={'employment_id': other_id}), 201)
    confirmation = deletion_confirmation(hr_client, 'plans', plan['id'])
    deleted(hr_client.delete(f'/api/employees/{plan["employment_id"]}', json={'delete_onboarding_plan': True, **confirmation}))
    with hr_client.application.app_context():
        assert db.session.get(Employment, plan['employment_id']) is None
        assert db.session.get(Employment, other_id) is not None
        assert db.session.get(Person, person_id) is not None
        assert db.session.get(OnboardingPlan, other_plan['id']) is not None
        assert OnboardingCell.query.filter_by(plan_id=plan['id']).count() == 0


def test_employee_delete_conflict_and_rollback(hr_client, seed_company, monkeypatch):
    plan, column = setup_plan(hr_client, seed_company.id)
    confirmation = deletion_confirmation(hr_client, 'plans', plan['id'])
    data(patch_cell(hr_client, plan, column, planned_date='2026-10-01'))
    assert hr_client.delete(f'/api/employees/{plan["employment_id"]}', json={'delete_onboarding_plan': True, **confirmation}).status_code == 409
    confirmation = deletion_confirmation(hr_client, 'plans', plan['id'])
    import app.api.employees as api_employees
    original = api_employees.delete_employment
    def failing(*args, **kwargs):
        original(*args, **kwargs)
        raise ValueError('Simulated failure after deletion')
    monkeypatch.setattr(api_employees, 'delete_employment', failing)
    assert hr_client.delete(f'/api/employees/{plan["employment_id"]}', json={'delete_onboarding_plan': True, **confirmation}).status_code == 400
    with hr_client.application.app_context():
        assert db.session.get(Employment, plan['employment_id']) is not None
        assert db.session.get(OnboardingPlan, plan['id']) is not None
        assert OnboardingCell.query.filter_by(plan_id=plan['id']).count() == 1
        assert AuditLog.query.filter_by(action='delete').count() == 0


def test_newest_plan_sort_before_pagination_and_export(hr_client, seed_company):
    names = []
    with hr_client.application.app_context():
        for name, hired, created in [
            ('First', date(2026, 10, 10), datetime(2026, 10, 9, 12)),
            ('Second', date(2020, 1, 1), datetime(2026, 10, 11, 12)),
            ('Third', date(2019, 1, 1), datetime(2026, 10, 11, 12)),
            ('Last', date(2026, 10, 11), datetime(2026, 10, 1, 12)),
        ]:
            eid = employee(seed_company.id, name)
            db.session.get(Employment, eid).hire_date = hired
            db.session.add(OnboardingPlan(employment_id=eid, created_at=created))
            db.session.commit()
    for page in (1, 2):
        names.extend(p['full_name'] for p in data(hr_client.get(f'/api/onboarding/plans?page={page}&per_page=2'))['items'])
    assert names == ['Third', 'Second', 'First', 'Last']
    assert [p['full_name'] for p in data(hr_client.get('/api/onboarding/plans?q=ir'))['items']] == ['Third', 'First']
    oldest = data(hr_client.get('/api/onboarding/plans'))['items'][-1]
    data(hr_client.patch(f'/api/onboarding/plans/{oldest["id"]}', json={
        'version': oldest['version'], 'curator_name': 'Новый куратор',
    }))
    assert [p['full_name'] for p in data(hr_client.get('/api/onboarding/plans'))['items']] == names
    sheet = load_workbook(BytesIO(hr_client.get('/api/onboarding/export').data)).active
    assert [cell.value for cell in sheet[1]][1:] == names


def employee(company_id, name="Иванов Иван"):
    person = Person()
    db.session.add(person)
    db.session.flush()
    db.session.add(PersonNameHistory(person_id=person.id, full_name=name, valid_from=date(2020, 1, 1)))
    row = Employment(person_id=person.id, company_id=company_id, hire_date=date(2020, 1, 1))
    db.session.add(row)
    db.session.commit()
    return row.id


def data(response, status=200):
    assert response.status_code == status, response.get_json()
    return response.get_json()["data"]


def setup_plan(client, company_id, kind="stage"):
    with client.application.app_context():
        employment_id = employee(company_id)
    plan = data(client.post("/api/onboarding/plans", json={"employment_id": employment_id}), 201)
    column = data(client.post("/api/onboarding/columns", json={"title": "NDA", "field_type": kind}), 201)
    return plan, column


def patch_cell(client, plan, column, **payload):
    return client.patch(f'/api/onboarding/plans/{plan["id"]}/cells/{column["id"]}',
                        json={"version": 0, "column_version": column["version"], **payload})


def test_stage_lifecycle_and_audit(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    cell = data(patch_cell(hr_client, plan, column, planned_date="2026-10-01"))
    done = data(patch_cell(hr_client, plan, column, version=cell["version"], is_completed=True, completed_date="2026-09-19"))
    assert done["planned_date"] == "2026-10-01"
    assert done["is_completed"] is True
    undone = data(patch_cell(hr_client, plan, column, version=done["version"], is_completed=False))
    assert undone["completed_date"] is None
    assert undone["planned_date"] == "2026-10-01"
    result = data(hr_client.get("/api/onboarding/plans"))
    assert result["items"][0]["cells"][str(column["id"])] == undone
    assert data(hr_client.get(f'/api/onboarding/plans/{plan["id"]}'))["full_name"] == "Иванов Иван"
    with hr_client.application.app_context():
        logs = AuditLog.query.filter_by(entity_type="onboarding_cell").all()
        assert len(logs) == 3
        assert logs[-1].old_value["completed_date"] == "2026-09-19"
        assert logs[-1].user_id is not None


def test_completion_without_plan_and_date_edit(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    cell = data(patch_cell(hr_client, plan, column, is_completed=True, completed_date="2026-09-19"))
    assert cell["planned_date"] is None
    changed = data(patch_cell(hr_client, plan, column, version=cell["version"], completed_date="2026-09-18"))
    assert changed["completed_date"] == "2026-09-18"


@pytest.mark.parametrize("payload", [
    {"is_completed": True}, {"planned_date": "bad"}, {"completed_date": "2026-02-30"},
    {"text_value": "wrong type"}, {"is_completed": "false"}, {"unknown": "x"},
])
def test_invalid_cells(hr_client, seed_company, payload):
    plan, column = setup_plan(hr_client, seed_company.id)
    assert patch_cell(hr_client, plan, column, **payload).status_code == 400
    with hr_client.application.app_context():
        assert OnboardingCell.query.count() == 0


@pytest.mark.parametrize("kind,values", [("text", {"text_value": "IT"}), ("date", {"date_value": "2026-09-19"})])
def test_types_and_clear(hr_client, seed_company, kind, values):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    cell = data(patch_cell(hr_client, plan, column, **values))
    key = next(iter(values))
    assert cell[key] == values[key]
    cleared = data(patch_cell(hr_client, plan, column, version=cell["version"], **{key: None}))
    assert cleared[key] is None


def test_stale_cell_and_column(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    data(patch_cell(hr_client, plan, column, planned_date="2026-10-01"))
    assert patch_cell(hr_client, plan, column, planned_date="2026-10-02").status_code == 409
    updated = data(hr_client.patch(f'/api/onboarding/columns/{column["id"]}', json={"version": column["version"], "title": "New"}))
    assert updated["version"] > column["version"]
    assert hr_client.patch(f'/api/onboarding/columns/{column["id"]}', json={"version": column["version"], "title": "Lost"}).status_code == 409
    assert patch_cell(hr_client, plan, column, version=1, planned_date="2026-10-03").status_code == 409


def test_archive_restore_rename_reorder_and_type_guard(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    cell = data(patch_cell(hr_client, plan, column, planned_date="2026-10-01"))
    url = f'/api/onboarding/columns/{column["id"]}'
    assert hr_client.patch(url, json={"version": 1, "field_type": "text"}).status_code == 400
    archived = data(hr_client.patch(url, json={"version": 1, "is_archived": True}))
    assert patch_cell(hr_client, plan, archived, version=cell["version"], planned_date="2026-10-02").status_code == 409
    assert hr_client.patch(url, json={"version": archived["version"], "field_type": "text"}).status_code == 400
    restored = data(hr_client.patch(url, json={"version": archived["version"], "is_archived": False, "title": "Agreement"}))
    second = data(hr_client.post("/api/onboarding/columns", json={"title": "Отдел", "field_type": "text"}), 201)
    order = [{"id": c["id"], "version": c["version"]} for c in [second, restored]]
    data(hr_client.patch("/api/onboarding/columns/order", json={"columns": order}))
    assert [c["id"] for c in data(hr_client.get("/api/onboarding/columns"))] == [second["id"], restored["id"]]
    cells = data(hr_client.get("/api/onboarding/plans"))["items"][0]["cells"]
    assert cells[str(column["id"])]["planned_date"] == "2026-10-01"
    assert str(second["id"]) not in cells
    assert hr_client.patch("/api/onboarding/columns/order", json={"columns": order}).status_code == 409
    assert hr_client.patch("/api/onboarding/columns/order", json={"columns": []}).status_code == 409


def test_empty_type_change_and_protected_fields(admin_client, seed_company):
    plan, column = setup_plan(admin_client, seed_company.id, "text")
    data(patch_cell(admin_client, plan, column, text_value=""))
    data(admin_client.patch(f'/api/onboarding/columns/{column["id"]}', json={"version": 1, "field_type": "date"}))
    assert admin_client.patch(f'/api/onboarding/plans/{plan["id"]}', json={"full_name": "hack"}).status_code == 400
    assert admin_client.post("/api/onboarding/columns", json={"title": " ", "field_type": "text"}).status_code == 400
    assert admin_client.post("/api/onboarding/columns", json={"title": "x", "field_type": "sql"}).status_code == 400


def test_tenant_isolation(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    with hr_client.application.app_context():
        company = Company(name="Other")
        db.session.add(company)
        db.session.commit()
        other_employee = employee(company.id)
        other_column = OnboardingColumn(company_id=company.id, title="Secret", field_type="text", sort_order=0)
        other_plan = OnboardingPlan(employment_id=other_employee)
        db.session.add_all([other_column, other_plan])
        db.session.commit()
        cid, pid = other_column.id, other_plan.id
    assert len(data(hr_client.get("/api/onboarding/columns"))) == 1
    assert data(hr_client.get("/api/onboarding/plans"))["total"] == 1
    assert hr_client.post("/api/onboarding/plans", json={"employment_id": other_employee}).status_code == 404
    assert hr_client.get(f"/api/onboarding/plans/{pid}").status_code == 404
    assert hr_client.patch(f"/api/onboarding/columns/{cid}", json={"version": 1, "title": "hack"}).status_code == 404
    assert patch_cell(hr_client, plan, {"id": cid, "version": 1}, text_value="hack").status_code == 404
    assert patch_cell(hr_client, {"id": pid}, column, planned_date=None).status_code == 404


def test_unlinked_viewer_has_no_plans_or_candidates(viewer_client):
    assert data(viewer_client.get("/api/onboarding/plans"))["items"] == []
    assert data(viewer_client.get("/api/onboarding/employees"))["items"] == []
    assert viewer_client.get("/api/onboarding/columns").status_code == 200
    for method, path in [("post", "columns"), ("patch", "columns/1"), ("patch", "columns/order"),
                         ("get", "document-stages"), ("get", "plans/1/docx"), ("get", "export")]:
        assert getattr(viewer_client, method)(f"/api/onboarding/{path}", json={}).status_code == 403


def test_viewer_reads_and_maintains_only_own_department(viewer_client, hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    with hr_client.application.app_context():
        viewer_employment_id = employee(seed_company.id, "Сидоров Сидор")
        outside_id = employee(seed_company.id, "Петров Пётр")
        company = Company(name="Other")
        db.session.add(company)
        db.session.flush()
        other_company_id = employee(company.id, "Другая Компания")
        db.session.get(Employment, plan["employment_id"]).formal_department_short_name = "  ОТД  01"
        viewer_employment = db.session.get(Employment, viewer_employment_id)
        viewer_employment.formal_department_short_name = "отд 01"
        db.session.get(Employment, outside_id).formal_department_short_name = "02"
        db.session.get(Employment, other_company_id).formal_department_short_name = "отд 01"
        foreign_plan = OnboardingPlan(employment_id=other_company_id)
        db.session.add(foreign_plan)
        User.query.filter_by(username="viewer_user").one().employment_id = viewer_employment_id
        db.session.commit()
        foreign_plan_id = foreign_plan.id

    other = data(hr_client.post("/api/onboarding/plans", json={"employment_id": outside_id}), 201)
    data(patch_cell(hr_client, other, column, planned_date="2026-11-01"))
    url = f'/api/onboarding/plans/{plan["id"]}'
    legacy = data(hr_client.patch(url, json={"version": plan["version"], "curator_name": "Петров Пётр"}))
    assert legacy["curator_name"] == "Петров Пётр"
    assert viewer_client.post("/api/login", json={"username": "viewer_user", "password": "secret123"}).status_code == 200

    result = data(viewer_client.get("/api/onboarding/plans?per_page=1"))
    assert result["total"] == 1 and result["items"][0]["id"] == plan["id"]
    assert data(viewer_client.get("/api/onboarding/plans?q=Петров"))["total"] == 0
    candidates = data(viewer_client.get("/api/onboarding/employees?active_only=false"))
    assert {p["id"] for p in candidates["items"]} == {plan["employment_id"], viewer_employment_id}
    assert data(viewer_client.get("/api/onboarding/employees?q=Петров"))["total"] == 0
    assert data(viewer_client.get(url))["curator_name"] is None
    assert viewer_client.get(f"/api/onboarding/plans/{foreign_plan_id}").status_code == 404
    other_url = f'/api/onboarding/plans/{other["id"]}'
    assert viewer_client.get(other_url).status_code == 404
    assert viewer_client.patch(other_url, json={"version": 1, "curator_name": "Сидоров Сидор"}).status_code == 404
    assert patch_cell(viewer_client, other, column, version=1, planned_date="2026-12-01").status_code == 404
    assert viewer_client.post("/api/onboarding/plans", json={"employment_id": outside_id}).status_code == 404
    assert viewer_client.patch(url, json={"version": legacy["version"], "curator_name": "Петров Пётр"}).status_code == 400
    updated = data(viewer_client.patch(url, json={"version": legacy["version"], "curator_name": "Сидоров Сидор"}))
    assert updated["curator_name"] == "Сидоров Сидор"
    saved = data(patch_cell(viewer_client, plan, column, planned_date="2026-10-01"))
    assert saved["planned_date"] == "2026-10-01"
    exempt = data(patch_cell(viewer_client, plan, column, version=saved["version"], is_not_required=True))
    assert exempt["is_not_required"] is True
    assert data(viewer_client.get(url))["cells"][str(column["id"])]["is_not_required"] is True
    assert data(viewer_client.post("/api/onboarding/plans", json={"employment_id": viewer_employment_id}), 201)

    with hr_client.application.app_context():
        cell = OnboardingCell.query.filter_by(plan_id=other["id"], column_id=column["id"]).one()
        assert cell.planned_date == date(2026, 11, 1)
        db.session.get(Employment, viewer_employment_id).formal_department_short_name = "02"
        db.session.commit()
    assert viewer_client.get(url).status_code == 404
    assert data(viewer_client.get(other_url))["id"] == other["id"]
    with hr_client.application.app_context():
        db.session.get(Employment, viewer_employment_id).formal_department_short_name = "  "
        db.session.commit()
    assert data(viewer_client.get("/api/onboarding/plans"))["total"] == 0
    assert data(viewer_client.get("/api/onboarding/employees"))["total"] == 0
    assert patch_cell(viewer_client, other, column, version=1, is_in_progress=True).status_code == 404


def test_anonymous_cannot_read(client):
    assert client.get("/api/onboarding/plans").status_code == 401
    assert client.get("/api/onboarding/columns").status_code == 401
    assert client.get("/api/onboarding/export").status_code == 401
    assert client.patch("/api/onboarding/plans/1/cells/1", json={}).status_code == 401


def test_hr_can_export_valid_workbook(hr_client):
    response = hr_client.get("/api/onboarding/export")
    assert response.status_code == 200
    assert response.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert "onboarding_plan.xlsx" in response.headers["Content-Disposition"]
    workbook = load_workbook(BytesIO(response.data))
    assert workbook.active.title == "План работы ввода в должность"
    assert workbook.active.cell(1, 1).value == "Этап / сотрудник"


def test_export_contains_all_plans_visible_columns_and_states(hr_client, seed_company):
    plan, completed_column = setup_plan(hr_client, seed_company.id)
    data(patch_cell(
        hr_client,
        plan,
        completed_column,
        is_completed=True,
        completed_date="2026-09-19",
    ))
    text_column = data(hr_client.post(
        "/api/onboarding/columns",
        json={"title": "Отдел", "field_type": "text"},
    ), 201)
    data(patch_cell(hr_client, plan, text_column, text_value="Разработка"))
    date_column = data(hr_client.post(
        "/api/onboarding/columns",
        json={"title": "Дата", "field_type": "date"},
    ), 201)
    data(patch_cell(hr_client, plan, date_column, date_value="2026-09-20"))
    checkbox_column = data(hr_client.post(
        "/api/onboarding/columns",
        json={"title": "Ознакомление", "field_type": "checkbox"},
    ), 201)
    data(patch_cell(hr_client, plan, checkbox_column, is_completed=True))
    not_required_column = data(hr_client.post(
        "/api/onboarding/columns",
        json={"title": "Не требуется", "field_type": "checkbox"},
    ), 201)
    data(patch_cell(hr_client, plan, not_required_column, is_not_required=True))
    archived_column = data(hr_client.post(
        "/api/onboarding/columns",
        json={"title": "Архив", "field_type": "checkbox"},
    ), 201)
    data(hr_client.patch(
        f'/api/onboarding/columns/{archived_column["id"]}',
        json={"version": archived_column["version"], "is_archived": True},
    ))

    with hr_client.application.app_context():
        for index in range(25):
            employment_id = employee(seed_company.id, f"Сотрудник {index:02d}")
            db.session.add(OnboardingPlan(employment_id=employment_id))
        other_company = Company(name="Export isolation")
        db.session.add(other_company)
        db.session.commit()
        other_employment_id = employee(other_company.id, "Чужой сотрудник")
        db.session.add(OnboardingPlan(employment_id=other_employment_id))
        db.session.commit()

    response = hr_client.get("/api/onboarding/export?page=1&per_page=1&q=Несуществующий")
    assert response.status_code == 200
    sheet = load_workbook(BytesIO(response.data)).active

    assert sheet.max_column == 27
    assert sheet.cell(1, 27).value == "Иванов Иван"
    assert sheet.cell(1, 2).value == "Сотрудник 24"
    assert sheet.cell(2, 27).value == 26
    assert "Чужой сотрудник" not in [cell.value for cell in sheet[1]]
    assert [sheet.cell(row, 1).value for row in range(1, sheet.max_row + 1)] == [
        "Этап / сотрудник", "№", "Грейд", "NDA", "Отдел", "Дата",
        "Ознакомление", "Не требуется",
    ]
    assert sheet.cell(4, 27).value == "Выполнено: 19.09.2026"
    assert sheet.cell(4, 27).fill.fgColor.rgb.endswith("E2F5E9")
    assert sheet.cell(5, 27).value == "Разработка"
    assert sheet.cell(6, 27).value.strftime("%d.%m.%Y") == "20.09.2026"
    assert sheet.cell(6, 27).number_format == "DD.MM.YYYY"
    assert sheet.cell(7, 27).value == "Выполнено"
    assert sheet.cell(7, 27).fill.fgColor.rgb.endswith("E2F5E9")
    assert sheet.cell(8, 27).value == "—"


def test_duplicate_dismissal_deletion_and_rehire(hr_client, seed_company):
    plan, _ = setup_plan(hr_client, seed_company.id)
    assert hr_client.post("/api/onboarding/plans", json={"employment_id": plan["employment_id"]}).status_code == 409
    assert hr_client.delete(f'/api/employees/{plan["employment_id"]}').status_code == 400
    with hr_client.application.app_context():
        with pytest.raises(ValueError):
            purge_all_employees()
        employment = db.session.get(Employment, plan["employment_id"])
        employment.status = "dismissed"
        again = Employment(person_id=employment.person_id, company_id=seed_company.id, hire_date=date(2026, 9, 19))
        db.session.add(again)
        db.session.commit()
        new_id = again.id
    data(hr_client.post("/api/onboarding/plans", json={"employment_id": new_id}), 201)
    listed = data(hr_client.get("/api/onboarding/plans"))
    assert listed["total"] == 2
    assert listed["items"][1]["employment_status"] == "dismissed"


def test_current_name_grade_search_pagination(hr_client, seed_company):
    plan, _ = setup_plan(hr_client, seed_company.id)
    with hr_client.application.app_context():
        employment = db.session.get(Employment, plan["employment_id"])
        employment.person.name_history[0].full_name = "Петров"
        grade = GradeCatalog(name="Junior", rank=1, min_years=1)
        db.session.add(grade)
        db.session.flush()
        db.session.add(EmployeeGradeHistory(employment_id=employment.id, grade_id=grade.id, assigned_date=date(2026, 1, 1)))
        db.session.commit()
    rows = data(hr_client.get("/api/onboarding/plans?q=Петров&per_page=1"))
    assert rows["items"][0]["grade"] == "Junior"
    assert rows["items"][0]["full_name"] == "Петров"
    assert data(hr_client.get("/api/onboarding/plans?q=Несуществующий"))["total"] == 0
    assert data(hr_client.get("/api/onboarding/plans?page=2&per_page=1"))["items"] == []


def test_migration_preserves_existing_data():
    migration = importlib.import_module("migrations.versions.0016_onboarding")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE companies (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE employments (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO companies VALUES (1)")
        conn.exec_driver_sql("INSERT INTO employments VALUES (1)")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM onboarding_columns").scalar() == 6
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM onboarding_plans").scalar() == 0
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM employments").scalar() == 1
            migration.downgrade()
            migration.upgrade()
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM onboarding_columns").scalar() == 6


def test_list_queries_do_not_grow_per_row_or_cell(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    data(patch_cell(hr_client, plan, column, planned_date="2026-10-01"))
    with hr_client.application.app_context():
        engine = db.engine
        def count_queries():
            statements = []
            def record(conn, cursor, statement, parameters, context, executemany):
                if statement.lstrip().upper().startswith("SELECT"):
                    statements.append(statement)
            db.session.expire_all()
            sa.event.listen(engine, "before_cursor_execute", record)
            try:
                data(hr_client.get("/api/onboarding/plans"))
            finally:
                sa.event.remove(engine, "before_cursor_execute", record)
            return len(statements)
        before = count_queries()
        for i in range(12):
            eid = employee(seed_company.id, f"Сотрудник {i}")
            db.session.add(OnboardingPlan(employment_id=eid))
        db.session.commit()
        after = count_queries()
        assert after == before


def test_csrf_required_for_new_routes(hr_client):
    app = hr_client.application
    app.config["TESTING"] = False
    try:
        response = hr_client.post("/api/onboarding/columns", json={"title": "Отдел", "field_type": "text"})
        assert response.status_code == 403
        token = data(hr_client.get("/api/csrf"))["csrf_token"]
        data(hr_client.post("/api/onboarding/columns", headers={"X-CSRF-Token": token},
                            json={"title": "Отдел", "field_type": "text"}), 201)
    finally:
        app.config["TESTING"] = True


@pytest.mark.parametrize("kind", ["stage", "checkbox"])
def test_exemption_transitions_and_per_employee_scope(hr_client, seed_company, kind):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    extra = {"planned_date": "2020-01-01", "completed_date": "2026-09-22"} if kind == "stage" else {}
    done = data(patch_cell(hr_client, plan, column, is_completed=True, **extra))
    assert done["is_completed"] is True
    if kind == "checkbox":
        assert done["planned_date"] is None and done["completed_date"] is None
    exempt = data(patch_cell(hr_client, plan, column, version=done["version"], is_not_required=True))
    assert exempt["is_not_required"] is True and exempt["is_completed"] is False
    assert exempt["completed_date"] is None
    assert exempt["planned_date"] == extra.get("planned_date")
    assert data(hr_client.get(f'/api/onboarding/plans/{plan["id"]}'))["cells"][str(column["id"])]["is_not_required"] is True
    with hr_client.application.app_context():
        other_id = employee(seed_company.id, "Другой сотрудник")
    other = data(hr_client.post("/api/onboarding/plans", json={"employment_id": other_id}), 201)
    assert other["cells"] == {}
    pending = data(patch_cell(hr_client, plan, column, version=exempt["version"], is_not_required=False))
    assert pending["is_completed"] is False and pending["completed_date"] is None
    exempt = data(patch_cell(hr_client, plan, column, version=pending["version"], is_not_required=True))
    dates = {"completed_date": "2026-09-22"} if kind == "stage" else {}
    done = data(patch_cell(hr_client, plan, column, version=exempt["version"], is_completed=True, **dates))
    assert done["is_completed"] and not done["is_not_required"]
    with hr_client.application.app_context():
        logs = AuditLog.query.filter_by(entity_type="onboarding_cell").order_by(AuditLog.id).all()
        assert logs[1].old_value["is_completed"] is True
        assert logs[1].new_value["is_not_required"] is True
        assert logs[1].old_value["completed_date"] == extra.get("completed_date")


@pytest.mark.parametrize("kind,payload", [
    ("checkbox", {"planned_date": None}), ("checkbox", {"completed_date": "2026-09-22"}),
    ("checkbox", {"is_completed": True, "is_not_required": True}),
    ("stage", {"is_completed": True, "is_not_required": True, "completed_date": "2026-09-22"}),
    ("text", {"is_not_required": True}), ("date", {"is_not_required": True}),
    ("stage", {"is_not_required": "false"}),
])
def test_new_state_validation(hr_client, seed_company, kind, payload):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    assert patch_cell(hr_client, plan, column, **payload).status_code == 400


def test_exemption_blocks_type_change_and_respects_versions_archive(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id, "checkbox")
    cell = data(patch_cell(hr_client, plan, column, is_not_required=True))
    assert patch_cell(hr_client, plan, column, is_completed=True).status_code == 409
    url = f'/api/onboarding/columns/{column["id"]}'
    assert hr_client.patch(url, json={"version": 1, "field_type": "text"}).status_code == 400
    archived = data(hr_client.patch(url, json={"version": 1, "is_archived": True}))
    assert hr_client.patch(url, json={"version": archived["version"], "field_type": "stage"}).status_code == 400
    assert patch_cell(hr_client, plan, archived, version=cell["version"], clear=True).status_code == 409


@pytest.mark.parametrize("kind,values", [
    ("text", {"text_value": "Отдел"}), ("date", {"date_value": "2026-09-22"}),
    ("stage", {"is_completed": True, "planned_date": "2026-09-23", "completed_date": "2026-09-22"}),
    ("stage", {"is_not_required": True, "planned_date": "2026-09-23"}),
    ("checkbox", {"is_completed": True}), ("checkbox", {"is_not_required": True}),
])
def test_clear_cell_resets_values_keeps_identity_and_version(hr_client, seed_company, kind, values):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    original = data(patch_cell(hr_client, plan, column, **values))
    cleared = data(patch_cell(hr_client, plan, column, version=original["version"], clear=True))
    assert cleared["version"] > original["version"]
    assert all(cleared[key] is None for key in ["text_value", "date_value", "planned_date", "completed_date"])
    assert not cleared["is_completed"] and not cleared["is_not_required"]
    assert patch_cell(hr_client, plan, column, version=original["version"], **values).status_code == 409
    assert patch_cell(hr_client, plan, column, **values).status_code == 409
    again = data(patch_cell(hr_client, plan, column, version=cleared["version"], clear=True))
    assert again["version"] > cleared["version"]
    with hr_client.application.app_context():
        assert OnboardingPlan.query.count() == 1 and OnboardingColumn.query.count() == 1
        assert OnboardingCell.query.count() == 1
        log = AuditLog.query.filter_by(action="clear").order_by(AuditLog.id).first()
        for key, value in values.items():
            assert log.old_value[key] == value
    restored = data(patch_cell(hr_client, plan, column, version=again["version"], **values))
    for key, value in values.items():
        assert restored[key] == value


def test_clear_empty_cell_and_invalid_mixed_request(hr_client, seed_company):
    plan, column = setup_plan(hr_client, seed_company.id)
    assert patch_cell(hr_client, plan, column, clear=True, is_completed=True).status_code == 400
    cleared = data(patch_cell(hr_client, plan, column, clear=True))
    assert cleared["version"] > 0
    assert patch_cell(hr_client, plan, column, planned_date="2026-09-22").status_code == 409


def test_states_migration_preserves_values_and_guards_downgrade():
    original = importlib.import_module("migrations.versions.0016_onboarding")
    migration = importlib.import_module("migrations.versions.0017_onboarding_states")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE companies (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE employments (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO companies VALUES (1)")
        conn.exec_driver_sql("INSERT INTO employments VALUES (1)")
        with Operations.context(MigrationContext.configure(conn)):
            original.upgrade()
            conn.exec_driver_sql("INSERT INTO onboarding_plans (id, employment_id, created_at, updated_at) VALUES (1,1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
            conn.exec_driver_sql("INSERT INTO onboarding_cells (plan_id, column_id, planned_date, is_completed, completed_date, version, created_at, updated_at) VALUES (1,3,'2026-09-20',1,'2026-09-22',4,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
            before = conn.exec_driver_sql("SELECT planned_date, is_completed, completed_date, version FROM onboarding_cells").one()
            migration.upgrade()
            assert conn.exec_driver_sql("SELECT planned_date, is_completed, completed_date, version FROM onboarding_cells").one() == before
            assert conn.exec_driver_sql("SELECT is_not_required FROM onboarding_cells").scalar() == 0
            migration.downgrade()
            migration.upgrade()
            conn.exec_driver_sql("UPDATE onboarding_columns SET field_type='checkbox' WHERE id=4")
            with pytest.raises(RuntimeError, match="Откат запрещён"):
                migration.downgrade()
            conn.exec_driver_sql("UPDATE onboarding_columns SET field_type='stage' WHERE id=4")
            conn.exec_driver_sql("UPDATE onboarding_cells SET is_completed=0, completed_date=NULL, is_not_required=1")
            with pytest.raises(RuntimeError, match="Откат запрещён"):
                migration.downgrade()
            with pytest.raises(sa.exc.IntegrityError):
                conn.exec_driver_sql("UPDATE onboarding_cells SET is_completed=1 WHERE is_not_required=1")


@pytest.mark.parametrize("kind", ["stage", "checkbox"])
def test_in_progress_lifecycle_and_export(hr_client, seed_company, kind):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    extra = {"planned_date": "2020-01-01"} if kind == "stage" else {}
    working = data(patch_cell(hr_client, plan, column, is_in_progress=True, **extra))
    assert working["is_in_progress"] and not working["is_completed"] and not working["is_not_required"]
    assert working["completed_date"] is None
    assert data(hr_client.get("/api/onboarding/plans"))["items"][0]["cells"][str(column["id"])]["is_in_progress"]
    sheet = load_workbook(BytesIO(hr_client.get("/api/onboarding/export").data)).active
    assert sheet.cell(4, 2).value.startswith("В работе")
    assert hr_client.patch(f'/api/onboarding/columns/{column["id"]}', json={"version": column["version"], "field_type": "text"}).status_code == 400
    exempt = data(patch_cell(hr_client, plan, column, version=working["version"], is_not_required=True))
    assert not exempt["is_in_progress"] and exempt["is_not_required"]
    extra = {"completed_date": "2026-10-10"} if kind == "stage" else {}
    done = data(patch_cell(hr_client, plan, column, version=exempt["version"], is_completed=True, **extra))
    assert done["is_completed"] and not done["is_in_progress"] and not done["is_not_required"]
    restarted = data(patch_cell(hr_client, plan, column, version=done["version"], is_in_progress=True))
    assert restarted["completed_date"] is None and not restarted["is_completed"]
    cleared = data(patch_cell(hr_client, plan, column, version=restarted["version"], clear=True))
    assert not cleared["is_in_progress"]
    with hr_client.application.app_context():
        assert AuditLog.query.filter_by(entity_type="onboarding_cell").order_by(AuditLog.id).first().new_value["is_in_progress"]


@pytest.mark.parametrize("kind,payload", [
    ("stage", {"is_in_progress": True, "is_completed": True, "completed_date": "2026-10-10"}),
    ("checkbox", {"is_in_progress": True, "is_not_required": True}),
    ("text", {"is_in_progress": True}), ("date", {"is_in_progress": True}),
    ("stage", {"is_in_progress": "true"}),
])
def test_invalid_in_progress(hr_client, seed_company, kind, payload):
    plan, column = setup_plan(hr_client, seed_company.id, kind)
    assert patch_cell(hr_client, plan, column, **payload).status_code == 400


def test_curator_permissions_versions_and_tenant(hr_client, seed_company):
    plan, _ = setup_plan(hr_client, seed_company.id)
    assert plan["hire_date"] == "2020-01-01" and plan["curator_name"] is None and plan["version"] == 1
    url = f'/api/onboarding/plans/{plan["id"]}'
    updated = data(hr_client.patch(url, json={"version": 1, "curator_name": "  Петров Пётр  "}))
    assert updated["curator_name"] == "Петров Пётр" and updated["version"] == 2
    assert hr_client.patch(url, json={"version": 1, "curator_name": "Перезапись"}).status_code == 409
    assert hr_client.patch(url, json={"version": 2, "curator_name": "x" * 257}).status_code == 400
    cleared = data(hr_client.patch(url, json={"version": 2, "curator_name": " "}))
    assert cleared["curator_name"] is None
    with hr_client.application.app_context():
        log = AuditLog.query.filter_by(entity_type="onboarding_plan", action="update").first()
        assert log.old_value["curator_name"] is None and log.new_value["curator_name"] == "Петров Пётр"
        other = Company(name="Other")
        db.session.add(other)
        db.session.flush()
        employment_id = employee(other.id, "Другой")
        other_plan = OnboardingPlan(employment_id=employment_id)
        db.session.add(other_plan)
        db.session.commit()
        other_id = other_plan.id
    assert hr_client.patch(f'/api/onboarding/plans/{other_id}', json={"version": 1, "curator_name": "Чужой"}).status_code == 404
    with hr_client.application.app_context():
        user = User.query.filter_by(username="hr_user").one()
        viewer = Role(name=RoleName.VIEWER.value)
        db.session.add(viewer)
        db.session.flush()
        user.role_id = viewer.id
        user.full_name = "Иванов Иван"
        db.session.commit()
    assert hr_client.patch(url, json={"version": cleared["version"], "curator_name": "Запрет"}).status_code == 404


def test_cards_migration_preserves_data_and_guards_downgrade():
    first = importlib.import_module("migrations.versions.0016_onboarding")
    states = importlib.import_module("migrations.versions.0017_onboarding_states")
    cards = importlib.import_module("migrations.versions.0019_onboarding_cards")
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE companies (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE employments (id INTEGER PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO companies VALUES (1)")
        conn.exec_driver_sql("INSERT INTO employments VALUES (1)")
        with Operations.context(MigrationContext.configure(conn)):
            first.upgrade()
            states.upgrade()
            conn.exec_driver_sql("INSERT INTO onboarding_plans (id, employment_id, created_at, updated_at) VALUES (1,1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
            conn.exec_driver_sql("INSERT INTO onboarding_cells (plan_id,column_id,planned_date,is_completed,is_not_required,completed_date,version,created_at,updated_at) VALUES (1,3,'2026-09-20',1,0,'2026-09-22',4,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)")
            before = conn.exec_driver_sql("SELECT planned_date,is_completed,completed_date,version FROM onboarding_cells").one()
            cards.upgrade()
            assert conn.exec_driver_sql("SELECT planned_date,is_completed,completed_date,version FROM onboarding_cells").one() == before
            assert conn.exec_driver_sql("SELECT is_in_progress FROM onboarding_cells").scalar() == 0
            assert conn.exec_driver_sql("SELECT curator_name,version FROM onboarding_plans").one() == (None, 1)
            with pytest.raises(sa.exc.IntegrityError):
                conn.exec_driver_sql("UPDATE onboarding_cells SET is_in_progress=1")
            cards.downgrade()
            cards.upgrade()
            conn.exec_driver_sql("UPDATE onboarding_plans SET curator_name='Куратор'")
            with pytest.raises(RuntimeError, match="Откат запрещён"):
                cards.downgrade()
            conn.exec_driver_sql("UPDATE onboarding_plans SET curator_name=NULL")
            conn.exec_driver_sql("UPDATE onboarding_cells SET is_completed=0,completed_date=NULL,is_in_progress=1")
            with pytest.raises(RuntimeError, match="Откат запрещён"):
                cards.downgrade()


def test_onboarding_plan_join_uses_employee_not_curator(hr_client, seed_company):
    """Both onboarding endpoints must use employment_id, not curator_employment_id."""
    from app.services.onboarding import onboarding_plan_query

    plan, _ = setup_plan(hr_client, seed_company.id)
    with hr_client.application.app_context():
        sql = str(onboarding_plan_query(seed_company.id).statement)
        assert "onboarding_plans.employment_id = employments.id" in sql
    plans = data(hr_client.get("/api/onboarding/plans"))
    assert any(row["id"] == plan["id"] for row in plans["items"])
    detail = data(hr_client.get(f'/api/onboarding/plans/{plan["id"]}'))
    assert detail["id"] == plan["id"]
