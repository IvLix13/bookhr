"""Serializers for API responses."""

from __future__ import annotations

from app.extensions import db

from app.models import (
    Contract,
    EmployeeGradeHistory,
    Employment,
    Event,
    EventStatusHistory,
    EventType,
    GradeCatalog,
    ImportJob,
    NotificationRule,
    Passport,
    Person,
    Reward,
    Role,
    TenureAward,
    User,
)
from app.services.employees import (
    get_active_contract,
    get_active_passport,
    get_current_grade,
    get_current_name,
    get_current_position,
)
from app.services.event_completion import grade_promotion_blocked_reason
from app.services.events import effective_event_status
from app.services.attestations import attestation_mutation_blocked_reason
from app.services.grade_catalog import grade_usage_employment_ids
from app.services.grades import compute_grade_eligibility
from app.services.passports import (
    effective_passport_status,
    PASSPORT_PREP_MONTHS,
    PASSPORT_VALIDITY_YEARS,
    calculate_passport_renewal_date,
    passport_days_left,
)
from app.services.rule_engine import (
    find_contract_renewal_event,
    is_grade_preparation_event,
    is_grade_promotion_event,
    is_passport_preparation_event,
)
from app.services.tenure import tenure_years, total_tenure_years
from app.utils.dates import humanize_user_text_fields, today_moscow, subtract_months


def user_to_dict(user: User) -> dict:
    from app.services.event_visibility import calendar_access
    return {
        "calendar_access": calendar_access(user),
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role_name,
        "company_id": user.company_id,
        "must_change_password": user.must_change_password,
    }


def role_to_dict(role: Role) -> dict:
    return {
        "id": role.id,
        "name": role.name,
    }


def user_admin_to_dict(user: User) -> dict:
    return {
        "employment_id": user.employment_id,
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role_name,
        "auth_source": user.auth_source,
        "is_active": user.is_active,
        "is_locked": user.is_locked(),
        "failed_login_attempts": user.failed_login_attempts,
        "locked_until": user.locked_until.isoformat() if user.locked_until else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "updated_at": user.updated_at.isoformat() if user.updated_at else None,
    }


def grade_to_dict(grade: GradeCatalog, *, include_usage: bool = False) -> dict:
    payload = {
        "id": grade.id,
        "name": grade.name,
        "rank": grade.rank,
        "min_years": float(grade.min_years),
        "extra_year_without_university": grade.extra_year_without_university,
        "is_active": grade.is_active,
    }
    if include_usage:
        payload["in_use_count"] = len(grade_usage_employment_ids(grade.id))
    return payload


def employment_to_dict(employment: Employment) -> dict:
    person = employment.person
    position = get_current_position(employment)
    grade = get_current_grade(employment)
    contract = get_active_contract(employment)
    passport = get_active_passport(person)
    today = today_moscow()
    eligibility = compute_grade_eligibility(employment, today)
    latest_reward = _latest_reward(employment)

    return {
        "id": employment.id,
        "person_uuid": str(person.uuid),
        "full_name": get_current_name(person),
        "title": position.title if position else None,
        "position_name": position.title if position else None,
        "position_short_name": position.short_title if position else None,
        "cardnumber": person.cardnumber,
        "fio_short": person.fio_short,
        "formal_department_short_name": employment.formal_department_short_name,
        "formal_department_name": employment.formal_department_name,
        "position_grade": grade_to_dict(position.position_grade)
        if position and position.position_grade
        else None,
        "actual_grade": grade_to_dict(grade.grade) if grade else None,
        "grade_date": grade.assigned_date.isoformat() if grade else None,
        "eligible_date": eligibility["eligible_date"].isoformat()
        if eligibility["eligible_date"]
        else None,
        "education_status": person.education_status,
        "hire_date": employment.hire_date.isoformat(),
        "status": employment.status,
        "contract_end": contract.end_date.isoformat() if contract else None,
        "contract_term_years": contract.term_years if contract else None,
        "contract_days_left": (contract.end_date - today).days if contract else None,
        "passport_until": passport.valid_until.isoformat() if passport else None,
        "passport_status": effective_passport_status(passport)
        if passport
        else None,
        "passport_days_left": passport_days_left(passport.valid_until) if passport else None,
        "tenure_years": total_tenure_years(
            employment.person_id,
            employment.company_id,
            today,
        ),
        "reward_status": latest_reward.status if latest_reward else None,
    }


def _latest_reward(employment: Employment) -> Reward | None:
    rewards = list(employment.rewards)
    if not rewards:
        return None
    return max(rewards, key=lambda reward: (reward.updated_at, reward.id))


