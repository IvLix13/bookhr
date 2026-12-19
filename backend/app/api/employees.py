"""Employees API."""

from __future__ import annotations

from datetime import date
from typing import Any

from flask import request
from flask_login import login_required
from sqlalchemy import func

from app.api.helpers import (
    api_response,
    get_json,
    apply_employment_name_search,
    apply_sort,
    join_active_contract,
    join_active_passport,
    join_current_grade_history,
    join_current_person_name,
    join_current_position,
    join_person,
    load_schema,
    paginate_query,
    paginate_sequence,
    parse_pagination_args,
    parse_search_q,
    parse_sort_args,
    require_roles,
    sort_sequence_with_nulls_last,
)
from app.api.onboarding import transaction
from app.services.onboarding import EmployeeDeleteSchema

from app.api.schemas import (
    CreateEmployeeSchema,
    DismissEmployeeSchema,
    RehireEmployeeSchema,
    UpdateEmployeeSchema,
)
from app.api.serializers import employment_to_dict
from app.extensions import db
from app.models import (
    Contract,
    EmployeeGradeHistory,
    Employment,
    EmploymentStatus,
    Passport,
    Person,
    PersonNameHistory,
    PositionHistory,
    RoleName,
)
from app.services.employees import (
    create_person_with_employment,
    delete_employment,
    dismiss_employment,
    get_current_grade,
    get_current_name,
    get_current_position,
    rehire_person,
    save_employment_periods_from_form,
    sync_active_contract,
    sync_actual_grade,
    sync_passport,
    update_person_name,
    update_position,
    update_staff_directory_fields,
)
from app.services.events import refresh_overdue_events
from app.services.grades import compute_grade_eligibility, sync_current_grade_education
from app.services.rule_engine import recalculate_employment_events
from app.services.tenure import (
    MAX_EMPLOYMENT_PERIODS,
    count_employment_periods,
    employment_periods,
    ensure_tenure_awards,
    total_tenure_years,
)
from app.tenant import get_request_company_id
from app.utils.dates import today_moscow


def _parse_optional_date(value: Any) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _payload_has(payload: dict[str, Any], key: str) -> bool:
    return key in payload


EMPLOYEE_SORT_FIELDS = {
    "full_name": PersonNameHistory.full_name,
    "hire_date": Employment.hire_date,
    "status": Employment.status,
    "title": PositionHistory.title,
    "formal_department_short_name": func.coalesce(
        func.nullif(Employment.formal_department_short_name, ""),
        func.nullif(Employment.formal_department_name, ""),
    ),
    "education_status": Person.education_status,
    "contract_end": Contract.end_date,
    "grade_date": EmployeeGradeHistory.assigned_date,
    "passport": Passport.valid_until,
    "eligible_date": Employment.hire_date,
    "tenure_years": Employment.hire_date,
}

EMPLOYEE_COMPUTED_SORTS = frozenset({"eligible_date", "tenure_years"})


def _employee_computed_sort_value(employment: Employment, sort: str) -> int | float | None:
    if sort == "eligible_date":
        eligible_date = compute_grade_eligibility(employment)["eligible_date"]
        return eligible_date.toordinal() if eligible_date else None
    if sort == "tenure_years":
        return total_tenure_years(employment.person_id, employment.company_id)
    return None


def _apply_employee_list_sort_joins(query, sort: str):
    if sort == "full_name":
        return join_current_person_name(query)
    if sort == "title":
        return join_current_position(query)
    if sort == "education_status":
        return join_person(query)
    if sort == "contract_end":
        return join_active_contract(query)
    if sort == "grade_date":
        return join_current_grade_history(query)
    if sort == "passport":
        return join_active_passport(query)
    return query


