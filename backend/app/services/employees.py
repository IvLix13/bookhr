"""Employee service."""

from __future__ import annotations

import uuid
from datetime import date
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import Conflict

from app.extensions import db
from app.models import (
    Contract,
    EducationStatus,
    EmployeeGradeHistory,
    Employment,
    EmploymentStatus,
    Event,
    EventStatusHistory,
    GradeCatalog,
    NotificationDelivery,
    Passport,
    Person,
    PersonNameHistory,
    PositionHistory,
    Reward,
    TenureAward,
)
from app.services.audit import log_audit
from app.services.grades import assign_grade_to_employment
from app.services.tenure import (
    MAX_EMPLOYMENT_PERIODS,
    active_employment,
    employment_periods,
    ensure_tenure_awards,
)
from app.utils.dates import calculate_contract_start, today_moscow

_UNSET = object()


def get_current_name(person: Person) -> str | None:
    current = (
        PersonNameHistory.query.filter_by(person_id=person.id, valid_to=None)
        .order_by(PersonNameHistory.valid_from.desc())
        .first()
    )
    return current.full_name if current else None


def get_current_position(employment: Employment) -> PositionHistory | None:
    return (
        PositionHistory.query.filter_by(employment_id=employment.id, valid_to=None)
        .order_by(PositionHistory.valid_from.desc())
        .first()
    )


def get_current_grade(employment: Employment) -> EmployeeGradeHistory | None:
    return (
        EmployeeGradeHistory.query.filter_by(employment_id=employment.id, valid_to=None)
        .order_by(EmployeeGradeHistory.assigned_date.desc())
        .first()
    )


def get_active_passport(person: Person) -> Passport | None:
    return (
        Passport.query.filter_by(person_id=person.id, is_active=True)
        .order_by(Passport.valid_until.desc())
        .first()
    )


def get_active_contract(employment: Employment) -> Contract | None:
    from app.services.contracts import current_contract
    return current_contract(employment)


def create_person_with_employment(
    company_id: int,
    full_name: str,
    hire_date: date,
    title: str,
    position_grade_id: int | None = None,
    education_status: str = EducationStatus.UNKNOWN.value,
    person_uuid: uuid.UUID | None = None,
) -> tuple[Person, Employment]:
    person = Person(
        uuid=person_uuid or uuid.uuid4(),
        education_status=education_status,
    )
    db.session.add(person)
    db.session.flush()

    db.session.add(
        PersonNameHistory(
            person_id=person.id,
            full_name=full_name,
            valid_from=hire_date,
        )
    )

    employment = Employment(
        person_id=person.id,
        company_id=company_id,
        hire_date=hire_date,
        status=EmploymentStatus.ACTIVE.value,
    )
    db.session.add(employment)
    db.session.flush()

    db.session.add(
        PositionHistory(
            employment_id=employment.id,
            title=title,
            position_grade_id=position_grade_id,
            valid_from=hire_date,
        )
    )

    log_audit("create", "person", person.id, None, {"full_name": full_name})
    return person, employment


def update_person_name(person: Person, new_name: str, effective_date: date) -> None:
    person.staff_directory_checked_at = None
    current = (
        PersonNameHistory.query.filter_by(person_id=person.id, valid_to=None).first()
    )
    old_name = current.full_name if current else None
    if current:
        current.valid_to = effective_date
    db.session.add(
        PersonNameHistory(
            person_id=person.id,
            full_name=new_name,
            valid_from=effective_date,
        )
    )
    log_audit(
        "update",
        "person_name",
        person.id,
        {"full_name": old_name},
        {"full_name": new_name},
    )


def update_position(
    employment: Employment,
    title: str,
    position_grade_id: int | None,
    effective_date: date,
    *,
    short_title: str | None | object = _UNSET,
) -> None:
    current = get_current_position(employment)
    if short_title is _UNSET:
        short_title = current.short_title if current else None
    if current and (
        current.title == title
        and current.short_title == short_title
        and current.position_grade_id == position_grade_id
    ):
        return
    old = {"title": current.title, "short_title": current.short_title} if current else None
    if current:
        current.valid_to = effective_date
    db.session.add(
        PositionHistory(
            employment_id=employment.id,
            title=title,
            short_title=short_title,
            position_grade_id=position_grade_id,
            valid_from=effective_date,
        )
    )
    log_audit("update", "position", employment.id, old, {"title": title, "short_title": short_title})