def contract_to_dict(contract: Contract) -> dict:
    today = today_moscow()
    employment = contract.employment
    renewal_event = find_contract_renewal_event(contract.id)
    from app.services.contracts import renewal_for, contract_context
    from app.models import ContractRenewal
    renewal = renewal_for(contract.id)
    signing = db.session.get(Event, renewal.signing_event_id) if renewal and renewal.signing_event_id else None
    return {
        "id": contract.id,
        "employment_id": contract.employment_id,
        "full_name": get_current_name(employment.person),
        "start_date": contract.start_date.isoformat(),
        "end_date": contract.end_date.isoformat(),
        "term_years": contract.term_years,
        "days_left": (contract.end_date - today).days,
        "is_active": contract.is_active,
        "signing_event": contract_context(signing) if signing else None,
        "inclusive_period": ContractRenewal.query.filter_by(result_contract_id=contract.id).first() is not None,
        "renewal_report_event": {
            "id": renewal_event.id,
            "event_date": renewal_event.event_date.isoformat(),
            "completed_date": renewal_event.completed_at.date().isoformat()
            if renewal_event.completed_at
            else None,
            "status": renewal_event.status,
            "effective_status": effective_event_status(renewal_event, today),
        }
        if renewal_event
        else None,
    }


def grade_row_to_dict(employment: Employment) -> dict:
    grade = get_current_grade(employment)
    eligibility = compute_grade_eligibility(employment)

    return {
        "employment_id": employment.id,
        "full_name": get_current_name(employment.person),
        "grade": grade_to_dict(grade.grade) if grade else None,
        "grade_date": grade.assigned_date.isoformat() if grade else None,
        "next_grade": grade_to_dict(eligibility["next_grade"])
        if eligibility["next_grade"]
        else None,
        "next_rank": eligibility["next_rank"],
        "next_grade_candidates": [
            grade_to_dict(candidate)
            for candidate in eligibility["next_grade_candidates"]
        ],
        "requires_grade_choice": eligibility["requires_grade_choice"],
        "blocked_reason": eligibility["blocked_reason"],
        "eligible_date": eligibility["eligible_date"].isoformat()
        if eligibility["eligible_date"]
        else None,
        "days_left": eligibility["days_left"],
        "is_available": eligibility["is_available"],
    }


def passport_row_to_dict(person: Person, employment: Employment | None = None) -> dict:
    passport = get_active_passport(person)
    today = today_moscow()
    return {
        "person_uuid": str(person.uuid),
        "id": passport.id if passport else None,
        "valid_from": passport.valid_from.isoformat() if passport and passport.valid_from else None,
        "manual_status": passport.manual_status if passport else None,
        "updated_at": passport.updated_at.isoformat() if passport else None,
        "validity_years": PASSPORT_VALIDITY_YEARS,
        "preparation_months": PASSPORT_PREP_MONTHS,
        "preparation_date": subtract_months(passport.valid_until, PASSPORT_PREP_MONTHS).isoformat() if passport else None,
        "employment_id": employment.id if employment else None,
        "full_name": get_current_name(person),
        "valid_until": passport.valid_until.isoformat() if passport else None,
        "days_left": passport_days_left(passport.valid_until, today) if passport else None,
        "status": effective_passport_status(passport, today) if passport else None,
    }


def tenure_award_to_dict(award: TenureAward) -> dict:
    return {
        "id": award.id,
        "person_id": award.person_id,
        "milestone_years": award.milestone_years,
        "milestone_date": award.milestone_date.isoformat(),
        "is_received": award.is_received,
        "received_date": award.received_date.isoformat() if award.received_date else None,
    }


def tenure_row_to_dict(employment: Employment) -> dict:
    person_id = employment.person_id
    company_id = employment.company_id
    awards = TenureAward.query.filter_by(
        person_id=person_id,
        company_id=company_id,
    ).all()
    award_map = {a.milestone_years: a for a in awards}
    return {
        "employment_id": employment.id,
        "full_name": get_current_name(employment.person),
        "tenure_years": total_tenure_years(person_id, company_id),
        "continuous_tenure_years": tenure_years(employment.hire_date),
        "awards": {
            str(years): {
                "id": award_map[years].id if years in award_map else None,
                "milestone_years": years,
                "milestone_date": award_map[years].milestone_date.isoformat()
                if years in award_map
                else None,
                "is_received": award_map[years].is_received if years in award_map else False,
                "received_date": award_map[years].received_date.isoformat()
                if years in award_map and award_map[years].received_date
                else None,
            }
            for years in (10, 15, 20)
        },
    }


def reward_to_dict(reward: Reward) -> dict:
    return {
        "id": reward.id,
        "employment_id": reward.employment_id,
        "full_name": get_current_name(reward.employment.person),
        "reward_type": reward.reward_type,
        "status": reward.status,
        "directive_text": reward.directive_text,
        "status_changed_date": (
            reward.status_changed_date.isoformat() if reward.status_changed_date else None
        ),
        "delivered_date": reward.delivered_date.isoformat() if reward.delivered_date else None,
        "notes": reward.notes,
        "updated_at": reward.updated_at.isoformat() if reward.updated_at else None,
    }