def register_routes(bp):
    @bp.get("/employees")
    @login_required
    def list_employees():
        company_id = get_request_company_id()
        active_only = request.args.get("active_only", "true").lower() == "true"
        page, per_page = parse_pagination_args()
        q = parse_search_q()
        sort, direction = parse_sort_args(
            EMPLOYEE_SORT_FIELDS,
            default_field="hire_date",
            default_direction="desc",
        )

        query = Employment.query.filter_by(company_id=company_id)
        if active_only:
            query = query.filter_by(status=EmploymentStatus.ACTIVE.value)

        query = apply_employment_name_search(query, q)

        if sort in EMPLOYEE_COMPUTED_SORTS:
            employments = query.order_by(Employment.id).all()
            sort_sequence_with_nulls_last(
                employments,
                lambda employment: _employee_computed_sort_value(employment, sort),
                reverse=direction == "desc",
            )
            rows = [employment_to_dict(employment) for employment in employments]
            return api_response(paginate_sequence(rows, page, per_page))

        query = _apply_employee_list_sort_joins(query, sort)
        if sort == "formal_department_short_name":
            column = EMPLOYEE_SORT_FIELDS[sort]
            query = query.order_by(
                (column.asc() if direction == "asc" else column.desc()).nullslast(),
                Employment.id,
            )
        else:
            query = apply_sort(query, EMPLOYEE_SORT_FIELDS, sort, direction).order_by(Employment.id)

        return api_response(paginate_query(query, employment_to_dict, page, per_page))

    @bp.get("/employees/<int:employment_id>/periods")
    @login_required
    def employee_period_history(employment_id: int):
        employment = db.session.get(Employment, employment_id)
        if not employment or employment.company_id != get_request_company_id():
            return api_response(message="Not found", status=404)
        periods = employment_periods(employment.person_id, employment.company_id)
        return api_response([
            {
                "id": period.id,
                "hire_date": period.hire_date.isoformat(),
                "dismissal_date": period.dismissal_date.isoformat() if period.dismissal_date else None,
                "status": period.status,
            }
            for period in periods
        ])

    @bp.post("/employees")
    @require_roles(RoleName.ADMIN, RoleName.HR)
    def create_employee():
        payload = load_schema(CreateEmployeeSchema)
        company_id = get_request_company_id()
        hire_date = payload["hire_date"]
        periods = payload.get("periods")
        full_name = payload["full_name"].strip()

        person, employment = create_person_with_employment(
            company_id=company_id,
            full_name=full_name,
            hire_date=periods[0]["hire_date"] if periods else hire_date,
            title=(payload.get("title") or "Не указана").strip() or "Не указана",
            position_grade_id=payload.get("position_grade_id"),
            education_status=payload["education_status"],
        )
        if periods is not None:
            try:
                employment = save_employment_periods_from_form(
                    person, company_id, periods,
                    title=(payload.get("title") or "Не указана").strip() or "Не указана",
                    position_grade_id=payload.get("position_grade_id"),
                    require_existing_ids=False,
                )
            except ValueError as exc:
                db.session.rollback()
                return api_response(message=str(exc), status=400)

        position = get_current_position(employment)
        position.short_title = (payload.get("position_short_name") or "").strip() or None
        update_staff_directory_fields(employment, payload)
        tenure_awards = ensure_tenure_awards(person.id, company_id)
        received_dates = {
            10: payload.get("tenure_10_received_date"),
            15: payload.get("tenure_15_received_date"),
            20: payload.get("tenure_20_received_date"),
        }
        for award in tenure_awards:
            received_date = received_dates.get(award.milestone_years)
            if received_date is not None:
                award.is_received = True
                award.received_date = received_date

        sync_active_contract(
            employment,
            payload.get("contract_end"),
            term_years=payload.get("contract_term_years"),
        )
        sync_actual_grade(
            employment,
            payload.get("actual_grade_id"),
            payload.get("grade_date"),
        )
        sync_passport(person, payload.get("passport_until"))
        db.session.flush()
        if periods is not None:
            for historical in employment_periods(person.id, company_id):
                if historical.id != employment.id:
                    recalculate_employment_events(historical)
        recalculate_employment_events(employment)
        refresh_overdue_events(employment.company_id)
        db.session.commit()
        return api_response(employment_to_dict(employment), status=201)

    @bp.patch("/employees/<int:employment_id>")
    @require_roles(RoleName.ADMIN, RoleName.HR)
    def update_employee(employment_id: int):
        employment = db.session.get(Employment, employment_id)
        if not employment or employment.company_id != get_request_company_id():
            return api_response(message="Not found", status=404)

        payload = load_schema(UpdateEmployeeSchema)
        effective_date = payload.get("effective_date") or today_moscow()
        needs_recalc = False
        periods_changed = "periods" in payload

        if periods_changed:
            current_position = get_current_position(employment)
            try:
                employment = save_employment_periods_from_form(
                    employment.person,
                    employment.company_id,
                    payload["periods"],
                    title=(payload.get("title") or (current_position.title if current_position else "Не указана")).strip() or "Не указана",
                    position_grade_id=(
                        payload["position_grade_id"] if "position_grade_id" in payload
                        else (current_position.position_grade_id if current_position else None)
                    ),
                )
            except ValueError as exc:
                db.session.rollback()
                return api_response(message=str(exc), status=400)
            needs_recalc = True

        if _payload_has(payload, "full_name"):
            full_name = (payload.get("full_name") or "").strip()
            if full_name != get_current_name(employment.person):
                update_person_name(employment.person, full_name, effective_date)
                needs_recalc = True

        if any(key in payload for key in ("title", "position_grade_id", "position_short_name")):
            current_position = get_current_position(employment)
            title = payload.get("title")
            if title is None:
                title = current_position.title if current_position else "Не указана"
            position_grade_id = (
                payload.get("position_grade_id")
                if _payload_has(payload, "position_grade_id")
                else (current_position.position_grade_id if current_position else None)
            )
            update_position(
                employment,
                str(title).strip() or "Не указана",
                position_grade_id,
                effective_date,
                **({"short_title": (payload["position_short_name"] or "").strip() or None}
                   if "position_short_name" in payload else {}),
            )

        update_staff_directory_fields(employment, payload)

        if _payload_has(payload, "education_status"):
            education_status = payload["education_status"]
            employment.person.education_status = education_status
            if sync_current_grade_education(employment, education_status):
                needs_recalc = True

        if _payload_has(payload, "hire_date"):
            hire_date = payload.get("hire_date")
            if hire_date and hire_date != employment.hire_date:
                employment.hire_date = hire_date
                ensure_tenure_awards(employment.person_id, employment.company_id)
                needs_recalc = True

        if _payload_has(payload, "contract_end") or _payload_has(payload, "contract_term_years"):
            sync_active_contract(
                employment,
                payload.get("contract_end"),
                term_years=payload.get("contract_term_years"),
            )
            needs_recalc = True

        if _payload_has(payload, "actual_grade_id") or _payload_has(payload, "grade_date"):
            current_grade = get_current_grade(employment)
            grade_id = (
                payload.get("actual_grade_id")
                if _payload_has(payload, "actual_grade_id")
                else (current_grade.grade_id if current_grade else None)
            )
            grade_date = (
                payload.get("grade_date")
                if _payload_has(payload, "grade_date")
                else (current_grade.assigned_date if current_grade else None)
            )
            sync_actual_grade(employment, grade_id, grade_date)
            needs_recalc = True

        if _payload_has(payload, "passport_until"):
            sync_passport(
                employment.person,
                payload.get("passport_until"),
            )
            needs_recalc = True

        db.session.flush()
        if needs_recalc:
            if periods_changed:
                for historical in employment_periods(employment.person_id, employment.company_id):
                    if historical.id != employment.id:
                        recalculate_employment_events(historical)
            recalculate_employment_events(employment)
            refresh_overdue_events(employment.company_id)
        db.session.commit()
        return api_response(employment_to_dict(employment))

    @bp.delete("/employees/<int:employment_id>")
    @require_roles(RoleName.ADMIN, RoleName.HR)
    @transaction
    def delete_employee(employment_id: int):
        employment = db.session.get(Employment, employment_id)
        if not employment or employment.company_id != get_request_company_id():
            return api_response(message="Not found", status=404)
        payload = get_json()
        expected = EmployeeDeleteSchema().load(payload) if payload else None
        delete_employment(employment, onboarding_delete=expected)
        return api_response(message="Deleted")

    @bp.post("/employees/<int:employment_id>/dismiss")
    @require_roles(RoleName.ADMIN, RoleName.HR)
    def dismiss(employment_id: int):
        employment = db.session.get(Employment, employment_id)
        if not employment or employment.company_id != get_request_company_id():
            return api_response(message="Not found", status=404)

        payload = load_schema(DismissEmployeeSchema)
        dismiss_employment(
            employment,
            payload.get("dismissal_date") or today_moscow(),
            payload.get("reason"),
        )
        recalculate_employment_events(employment)
        refresh_overdue_events(employment.company_id)
        db.session.commit()
        return api_response(employment_to_dict(employment))

    @bp.post("/employees/<int:person_id>/rehire")
    @require_roles(RoleName.ADMIN, RoleName.HR)
    def rehire(person_id: int):
        from app.models import Person

        person = db.session.get(Person, person_id)
        if not person:
            return api_response(message="Not found", status=404)

        payload = load_schema(RehireEmployeeSchema)
        hire_date = payload["hire_date"]
        company_id = get_request_company_id()
        periods = count_employment_periods(person_id, company_id)
        if periods >= MAX_EMPLOYMENT_PERIODS:
            return api_response(
                message="Достигнут лимит периодов работы (не более 3)",
                status=400,
            )

        employment = rehire_person(
            person,
            company_id,
            hire_date,
            payload.get("title", "Не указана"),
            payload.get("position_grade_id"),
        )
        ensure_tenure_awards(person.id, company_id)
        sync_active_contract(
            employment,
            payload.get("contract_end"),
            term_years=payload.get("contract_term_years"),
        )
        sync_actual_grade(
            employment,
            payload.get("actual_grade_id"),
            payload.get("grade_date"),
        )
        sync_passport(person, payload.get("passport_until"))
        db.session.flush()
        recalculate_employment_events(employment)
        refresh_overdue_events(employment.company_id)
        db.session.commit()
        return api_response(employment_to_dict(employment), status=201)