def update_staff_directory_fields(employment: Employment, payload: dict) -> None:
    """Manual card updates; omitted fields never clear directory values."""
    person = employment.person
    before, after = {}, {}
    for owner, names in (
        (person, ("cardnumber", "fio_short")),
        (employment, ("formal_department_short_name", "formal_department_name")),
    ):
        for name in names:
            if name not in payload:
                continue
            value = (payload[name] or "").strip() or None
            old = getattr(owner, name)
            if old == value:
                continue
            if name == "cardnumber":
                with db.session.no_autoflush:
                    taken = Person.query.filter(Person.cardnumber == value, Person.id != person.id).first() if value else None
                if taken:
                    raise Conflict("Номер карточки уже связан с другим сотрудником")
                try:
                    with db.session.begin_nested():
                        person.cardnumber = value
                        db.session.flush()
                except IntegrityError as exc:
                    raise Conflict("Номер карточки уже связан с другим сотрудником") from exc
                person.staff_directory_checked_at = None
            else:
                setattr(owner, name, value)
            before[name], after[name] = old, value
    if after:
        log_audit("update", "staff_directory_fields", employment.id, before, after)


def dismiss_employment(
    employment: Employment,
    dismissal_date: date,
    reason: str | None = None,
) -> None:
    employment.status = EmploymentStatus.DISMISSED.value
    employment.dismissal_date = dismissal_date
    employment.dismissal_reason = reason
    db.session.flush()
    ensure_tenure_awards(employment.person_id, employment.company_id)
    log_audit(
        "dismiss",
        "employment",
        employment.id,
        {"status": EmploymentStatus.ACTIVE.value},
        {"status": EmploymentStatus.DISMISSED.value},
    )


def sync_active_contract(
    employment: Employment,
    end_date: date | None = None,
    term_years: float | None = None,
) -> Contract | None:
    """Apply HR-entered contract end date and term to the active contract."""
    # Serialize creation/clearing with direct creation and signing for this employee.
    from app.services.contracts import lock_employment_contracts
    lock_employment_contracts(employment.id)
    contract = get_active_contract(employment)
    has_end = end_date is not None
    has_term = term_years is not None

    if not has_end and not has_term:
        if contract:
            from app.services.contracts import renewal_for, ContractConflict
            from app.models import ContractRenewal
            renewal = renewal_for(contract.id)
            if (renewal and renewal.result_contract_id) or ContractRenewal.query.filter_by(result_contract_id=contract.id).first():
                raise ContractConflict("Нельзя убрать договор из подписанной цепочки")
            contract.is_active = False
        return None

    if not has_end or not has_term:
        raise ValueError("Укажите срок договора и дату окончания")

    if contract:
        from app.services.contracts import lock_contract, update_period
        contract = lock_contract(contract.id)
        update_period(contract, end_date, term_years)
        contract.is_active = True
        return contract

    from app.services.contracts import has_pending_contract, ContractConflict
    if has_pending_contract(employment):
        raise ContractConflict("У сотрудника уже есть подписанный следующий договор")
    new_contract = Contract(
        employment_id=employment.id,
        start_date=calculate_contract_start(end_date, term_years),
        end_date=end_date,
        term_years=term_years,
        is_active=True,
    )
    db.session.add(new_contract)
    return new_contract


def sync_actual_grade(
    employment: Employment,
    grade_id: int | None,
    grade_date: date | None,
) -> None:
    current = get_current_grade(employment)
    if grade_id is None or grade_date is None:
        if current:
            current.valid_to = today_moscow()
        return

    if current and current.grade_id == grade_id:
        was_rank_entry = current.rank_started_at == current.assigned_date
        current.assigned_date = grade_date
        if was_rank_entry:
            current.rank_started_at = grade_date
        return

    grade = db.session.get(GradeCatalog, grade_id)
    if not grade:
        raise ValueError("Grade not found")
    assign_grade_to_employment(
        employment,
        grade,
        grade_date,
    )