def event_to_dict(event: Event) -> dict:
    from app.services.contracts import contract_context
    grade_completion = None
    grade_event_kind = None
    passport_completion = None
    if event.event_type == EventType.GRADE.value:
        if is_grade_preparation_event(event):
            grade_event_kind = "preparation"
        elif is_grade_promotion_event(event):
            grade_event_kind = "promotion"

    if (
        event.event_type == EventType.GRADE.value
        and event.employment
        and grade_event_kind != "preparation"
    ):
        eligibility = compute_grade_eligibility(event.employment)
        blocked_reason = (
            grade_promotion_blocked_reason(event) or eligibility["blocked_reason"]
        )
        grade_completion = {
            "next_rank": eligibility["next_rank"],
            "candidates": [
                grade_to_dict(candidate)
                for candidate in eligibility["next_grade_candidates"]
            ],
            "requires_selection": eligibility["requires_grade_choice"],
            "eligible_date": eligibility["eligible_date"].isoformat()
            if eligibility["eligible_date"]
            else None,
            "blocked_reason": blocked_reason,
        }

    if is_passport_preparation_event(event) and event.employment:
        passport = get_active_passport(event.employment.person)
        suggested_new_valid_until = (
            calculate_passport_renewal_date(passport.valid_until).isoformat()
            if passport
            else None
        )
        passport_completion = {
            "current_valid_until": passport.valid_until.isoformat() if passport else None,
            "suggested_new_valid_until": suggested_new_valid_until,
            "requires_new_date": True,
        }

    payload = {
        "id": event.id,
        "title": event.title,
        "event_type": event.event_type,
        "description": event.description,
        "event_date": event.event_date.isoformat(),
        "status": event.status,
        "effective_status": effective_event_status(event),
        "source": event.source,
        "employment_id": event.employment_id,
        "reference_type": event.reference_type,
        "reference_id": event.reference_id,
        "employee_name": get_current_name(event.employment.person)
        if event.employment
        else None,
        "created_by": event.created_by.full_name if event.created_by else None,
        "created_at": event.created_at.isoformat() if event.created_at else None,
        "completed_at": event.completed_at.isoformat() if event.completed_at else None,
        "completion_comment": event.completion_comment,
        "grade_event_kind": grade_event_kind,
        "grade_completion": grade_completion,
        "contract_renewal": contract_context(event),
        "passport_completion": passport_completion,
        "attestation_mutation_blocked_reason": attestation_mutation_blocked_reason(event),
        "last_status_change": _last_status_change_to_dict(event),
    }
    from flask_login import current_user
    if current_user.is_authenticated and current_user.role_name == "viewer":
        for key in ("grade_completion", "passport_completion", "contract_renewal"):
            payload[key] = None
    return humanize_user_text_fields(payload)


def _last_status_change_to_dict(event: Event) -> dict | None:
    history = list(event.status_history or [])
    if not history:
        return None
    last: EventStatusHistory = max(history, key=lambda item: (item.changed_at, item.id))
    changed_by = last.changed_by
    return {
        "username": changed_by.username if changed_by else None,
        "changed_at": last.changed_at.isoformat() if last.changed_at else None,
        "new_status": last.new_status,
        "comment": last.comment,
    }


def import_job_to_dict(job: ImportJob) -> dict:
    raw_summary = job.summary
    summary = raw_summary
    unknown_grades: list[dict] = []
    if isinstance(raw_summary, dict):
        unknown_grades = list(raw_summary.get("unknown_grades") or [])
        summary = {key: value for key, value in raw_summary.items() if key != "unknown_grades"}
    return {
        "id": job.id,
        "filename": job.filename,
        "import_type": job.import_type,
        "status": job.status,
        "summary": summary,
        "unknown_grades": unknown_grades,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "rows": [
            {
                "id": row.id,
                "row_number": row.row_number,
                "action": row.action,
                "person_uuid": str(row.person_uuid) if row.person_uuid else None,
                "candidates": row.candidates,
                "errors": row.errors,
                "warnings": row.warnings,
                "result": row.result,
                "result_message": row.result_message,
                "full_name": (row.raw_data or {}).get("full_name"),
                "reward_type": (row.raw_data or {}).get("reward_type"),
            }
            for row in job.rows
        ],
    }


def notification_rule_to_dict(rule: NotificationRule) -> dict:
    return {
        "id": rule.id,
        "company_id": rule.company_id,
        "event_type": rule.event_type,
        "recipient_user_id": rule.recipient_user_id,
        "recipient_display_name": rule.recipient_display_name,
        "is_enabled": rule.is_enabled,
        "remind_days_before": rule.remind_days_before,
        "repeat_interval_days": rule.repeat_interval_days,
        "overdue_interval_days": rule.overdue_interval_days,
        "escalation_recipient_user_id": rule.escalation_recipient_user_id,
        "escalation_recipient_display_name": rule.escalation_recipient_display_name,
        "escalation_after_days": rule.escalation_after_days,
        "send_time_moscow": rule.send_time_moscow,
    }
