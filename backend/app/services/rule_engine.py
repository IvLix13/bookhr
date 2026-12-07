"""Rule engine for automatic events."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Callable

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import (
    Contract,
    Employment,
    EmploymentStatus,
    Event,
    EventSource,
    EventStatus,
    EventStatusHistory,
    EventType,
    Passport,
    TenureAward,
)
from app.services.employees import get_active_contract, get_current_grade, get_current_name
from app.services.attestations import attestation_rule_keys, synchronize_attestation_events
from app.services.events import (
    record_event_created,
    refresh_overdue_events,
    transition_event_status,
)
from app.services.grades import compute_grade_eligibility
from app.services.passports import PASSPORT_PREP_MONTHS
from app.services.tenure import (
    ensure_tenure_awards,
    is_tenure_award_scheduled,
)
from app.utils.dates import MOSCOW, format_long_date_ru, subtract_months, today_moscow


RULE_VERSION = 1
OPEN_EVENT_STATUSES = {EventStatus.PLANNED.value, EventStatus.OVERDUE.value}

CONTRACT_RULE_PREFIX = "contract-renewal-report"
CONTRACT_EXPIRY_RULE_PREFIX = "contract-expiry"
GRADE_PREP_RULE_PREFIX = "grade-preparation"
GRADE_PROMOTION_RULE_PREFIX = "grade-promotion"
# Legacy prefix kept for backward compatibility with existing events.
LEGACY_GRADE_RULE_PREFIX = "grade-review"
PASSPORT_RULE_PREFIX = "passport-preparation"
PASSPORT_MANUAL_COMMENT = "Паспорт переведён в ручной режим"
TENURE_AWARD_RULE_PREFIX = "tenure-award"


def contract_rule_key(contract: Contract) -> str:
    return f"{CONTRACT_RULE_PREFIX}:{contract.id}:{contract.end_date.isoformat()}"


def contract_expiry_rule_key(contract: Contract) -> str:
    """Legacy key retained only to identify retired expiry events."""
    return f"{CONTRACT_EXPIRY_RULE_PREFIX}:{contract.id}:{contract.end_date.isoformat()}"


def is_contract_expiry_event(event: Event) -> bool:
    return event.source == EventSource.RULE.value and (
        bool(event.rule_key and event.rule_key.startswith(f"{CONTRACT_EXPIRY_RULE_PREFIX}:"))
        or (event.event_type == EventType.CONTRACT.value and event.reference_type == "contract")
    )


def retire_contract_expiry_events(company_id=None, employment_id=None) -> int:
    """Withdraw legacy automatic expiry markers, including completed ones."""
    from app.services.contracts import lock_employment_contracts
    from app.services.notifications import queue_notifications_for_event
    query = Event.query.filter(
        Event.source == EventSource.RULE.value,
        db.or_(Event.rule_key.like(f"{CONTRACT_EXPIRY_RULE_PREFIX}:%"),
               db.and_(Event.event_type == EventType.CONTRACT.value, Event.reference_type == "contract")),
    )
    if company_id is not None:
        query = query.filter(Event.company_id == company_id)
    if employment_id is not None:
        query = query.filter(Event.employment_id == employment_id)
    retired = 0
    locked = set()
    for event in query.order_by(Event.employment_id, Event.id).all():
        if event.employment_id is not None and event.employment_id not in locked:
            lock_employment_contracts(event.employment_id)
            locked.add(event.employment_id)
        db.session.refresh(event)
        if event.status != EventStatus.CANCELLED.value:
            transition_event_status(event, EventStatus.CANCELLED,
                                    "Мероприятие окончания договора больше не используется", force=True)
            retired += 1
        queue_notifications_for_event(event)
    return retired


def grade_preparation_rule_key(grade_history_id: int, eligible_date: date) -> str:
    return (
        f"{GRADE_PREP_RULE_PREFIX}:{grade_history_id}:{eligible_date.isoformat()}"
    )


def grade_promotion_rule_key(grade_history_id: int, eligible_date: date) -> str:
    return (
        f"{GRADE_PROMOTION_RULE_PREFIX}:{grade_history_id}:{eligible_date.isoformat()}"
    )


def grade_rule_key(grade_history_id: int, eligible_date: date) -> str:
    """Backward-compatible alias for promotion rule keys in tests."""
    return grade_promotion_rule_key(grade_history_id, eligible_date)


def is_grade_preparation_event(event: Event) -> bool:
    return bool(
        event.rule_key
        and event.rule_key.startswith(f"{GRADE_PREP_RULE_PREFIX}:")
    )


def is_grade_promotion_event(event: Event) -> bool:
    if not event.rule_key:
        return event.event_type == EventType.GRADE.value
    return event.rule_key.startswith(
        (f"{GRADE_PROMOTION_RULE_PREFIX}:", f"{LEGACY_GRADE_RULE_PREFIX}:")
    )


def is_contract_renewal_event(event: Event) -> bool:
    if event.event_type != EventType.REPORT.value:
        return False
    if event.rule_key and event.rule_key.startswith(f"{CONTRACT_RULE_PREFIX}:"):
        return True
    return event.reference_type == "contract"


def is_passport_preparation_event(event: Event) -> bool:
    if event.event_type != EventType.PASSPORT.value:
        return False
    if event.rule_key and event.rule_key.startswith(f"{PASSPORT_RULE_PREFIX}:"):
        return True
    return event.reference_type == "passport"


def is_tenure_award_event(event: Event) -> bool:
    if event.event_type != EventType.AWARD.value:
        return False
    if event.rule_key and event.rule_key.startswith(f"{TENURE_AWARD_RULE_PREFIX}:"):
        return True
    return event.reference_type == "tenure_award"


def passport_rule_key(passport: Passport) -> str:
    return f"{PASSPORT_RULE_PREFIX}:{passport.id}:{passport.valid_until.isoformat()}"


def tenure_award_rule_key(award: TenureAward) -> str:
    return (
        f"{TENURE_AWARD_RULE_PREFIX}:{award.id}:{award.milestone_years}"
    )


def tenure_award_event_date(milestone_date: date) -> date:
    """Use milestone date, or today when the milestone is already due (for calendar/upcoming)."""
    today = today_moscow()
    if milestone_date < today:
        return today
    return milestone_date


def _upsert_rule_event(
    company_id: int,
    employment_id: int,
    rule_key: str,
    title: str,
    event_type: EventType,
    event_date: date,
    description: str,
    reference_type: str,
    reference_id: int,
) -> Event | None:
    existing = Event.query.filter_by(rule_key=rule_key).first()
    if existing:
        if existing.status in {EventStatus.COMPLETED.value, EventStatus.CANCELLED.value}:
            return existing
        existing.title = title
        existing.description = description
        if not existing.manual_date:
            existing.event_date = event_date
        existing.employment_id = employment_id
        existing.reference_type = reference_type
        existing.reference_id = reference_id
        return existing

    event = Event(
        company_id=company_id,
        employment_id=employment_id,
        title=title,
        event_type=event_type.value,
        description=description,
        event_date=event_date,
        status=EventStatus.PLANNED.value,
        source=EventSource.RULE.value,
        rule_key=rule_key,
        rule_version=RULE_VERSION,
        reference_type=reference_type,
        reference_id=reference_id,
    )
    try:
        with db.session.begin_nested():
            db.session.add(event)
            db.session.flush()
            record_event_created(event, "Auto-created by rule engine")
    except IntegrityError:
        existing = Event.query.filter_by(rule_key=rule_key).first()
        if existing:
            return existing
        raise

    from app.services.notifications import queue_notifications_for_event

    queue_notifications_for_event(event)
    return event


def apply_manual_report_date(
    event: Event,
    report_date: date,
    *,
    contract: Contract | None = None,
) -> Event:
    """Set a report date and remember it so later recalculation keeps it."""
    if contract is None and event.reference_id:
        contract = db.session.get(Contract, event.reference_id)
    default_date = subtract_months(contract.end_date, 4) if contract else None
    previous_date = event.event_date
    event.event_date = report_date
    event.manual_date = default_date is None or report_date != default_date
    if event.status == EventStatus.COMPLETED.value:
        event.completed_at = datetime.combine(report_date, time(12, 0), tzinfo=MOSCOW)
    elif event.status == EventStatus.OVERDUE.value and event.event_date >= today_moscow():
        transition_event_status(event, EventStatus.PLANNED, "Date moved forward")
    if previous_date != report_date:
        from app.services.notifications import refresh_event_notifications
        refresh_event_notifications(event)
    return event


def apply_contract_report_date(contract: Contract, report_date: date) -> Event | None:
    event = find_contract_renewal_event(contract.id)
    if event is None:
        event = find_contract_renewal_event(contract.id, include_cancelled=True)
        if event is not None:
            transition_event_status(event, EventStatus.PLANNED, "Reopened")
    if event is None and contract.employment:
        process_contract_rules(contract.employment)
        event = find_contract_renewal_event(contract.id)
        if event is None:
            event = find_contract_renewal_event(contract.id, include_cancelled=True)
            if event is not None:
                transition_event_status(event, EventStatus.PLANNED, "Reopened")
    if event is None:
        return event
    if event.status not in OPEN_EVENT_STATUSES and event.status != EventStatus.COMPLETED.value:
        return event
    return apply_manual_report_date(event, report_date, contract=contract)


def find_contract_renewal_event(
    contract_id: int,
    *,
    include_cancelled: bool = False,
) -> Event | None:
    """Renewal report of a contract: the open one, otherwise the completed one.

    A completed report still has to be visible on the contracts screen so the
    date it was prepared on does not disappear once the work is done.
    """
    from app.services.contracts import renewal_for
    renewal = renewal_for(contract_id)
    if renewal and renewal.report_event_id:
        linked = db.session.get(Event, renewal.report_event_id)
        if linked and (include_cancelled or linked.status != "cancelled"):
            return linked
    query = Event.query.filter_by(
        reference_type="contract",
        reference_id=contract_id,
        event_type=EventType.REPORT.value,
    ).filter(Event.rule_key.like(f"{CONTRACT_RULE_PREFIX}:%"))

    open_event = (
        query.filter(Event.status.in_(list(OPEN_EVENT_STATUSES)))
        .order_by(Event.event_date.desc())
        .first()
    )
    if open_event:
        return open_event

    completed = (
        query.filter(Event.status == EventStatus.COMPLETED.value)
        .order_by(Event.event_date.desc())
        .first()
    )
    if completed or not include_cancelled:
        return completed

    return (
        query.filter(Event.status == EventStatus.CANCELLED.value)
        .order_by(Event.event_date.desc())
        .first()
    )


def _tenure_awards_by_years(awards: list[TenureAward]) -> dict[int, TenureAward]:
    return {award.milestone_years: award for award in awards}


def _scheduled_tenure_awards(
    person_id: int,
    company_id: int,
) -> list[TenureAward]:
    awards = ensure_tenure_awards(person_id, company_id)
    by_years = _tenure_awards_by_years(awards)
    return [
        award
        for award in awards
        if is_tenure_award_scheduled(award, by_years)
    ]


def _active_passport(employment: Employment) -> Passport | None:
    return (
        Passport.query.filter_by(person_id=employment.person_id, is_active=True)
        .order_by(Passport.valid_until.desc())
        .first()
    )


def _expected_rule_keys(employment: Employment) -> set[str]:
    keys: set[str] = set()
    if employment.attestation_date:
        keys.update(attestation_rule_keys(employment).values())

    from app.services.contracts import rule_contracts, renewal_for
    for contract in rule_contracts(employment):
        renewal = renewal_for(contract.id)
        if renewal:
            for event_id in (renewal.report_event_id, renewal.signing_event_id):
                event = db.session.get(Event, event_id) if event_id else None
                if event:
                    keys.add(event.rule_key)

    current = get_current_grade(employment)
    if current:
        eligibility = compute_grade_eligibility(employment)
        candidates = eligibility["next_grade_candidates"]
        eligible_date = eligibility["eligible_date"]
        if candidates and eligible_date:
            keys.add(grade_preparation_rule_key(current.id, eligible_date))
            keys.add(grade_promotion_rule_key(current.id, eligible_date))

    passport = _active_passport(employment)
    if passport and not passport.manual_status:
        keys.add(passport_rule_key(passport))

    for award in _scheduled_tenure_awards(employment.person_id, employment.company_id):
        keys.add(tenure_award_rule_key(award))

    return keys


def cancel_stale_rule_events(employment: Employment, keep_keys: set[str]) -> int:
    events = (
        Event.query.filter_by(
            employment_id=employment.id,
            source=EventSource.RULE.value,
        )
        .filter(Event.status.in_(list(OPEN_EVENT_STATUSES)))
        .all()
    )
    cancelled = 0
    for event in events:
        if event.rule_key in keep_keys:
            continue
        transition_event_status(
            event,
            EventStatus.CANCELLED,
            "Superseded by recalculation",
        )
        cancelled += 1
    return cancelled


def contract_signing_rule_key(contract: Contract) -> str:
    return f"contract-signing:{contract.id}:{contract.end_date.isoformat()}"


def process_contract_rules(employment: Employment) -> int:
    from app.models import ContractRenewal
    from app.services.contracts import rule_contracts, renewal_for, activate_signed_contracts, lock_employment_contracts
    from app.services.notifications import refresh_event_notifications, queue_notifications_for_event
    lock_employment_contracts(employment.id)
    retire_contract_expiry_events(employment_id=employment.id)
    activate_signed_contracts(employment)
    count = 0
    name = get_current_name(employment.person) or "Сотрудник"
    for contract in rule_contracts(employment):
        # Serialize initial process creation with completions and manual edits.
        from app.services.contracts import lock_contract
        contract = lock_contract(contract.id)
        renewal = renewal_for(contract.id)
        if renewal is None:
            renewal = ContractRenewal(source_contract_id=contract.id, source_end_date=contract.end_date)
            db.session.add(renewal)
            db.session.flush()
        report = db.session.get(Event, renewal.report_event_id) if renewal.report_event_id else None
        if report is None:
            report = _upsert_rule_event(employment.company_id, employment.id,
                contract_rule_key(contract), f"Подготовить рапорт на продление Договора: {name}",
                EventType.REPORT, subtract_months(contract.end_date, 4),
                f"Договор истекает {format_long_date_ru(contract.end_date)}", "contract", contract.id)
            renewal.report_event_id = report.id
        previous_report_date = report.event_date
        if report.status in OPEN_EVENT_STATUSES:
            report.title = f"Подготовить рапорт на продление Договора: {name}"
            report.description = f"Договор истекает {format_long_date_ru(contract.end_date)}"
            if not report.manual_date:
                report.event_date = subtract_months(contract.end_date, 4)
            if report.status == "overdue" and report.event_date >= today_moscow():
                transition_event_status(report, EventStatus.PLANNED, "Date moved forward")
        signing = db.session.get(Event, renewal.signing_event_id) if renewal.signing_event_id else None
        if signing is None:
            signing = _upsert_rule_event(employment.company_id, employment.id,
                contract_signing_rule_key(contract), f"Подписание договора: {name}",
                EventType.CONTRACT_SIGNING, contract.end_date,
                "Срок нового договора задаётся в подготовке рапорта", "contract", contract.id)
            renewal.signing_event_id = signing.id
        previous_signing_date = signing.event_date
        if signing.status in OPEN_EVENT_STATUSES:
            signing.title = f"Подписание договора: {name}"
            signing.event_date = contract.end_date
            if signing.status == "overdue" and signing.event_date >= today_moscow():
                transition_event_status(signing, EventStatus.PLANNED, "Date moved forward")
        renewal.source_end_date = contract.end_date
        for event, previous_date in ((report, previous_report_date), (signing, previous_signing_date)):
            if event.event_date != previous_date:
                refresh_event_notifications(event)
            else:
                queue_notifications_for_event(event)
        count += 2
    return count


def _release_cancelled_rule_key(rule_key: str, *, keep_event_id: int | None = None) -> None:
    existing = Event.query.filter_by(rule_key=rule_key).first()
    if (
        existing
        and existing.id != keep_event_id
        and existing.status == EventStatus.CANCELLED.value
    ):
        existing.rule_key = f"{rule_key}:archived:{existing.id}"
        db.session.flush()


def _find_grade_rule_event(
    employment_id: int,
    prefix: str,
    grade_history_id: int,
    statuses: set[str],
) -> Event | None:
    return (
        Event.query.filter(
            Event.employment_id == employment_id,
            Event.source == EventSource.RULE.value,
            Event.rule_key.like(f"{prefix}:{grade_history_id}:____-__-__"),
            Event.status.in_(list(statuses)),
        )
        .order_by(Event.id.desc())
        .first()
    )


def _retarget_or_upsert_grade_event(
    *,
    employment: Employment,
    grade_history_id: int,
    prefix: str,
    rule_key: str,
    title: str,
    event_date: date,
    description: str,
    clamp_past_to_today: bool = False,
) -> Event | None:
    today = today_moscow()
    if clamp_past_to_today and event_date < today:
        event_date = today

    completed = _find_grade_rule_event(
        employment.id,
        prefix,
        grade_history_id,
        {EventStatus.COMPLETED.value},
    )
    if completed:
        return completed

    existing = _find_grade_rule_event(
        employment.id,
        prefix,
        grade_history_id,
        OPEN_EVENT_STATUSES,
    )
    if existing:
        _release_cancelled_rule_key(rule_key, keep_event_id=existing.id)
        existing.title = title
        existing.description = description
        existing.rule_key = rule_key
        if not existing.manual_date:
            existing.event_date = event_date
        existing.reference_type = "employee_grade_history"
        existing.reference_id = grade_history_id
        if existing.status == EventStatus.OVERDUE.value and existing.event_date >= today:
            transition_event_status(existing, EventStatus.PLANNED, "Date moved forward")
        return existing

    return _upsert_rule_event(
        company_id=employment.company_id,
        employment_id=employment.id,
        rule_key=rule_key,
        title=title,
        event_type=EventType.GRADE,
        event_date=event_date,
        description=description,
        reference_type="employee_grade_history",
        reference_id=grade_history_id,
    )


def process_grade_rules(employment: Employment) -> int:
    current = get_current_grade(employment)
    if not current:
        return 0

    eligibility = compute_grade_eligibility(employment)
    candidates = eligibility["next_grade_candidates"]
    eligible_date = eligibility["eligible_date"]
    if not candidates or not eligible_date:
        return 0

    prep_date = subtract_months(eligible_date, 1)
    name = get_current_name(employment.person) or "Сотрудник"
    candidate_names = ", ".join(grade.name for grade in candidates)
    description = (
        f"Доступны грейды «{candidate_names}» с {format_long_date_ru(eligible_date)}"
    )
    _retarget_or_upsert_grade_event(
        employment=employment,
        grade_history_id=current.id,
        prefix=GRADE_PREP_RULE_PREFIX,
        rule_key=grade_preparation_rule_key(current.id, eligible_date),
        title=f"Подготовить документы на повышение грейда: {name}",
        event_date=prep_date,
        description=description,
        clamp_past_to_today=True,
    )
    _retarget_or_upsert_grade_event(
        employment=employment,
        grade_history_id=current.id,
        prefix=GRADE_PROMOTION_RULE_PREFIX,
        rule_key=grade_promotion_rule_key(current.id, eligible_date),
        title=f"Повышение грейда: {name}",
        event_date=eligible_date,
        description=description,
    )
    return 2


def process_passport_rules(employment: Employment) -> int:
    passport = _active_passport(employment)
    if not passport:
        return 0

    from app.services.notifications import refresh_event_notifications

    related = Event.query.filter_by(
        company_id=employment.company_id, employment_id=employment.id,
        source=EventSource.RULE.value, reference_type="passport", reference_id=passport.id,
    )
    if passport.manual_status:
        for event in related.filter(Event.status.in_(list(OPEN_EVENT_STATUSES))).all():
            transition_event_status(event, EventStatus.CANCELLED, PASSPORT_MANUAL_COMMENT)
            refresh_event_notifications(event)
        return 0

    prep_date = subtract_months(passport.valid_until, PASSPORT_PREP_MONTHS)
    name = get_current_name(employment.person) or "Сотрудник"
    key = passport_rule_key(passport)
    existing = Event.query.filter_by(rule_key=key).first()
    if not existing:
        existing = related.filter(Event.status.in_(list(OPEN_EVENT_STATUSES))).order_by(Event.id.desc()).first()
    # Resume only events suspended by this workflow. A user's explicit
    # cancellation and completed history must survive recalculation.
    if not existing:
        for candidate in related.filter_by(status=EventStatus.CANCELLED.value).order_by(Event.id.desc()).all():
            history = EventStatusHistory.query.filter_by(event_id=candidate.id).order_by(EventStatusHistory.id.desc()).first()
            if history and history.comment == PASSPORT_MANUAL_COMMENT:
                existing = candidate
                break
    if existing:
        history = EventStatusHistory.query.filter_by(event_id=existing.id).order_by(EventStatusHistory.id.desc()).first()
        if existing.status == EventStatus.CANCELLED.value and history and history.comment == PASSPORT_MANUAL_COMMENT:
            transition_event_status(existing, EventStatus.PLANNED, "Возврат к автоматическому расчёту паспорта")
        if existing.status not in OPEN_EVENT_STATUSES:
            return 0
        old_date = existing.event_date
        existing.rule_key = key
        existing.event_date = prep_date
        existing.manual_date = False
        if existing.status == EventStatus.OVERDUE.value and prep_date >= today_moscow():
            transition_event_status(existing, EventStatus.PLANNED, "Date moved forward")
        if old_date != prep_date:
            refresh_event_notifications(existing)

    event = _upsert_rule_event(
        company_id=employment.company_id,
        employment_id=employment.id,
        rule_key=key,
        title=f"Подготовка документов для паспорта: {name}",
        event_type=EventType.PASSPORT,
        event_date=prep_date,
        description=f"Паспорт действителен до {format_long_date_ru(passport.valid_until)}",
        reference_type="passport",
        reference_id=passport.id,
    )
    # Requeue a resumed event even when its date stayed the same.
    if event:
        from app.services.notifications import queue_notifications_for_event
        queue_notifications_for_event(event)
    return 1


def process_tenure_rules(employment: Employment) -> int:
    created = 0
    name = get_current_name(employment.person) or "Сотрудник"
    for award in _scheduled_tenure_awards(employment.person_id, employment.company_id):
        _upsert_rule_event(
            company_id=employment.company_id,
            employment_id=employment.id,
            rule_key=tenure_award_rule_key(award),
            title=f"Поощрение за {award.milestone_years} лет: {name}",
            event_type=EventType.AWARD,
            event_date=tenure_award_event_date(award.milestone_date),
            description=(
                f"Плановая дата по суммарному стажу: {format_long_date_ru(award.milestone_date)}."
            ),
            reference_type="tenure_award",
            reference_id=award.id,
        )
        created += 1
    return created


# Registry of rule processors keyed by stats field name.
RULE_PROCESSORS: list[tuple[str, Callable[[Employment], int]]] = [
    ("attestations", synchronize_attestation_events),
    ("contracts", process_contract_rules),
    ("grades", process_grade_rules),
    ("passports", process_passport_rules),
    ("tenure", process_tenure_rules),
]


def recalculate_employment_events(employment: Employment) -> dict[str, int]:
    """Create/update current rule events and cancel superseded open ones."""
    retired = retire_contract_expiry_events(employment_id=employment.id)
    if employment.status != EmploymentStatus.ACTIVE.value:
        cancelled = cancel_stale_rule_events(employment, set())
        return {
            "attestations": 0,
            "contracts": 0,
            "grades": 0,
            "passports": 0,
            "tenure": 0,
            "cancelled": cancelled + retired,
        }

    stats = {name: processor(employment) for name, processor in RULE_PROCESSORS}
    stats["cancelled"] = retired + cancel_stale_rule_events(
        employment,
        _expected_rule_keys(employment),
    )
    return stats


def run_rule_engine(company_id: int | None = None) -> dict[str, int]:
    # Retire markers of dismissed employees and old historical contracts too.
    retired = retire_contract_expiry_events(company_id=company_id)
    query = Employment.query.filter_by(status=EmploymentStatus.ACTIVE.value)
    if company_id:
        query = query.filter_by(company_id=company_id)

    stats = {
        "attestations": 0,
        "contracts": 0,
        "grades": 0,
        "passports": 0,
        "tenure": 0,
        "cancelled": retired,
    }
    for employment in query.all():
        result = recalculate_employment_events(employment)
        for key, value in result.items():
            stats[key] = stats.get(key, 0) + value

    refresh_overdue_events(company_id)
    return stats