def sync_passport(person: Person, passport_until: date | None) -> None:
    passport = get_active_passport(person)
    if passport_until is None:
        if passport:
            passport.is_active = False
        return

    if passport:
        if passport.valid_until != passport_until:
            # Legacy employee/import forms specify expiry, not the issue date.
            passport.valid_from = None
        passport.valid_until = passport_until
        passport.is_active = True
        return

    db.session.add(
        Passport(
            person_id=person.id,
            valid_until=passport_until,
            is_active=True,
        )
    )


def delete_employment(employment: Employment, onboarding_delete=None) -> None:
    """Hard-delete employment and orphaned person records."""
    from app.models.onboarding import OnboardingPlan

    plan = OnboardingPlan.query.filter_by(employment_id=employment.id).first()
    if plan:
        if onboarding_delete is None:
            raise ValueError("Нельзя удалить сотрудника с планом обучения. Можно оформить увольнение.")
        from app.services.onboarding import delete_plan
        delete_plan(plan, onboarding_delete)
    elif onboarding_delete is not None:
        from werkzeug.exceptions import Conflict
        raise Conflict("План уже удалён. Обновите список сотрудников.")
    from app.models import User
    User.query.filter_by(employment_id=employment.id).update({"employment_id": None})
    employment_id = employment.id
    person = employment.person
    person_id = person.id
    company_id = employment.company_id

    from app.models import ContractRenewal
    contract_ids = db.session.query(Contract.id).filter_by(employment_id=employment.id)
    ContractRenewal.query.filter(ContractRenewal.source_contract_id.in_(contract_ids)).delete(synchronize_session=False)
    event_ids = [
        event.id
        for event in Event.query.filter_by(employment_id=employment_id).all()
    ]
    if event_ids:
        NotificationDelivery.query.filter(
            NotificationDelivery.event_id.in_(event_ids)
        ).delete(synchronize_session=False)
        EventStatusHistory.query.filter(
            EventStatusHistory.event_id.in_(event_ids)
        ).delete(synchronize_session=False)
        Event.query.filter(Event.id.in_(event_ids)).delete(synchronize_session=False)

    Contract.query.filter_by(employment_id=employment_id).delete(synchronize_session=False)
    EmployeeGradeHistory.query.filter_by(employment_id=employment_id).delete(
        synchronize_session=False
    )
    Reward.query.filter_by(employment_id=employment_id).delete(synchronize_session=False)
    PositionHistory.query.filter_by(employment_id=employment_id).delete(
        synchronize_session=False
    )
    # Onboarding's snapshot may have loaded these collections. Bulk DELETE does
    # not update them; reload before ORM deletes the parent to avoid NULLing
    # foreign keys on already deleted history rows.
    db.session.expire(employment, ["position_history", "contracts", "grade_history", "rewards", "events"])
    db.session.delete(employment)
    db.session.flush()

    remaining_in_company = Employment.query.filter_by(
        person_id=person_id,
        company_id=company_id,
    ).count()
    if remaining_in_company:
        ensure_tenure_awards(person_id, company_id)
        current = active_employment(person_id, company_id)
        if current:
            from app.services.events import refresh_overdue_events
            from app.services.rule_engine import recalculate_employment_events

            recalculate_employment_events(current)
            refresh_overdue_events(company_id)
    else:
        TenureAward.query.filter_by(
            person_id=person_id,
            company_id=company_id,
        ).delete(synchronize_session=False)

    remaining = Employment.query.filter_by(person_id=person_id).count()
    if remaining == 0:
        TenureAward.query.filter_by(person_id=person_id).delete(synchronize_session=False)
        Passport.query.filter_by(person_id=person_id).delete(synchronize_session=False)
        PersonNameHistory.query.filter_by(person_id=person_id).delete(
            synchronize_session=False
        )
        db.session.expire(person, ["employments", "name_history", "passports", "tenure_awards"])
        db.session.delete(person)

    log_audit("delete", "employment", employment_id, {"person_id": person_id}, None)


