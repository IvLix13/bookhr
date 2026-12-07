"""Dashboard statistics aggregation."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from dateutil.relativedelta import relativedelta

from app.models import (
    EmployeeGradeHistory,
    Employment,
    EmploymentStatus,
    Event,
    EventStatus,
    TenureAward,
)
from app.services.employees import get_active_contract, get_active_passport, get_current_grade
from app.services.grades import compute_grade_eligibility
from app.services.passports import effective_passport_status, MANUAL_PASSPORT_STATUSES
from app.services.events import effective_event_status
from app.services.tenure import is_tenure_award_pending
from app.utils.dates import today_moscow


def _default_period(reference: date | None = None) -> tuple[date, date]:
    today = reference or today_moscow()
    date_from = today - relativedelta(months=12)
    return date_from, today


def _month_key(value: date) -> str:
    return value.strftime("%Y-%m")


def _employment_ids(company_id: int) -> list[int]:
    rows = Employment.query.filter_by(company_id=company_id).all()
    return [row.id for row in rows]


def build_dashboard_stats(
    company_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
    reference: date | None = None,
) -> dict:
    today = reference or today_moscow()
    if date_from is None or date_to is None:
        date_from, date_to = _default_period(today)
    if date_from > date_to:
        date_from, date_to = date_to, date_from

    employment_ids = _employment_ids(company_id)
    active_employments = Employment.query.filter_by(
        company_id=company_id,
        status=EmploymentStatus.ACTIVE.value,
    ).all()

    hired_in_period = Employment.query.filter(
        Employment.company_id == company_id,
        Employment.hire_date >= date_from,
        Employment.hire_date <= date_to,
    ).count()
    dismissed_in_period = Employment.query.filter(
        Employment.company_id == company_id,
        Employment.dismissal_date.isnot(None),
        Employment.dismissal_date >= date_from,
        Employment.dismissal_date <= date_to,
    ).count()

    events_query = Event.query.filter(
        Event.company_id == company_id,
        Event.event_date >= date_from,
        Event.event_date <= date_to,
    )
    events = events_query.all()
    status_counts: Counter[str] = Counter()
    type_counts = Counter(event.event_type for event in events)
    for event in events:
        status_counts[effective_event_status(event, today)] += 1
    completed = status_counts.get(EventStatus.COMPLETED.value, 0)
    actionable = completed + status_counts.get(EventStatus.PLANNED.value, 0) + status_counts.get(
        EventStatus.OVERDUE.value, 0
    )
    completion_rate = round((completed / actionable) * 100, 1) if actionable else 0.0

    monthly: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for event in events:
        key = _month_key(event.event_date)
        effective_status = effective_event_status(event, today)
        monthly[key]["total"] += 1
        monthly[key][effective_status] += 1
    monthly_series = [
        {
            "month": month,
            "total": counts["total"],
            "planned": counts.get(EventStatus.PLANNED.value, 0),
            "overdue": counts.get(EventStatus.OVERDUE.value, 0),
            "completed": counts.get(EventStatus.COMPLETED.value, 0),
            "cancelled": counts.get(EventStatus.CANCELLED.value, 0),
        }
        for month, counts in sorted(monthly.items())
    ]

    active_contracts = 0
    expired_contracts = 0
    expiring_120 = 0
    for employment in active_employments:
        contract = get_active_contract(employment)
        if not contract:
            continue
        active_contracts += 1
        days_left = (contract.end_date - today).days
        if days_left < 0:
            expired_contracts += 1
        elif days_left <= 120:
            expiring_120 += 1

    grade_counts: Counter[int] = Counter()
    grade_details: dict[int, tuple[str, int]] = {}
    eligible_now = 0
    eligible_30 = 0
    without_grade = 0
    for employment in active_employments:
        grade = get_current_grade(employment)
        if not grade:
            without_grade += 1
            continue
        catalog_grade = grade.grade
        grade_counts[catalog_grade.id] += 1
        grade_details[catalog_grade.id] = (catalog_grade.name, catalog_grade.rank)
        eligibility = compute_grade_eligibility(employment, today)
        days_left = eligibility["days_left"]
        if days_left is None:
            continue
        if days_left <= 0:
            eligible_now += 1
        elif days_left <= 30:
            eligible_30 += 1

    tenure_pending = {10: 0, 15: 0, 20: 0}
    tenure_received = {10: 0, 15: 0, 20: 0}
    awards = TenureAward.query.filter_by(company_id=company_id).all()
    awards_by_person: dict[tuple[int, int], dict[int, TenureAward]] = defaultdict(dict)
    for award in awards:
        awards_by_person[(award.person_id, award.company_id)][award.milestone_years] = award

    for award in awards:
        if award.milestone_years not in tenure_pending:
            continue
        person_awards = awards_by_person[(award.person_id, award.company_id)]
        if award.is_received:
            tenure_received[award.milestone_years] += 1
        elif is_tenure_award_pending(award, person_awards, today):
            tenure_pending[award.milestone_years] += 1

    passport_counts = {"ok": 0, "requires_preparation": 0, "expired": 0, "missing": 0}
    passport_counts.update({status: 0 for status in MANUAL_PASSPORT_STATUSES})
    expiring_90 = 0
    for employment in active_employments:
        passport = get_active_passport(employment.person)
        if not passport:
            passport_counts["missing"] += 1
            continue
        status = effective_passport_status(passport, today)
        passport_counts[status] += 1
        days_left = (passport.valid_until - today).days
        if not passport.manual_status and 0 <= days_left <= 90:
            expiring_90 += 1

    grades_assigned = 0
    if employment_ids:
        grades_assigned = EmployeeGradeHistory.query.filter(
            EmployeeGradeHistory.employment_id.in_(employment_ids),
            EmployeeGradeHistory.assigned_date >= date_from,
            EmployeeGradeHistory.assigned_date <= date_to,
        ).count()

    awards_received = TenureAward.query.filter(
        TenureAward.company_id == company_id,
        TenureAward.is_received.is_(True),
        TenureAward.received_date.isnot(None),
        TenureAward.received_date >= date_from,
        TenureAward.received_date <= date_to,
    ).count()

    grade_distribution = [
        {"name": grade_details[grade_id][0], "rank": grade_details[grade_id][1], "count": grade_counts[grade_id]}
        for grade_id in sorted(
            grade_counts,
            key=lambda item: (grade_details[item][1], grade_details[item][0], item),
        )
    ]

    return {
        "period": {
            "from": date_from.isoformat(),
            "to": date_to.isoformat(),
        },
        "employees": {
            "active": len(active_employments),
            "hired_in_period": hired_in_period,
            "dismissed_in_period": dismissed_in_period,
        },
        "events": {
            "planned": status_counts.get(EventStatus.PLANNED.value, 0),
            "overdue": status_counts.get(EventStatus.OVERDUE.value, 0),
            "completed": completed,
            "cancelled": status_counts.get(EventStatus.CANCELLED.value, 0),
            "completion_rate": completion_rate,
            "by_type": dict(type_counts),
            "monthly": monthly_series,
        },
        "contracts": {
            "active": active_contracts,
            "expired": expired_contracts,
            "expiring_120d": expiring_120,
        },
        "grades": {
            "distribution": grade_distribution,
            "without_grade": without_grade,
            "eligible_now": eligible_now,
            "eligible_30d": eligible_30,
            "assigned_in_period": grades_assigned,
        },
        "tenure": {
            "pending": {str(k): v for k, v in tenure_pending.items()},
            "received": {str(k): v for k, v in tenure_received.items()},
            "received_in_period": awards_received,
        },
        "passports": {
            **passport_counts,
            "expiring_90d": expiring_90,
        },
    }
