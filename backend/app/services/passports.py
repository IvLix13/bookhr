"""Passport status calculation."""

from __future__ import annotations

from datetime import date

from app.models import Passport, PassportStatus
from app.utils.dates import add_years, days_until, subtract_months, today_moscow

PASSPORT_VALIDITY_YEARS = 5
PASSPORT_PREP_MONTHS = 4
MANUAL_PASSPORT_STATUSES = (PassportStatus.EXTRA_1.value, PassportStatus.EXTRA_2.value)


def effective_passport_status(passport: Passport, reference: date | None = None) -> str:
    return passport.manual_status or compute_passport_status(passport.valid_until, reference)


def passport_values(passport: Passport) -> dict:
    return {
        "valid_from": passport.valid_from.isoformat() if passport.valid_from else None,
        "valid_until": passport.valid_until.isoformat(),
        "manual_status": passport.manual_status,
    }


def update_passport(passport: Passport, payload: dict) -> None:
    """Edit dates/mode without guessing an unknown historical issue date."""
    from app.services.audit import log_audit

    manual_status = payload["manual_status"]
    if passport.manual_status and manual_status is None and not payload.get("valid_from"):
        raise ValueError("Для возврата к автоматическому расчёту укажите дату начала действия паспорта")
    valid_from = payload.get("valid_from", passport.valid_from)
    if not valid_from and passport.valid_from and "valid_from" in payload:
        raise ValueError("Дату начала действия можно изменить, но нельзя удалить")
    valid_until = passport.valid_until
    if valid_from:
        try:
            valid_until = calculate_passport_renewal_date(valid_from)
        except (ValueError, OverflowError) as exc:
            raise ValueError("Не удалось рассчитать срок: проверьте дату начала действия") from exc

    old = passport_values(passport)
    passport.manual_status = manual_status
    passport.valid_from = valid_from
    passport.valid_until = valid_until
    log_audit("update", "passport", passport.id, old, passport_values(passport))


def calculate_passport_renewal_date(current_valid_until: date) -> date:
    """Next passport expires five years after the current one."""
    return add_years(current_valid_until, PASSPORT_VALIDITY_YEARS)


def compute_passport_status(valid_until: date, reference: date | None = None) -> str:
    ref = reference or today_moscow()
    if valid_until < ref:
        return PassportStatus.EXPIRED.value
    prep_threshold = subtract_months(valid_until, PASSPORT_PREP_MONTHS)
    if ref >= prep_threshold:
        return PassportStatus.REQUIRES_PREPARATION.value
    return PassportStatus.OK.value


def passport_days_left(valid_until: date, reference: date | None = None) -> int:
    return days_until(valid_until, reference)