def rehire_person(
    person: Person,
    company_id: int,
    hire_date: date,
    title: str,
    position_grade_id: int | None = None,
) -> Employment:
    previous = (
        PositionHistory.query.join(Employment)
        .filter(Employment.person_id == person.id, Employment.company_id == company_id)
        .order_by(PositionHistory.valid_from.desc(), PositionHistory.id.desc())
        .first()
    )
    person.staff_directory_checked_at = None
    employment = Employment(
        person_id=person.id,
        company_id=company_id,
        hire_date=hire_date,
        status=EmploymentStatus.ACTIVE.value,
    )
    db.session.add(employment)
    db.session.flush()
    db.session.add(
        PositionHistory(
            employment_id=employment.id,
            title=title,
            short_title=previous.short_title if previous else None,
            position_grade_id=position_grade_id,
            valid_from=hire_date,
        )
    )
    log_audit("rehire", "employment", employment.id, None, {"hire_date": str(hire_date)})
    return employment


def save_employment_periods_from_form(
    person: Person,
    company_id: int,
    periods: list[dict],
    *,
    title: str,
    position_grade_id: int | None = None,
    require_existing_ids: bool = True,
) -> Employment:
    """Validate and save a person's periods without replacing saved employment identities."""
    existing = employment_periods(person.id, company_id)
    if not existing:
        raise ValueError("Не найдено трудоустройство сотрудника")
    if not 1 <= len(periods) <= MAX_EMPLOYMENT_PERIODS:
        raise ValueError("Можно указать от 1 до 3 периодов работы")
    if len(periods) < len(existing):
        raise ValueError("Сохранённые периоды нельзя удалить из карточки сотрудника")

    previous_dismissal = None
    pairs: list[tuple[date, date | None]] = []
    for index, period in enumerate(periods):
        number = index + 1
        hire = period["hire_date"]
        dismissal = period.get("dismissal_date")
        if hire is None:
            raise ValueError(f"Укажите начало работы периода {number}")
        if index < len(existing):
            if require_existing_ids and period.get("id") != existing[index].id:
                raise ValueError("История периодов изменилась. Обновите карточку сотрудника")
            if not require_existing_ids and period.get("id") is not None:
                raise ValueError("При создании сотрудника ID периодов указывать нельзя")
        elif period.get("id") is not None:
            raise ValueError("Новый период не должен содержать ID")

        if dismissal is not None and dismissal < hire:
            raise ValueError(f"Увольнение периода {number} не может быть раньше начала")
        if index > 0 and (previous_dismissal is None or hire <= previous_dismissal):
            raise ValueError(f"Начало периода {number} должно быть позже увольнения предыдущего")
        if index < len(periods) - 1 and dismissal is None:
            raise ValueError(f"Укажите увольнение периода {number} перед следующим периодом")
        previous_dismissal = dismissal
        pairs.append((hire, dismissal))

    return sync_employment_periods_from_import(
        person,
        company_id,
        pairs,
        title=title,
        position_grade_id=position_grade_id,
    )


def sync_employment_periods_from_import(
    person: Person,
    company_id: int,
    periods: list[tuple[date, date | None]],
    *,
    title: str,
    position_grade_id: int | None = None,
) -> Employment:
    """Create or update up to three employment periods from import data."""
    if not periods:
        raise ValueError("Не указаны периоды работы")
    if len(periods) > MAX_EMPLOYMENT_PERIODS:
        raise ValueError("Можно указать не более 3 периодов работы")

    existing = employment_periods(person.id, company_id)
    if not existing:
        raise ValueError("Не найдено трудоустройство для синхронизации периодов")
    if len(existing) > len(periods):
        raise ValueError(
            "Импорт не удаляет ранее заведённые периоды работы — укажите все периоды"
        )

    for index, (hire, dismissal) in enumerate(periods):
        if hire is None:
            raise ValueError(f"Для периода {index + 1} укажите дату начала работы")

        if index < len(existing):
            employment = existing[index]
        else:
            employment = rehire_person(
                person,
                company_id,
                hire,
                title,
                position_grade_id,
            )
            existing.append(employment)

        employment.hire_date = hire
        if dismissal is not None:
            employment.status = EmploymentStatus.DISMISSED.value
            employment.dismissal_date = dismissal
        else:
            employment.status = EmploymentStatus.ACTIVE.value
            employment.dismissal_date = None
            employment.dismissal_reason = None

    active = active_employment(person.id, company_id)
    if active:
        return active
    return existing[-1]

