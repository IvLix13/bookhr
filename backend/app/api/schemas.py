"""Marshmallow schemas for API input validation."""

from __future__ import annotations

from datetime import date

from marshmallow import (
    EXCLUDE,
    Schema,
    ValidationError,
    fields,
    pre_load,
    validate,
    validates_schema,
)

from app.models import EducationStatus, EventType, RoleName
from app.utils.dates import calculate_contract_start


EDUCATION_CHOICES = (EducationStatus.YES.value, EducationStatus.NO.value)


def validate_contract_pair(data: dict, *, end_key: str = "contract_end", term_key: str = "contract_term_years") -> None:
    contract_end = data.get(end_key)
    contract_term = data.get(term_key)
    has_end = contract_end is not None
    has_term = contract_term is not None
    if has_end != has_term:
        raise ValidationError(
            {end_key: ["Укажите срок договора и дату окончания"]},
        )
    if not has_end:
        return
    if contract_term is not None and contract_term <= 0:
        raise ValidationError({term_key: ["Срок договора должен быть больше нуля"]})
    try:
        calculate_contract_start(contract_end, contract_term)
    except ValueError as exc:
        raise ValidationError({end_key: [str(exc)]}) from exc


class BaseSchema(Schema):
    class Meta:
        unknown = EXCLUDE


class UpdatePassportStatusSchema(Schema):
    manual_status = fields.Str(required=True, allow_none=True, validate=validate.OneOf(("extra_1", "extra_2")))
    expected_manual_status = fields.Str(required=True, allow_none=True, validate=validate.OneOf(("extra_1", "extra_2")))


class DateField(fields.Date):
    """ISO date field with clear validation errors."""

    def _deserialize(self, value, attr, data, **kwargs):
        if value is None or value == "":
            return None
        if isinstance(value, date):
            return value
        try:
            return date.fromisoformat(str(value))
        except ValueError as exc:
            raise ValidationError("Invalid date format, expected YYYY-MM-DD") from exc


class EventTypeField(fields.Field):
    def _deserialize(self, value, attr, data, **kwargs):
        if value is None or value == "":
            return EventType.MANUAL
        try:
            return EventType(str(value))
        except ValueError as exc:
            raise ValidationError(f"Invalid event type: {value}") from exc


class CreateEventSchema(BaseSchema):
    title = fields.Str(required=True, validate=validate.Length(min=1, max=512))
    event_date = DateField(required=True)
    event_type = EventTypeField(load_default=EventType.MANUAL)
    description = fields.Str(allow_none=True)
    employment_id = fields.Int(allow_none=True)

    @validates_schema
    def reject_automatic_types(self, data, **kwargs):
        if data.get("event_type") in {EventType.ATTESTATION, EventType.ATTESTATION_PREPARATION, EventType.CONTRACT_SIGNING}:
            raise ValidationError({"event_type": ["Аттестация создаётся автоматически через модуль «Аттестация»"]})


class UpdateEventSchema(BaseSchema):
    title = fields.Str(validate=validate.Length(min=1, max=512))
    event_date = DateField()
    event_type = EventTypeField()
    description = fields.Str(allow_none=True)
    employment_id = fields.Int(allow_none=True)

    @validates_schema
    def reject_automatic_types(self, data, **kwargs):
        if data.get("event_type") in {EventType.ATTESTATION, EventType.ATTESTATION_PREPARATION, EventType.CONTRACT_SIGNING}:
            raise ValidationError({"event_type": ["Нельзя назначить автоматический тип вручную"]})


class EventActionSchema(BaseSchema):
    comment = fields.Str(allow_none=True)
    extension_term_years = fields.Float(allow_none=True)
    new_end_date = DateField(allow_none=True)
    target_grade_id = fields.Int(allow_none=True)
    new_passport_valid_until = DateField(allow_none=True)


class CancelEventSchema(BaseSchema):
    comment = fields.Str(
        required=True,
        error_messages={"required": "Укажите причину отмены", "null": "Укажите причину отмены"},
    )

    @pre_load
    def strip_comment(self, data, **kwargs):
        if isinstance(data, dict) and data.get("comment") is not None:
            data = {**data, "comment": str(data["comment"]).strip()}
        return data

    @validates_schema
    def require_comment(self, data, **kwargs):
        if not data.get("comment"):
            raise ValidationError({"comment": ["Укажите причину отмены"]})


class StaffDirectoryFieldsSchema(BaseSchema):
    cardnumber = fields.Str(allow_none=True, validate=validate.Length(max=128))
    fio_short = fields.Str(allow_none=True, validate=validate.Length(max=256))
    position_name = fields.Str(allow_none=True, validate=validate.Length(max=256))
    position_short_name = fields.Str(allow_none=True, validate=validate.Length(max=256))
    formal_department_short_name = fields.Str(allow_none=True, validate=validate.Length(max=256))
    formal_department_name = fields.Str(allow_none=True)

    @pre_load
    def normalize_position_alias(self, data, **kwargs):
        data = dict(data)
        if "position_name" in data:
            name = data.pop("position_name")
            normalized = (name or "").strip() if isinstance(name, (str, type(None))) else name
            title = data.get("title")
            compared = (title or "").strip() if isinstance(title, (str, type(None))) else title
            if "title" in data and normalized != compared:
                raise ValidationError({"position_name": ["Название должности отличается от title"]})
            data["title"] = normalized
        return data


class EmployeePeriodSchema(BaseSchema):
    id = fields.Int(allow_none=True)
    hire_date = DateField(required=True)
    dismissal_date = DateField(allow_none=True)

    @validates_schema
    def validate_hire(self, data, **kwargs):
        if data.get("hire_date") is None:
            raise ValidationError({"hire_date": ["Укажите начало работы"]})


class CreateEmployeeSchema(StaffDirectoryFieldsSchema):
    periods = fields.List(fields.Nested(EmployeePeriodSchema), validate=validate.Length(min=1, max=3))
    full_name = fields.Str(required=True, validate=validate.Length(min=1, max=256))
    hire_date = DateField(required=True)
    title = fields.Str(load_default="Не указана", validate=validate.Length(max=256))
    position_grade_id = fields.Int(allow_none=True)
    actual_grade_id = fields.Int(allow_none=True)
    grade_date = DateField(allow_none=True)
    contract_end = DateField(allow_none=True)
    contract_term_years = fields.Float(allow_none=True)
    passport_until = DateField(allow_none=True)
    tenure_10_received_date = DateField(allow_none=True)
    tenure_15_received_date = DateField(allow_none=True)
    tenure_20_received_date = DateField(allow_none=True)
    education_status = fields.Str(required=True, validate=validate.OneOf(EDUCATION_CHOICES))

    @validates_schema
    def validate_dates(self, data, **kwargs):
        validate_contract_pair(data)
        if data.get("hire_date") is None:
            raise ValidationError({"hire_date": ["Укажите начало работы"]})
        if data.get("periods") and data["periods"][-1]["hire_date"] != data["hire_date"]:
            raise ValidationError({"hire_date": ["Должно совпадать с началом последнего периода"]})


class UpdateEmployeeSchema(StaffDirectoryFieldsSchema):
    periods = fields.List(fields.Nested(EmployeePeriodSchema), validate=validate.Length(min=1, max=3))
    full_name = fields.Str(validate=validate.Length(min=1, max=256))
    hire_date = DateField(allow_none=True)
    title = fields.Str(allow_none=True, validate=validate.Length(max=256))
    position_grade_id = fields.Int(allow_none=True)
    actual_grade_id = fields.Int(allow_none=True)
    grade_date = DateField(allow_none=True)
    contract_end = DateField(allow_none=True)
    contract_term_years = fields.Float(allow_none=True)
    passport_until = DateField(allow_none=True)
    education_status = fields.Str(validate=validate.OneOf(EDUCATION_CHOICES))
    effective_date = DateField(allow_none=True)

    @validates_schema
    def validate_dates(self, data, **kwargs):
        if "contract_end" in data or "contract_term_years" in data:
            validate_contract_pair(data)
        if data.get("periods") and data.get("hire_date") and data["periods"][-1]["hire_date"] != data["hire_date"]:
            raise ValidationError({"hire_date": ["Должно совпадать с началом последнего периода"]})


class DismissEmployeeSchema(BaseSchema):
    dismissal_date = DateField(allow_none=True)
    reason = fields.Str(allow_none=True)


class RehireEmployeeSchema(BaseSchema):
    hire_date = DateField(required=True)
    title = fields.Str(load_default="Не указана")
    position_grade_id = fields.Int(allow_none=True)
    actual_grade_id = fields.Int(allow_none=True)
    grade_date = DateField(allow_none=True)
    contract_end = DateField(allow_none=True)
    contract_term_years = fields.Float(allow_none=True)
    passport_until = DateField(allow_none=True)

    @validates_schema
    def validate_dates(self, data, **kwargs):
        validate_contract_pair(data)


class CreateUserSchema(BaseSchema):
    username = fields.Str(required=True, validate=validate.Length(min=1, max=64))
    password = fields.Str(required=True, validate=validate.Length(min=1))
    full_name = fields.Str(required=True, validate=validate.Length(min=1, max=256))
    role = fields.Str(required=True)


class UpdateUserSchema(BaseSchema):
    full_name = fields.Str(validate=validate.Length(min=1, max=256))
    role = fields.Str()
    is_active = fields.Bool()


class ResetPasswordSchema(BaseSchema):
    password = fields.Str(required=True, validate=validate.Length(min=1))


class CreateRewardSchema(BaseSchema):
    employment_id = fields.Int(required=True)
    reward_type = fields.Str(required=True)
    directive_text = fields.Str(allow_none=True)
    status_changed_date = DateField(allow_none=True)
    delivered_date = DateField(allow_none=True)
    status = fields.Str(allow_none=True)
    notes = fields.Str(allow_none=True)


class AssignGradeSchema(BaseSchema):
    employment_id = fields.Int(required=True)
    grade_id = fields.Int(required=True)
    assigned_date = DateField(required=True)
    basis = fields.Str(allow_none=True)


class CreateGradeCatalogSchema(BaseSchema):
    name = fields.Str(required=True, validate=validate.Length(min=1, max=128))
    rank = fields.Int(required=True)
    min_years = fields.Float(load_default=0)
    extra_year_without_university = fields.Bool(load_default=False)


class CreateContractSchema(BaseSchema):
    employment_id = fields.Int(required=True)
    end_date = DateField(required=True)
    term_years = fields.Float(required=True)
    notes = fields.Str(allow_none=True)

    @validates_schema
    def validate_dates(self, data, **kwargs):
        validate_contract_pair(
            data,
            end_key="end_date",
            term_key="term_years",
        )


class UpdateContractSchema(BaseSchema):
    end_date = DateField(allow_none=True)
    term_years = fields.Float(allow_none=True)
    notes = fields.Str(allow_none=True)
    report_date = DateField(allow_none=True)

    @validates_schema
    def validate_dates(self, data, **kwargs):
        if "end_date" in data or "term_years" in data:
            validate_contract_pair(
                data,
                end_key="end_date",
                term_key="term_years",
            )


class CreatePassportSchema(BaseSchema):
    person_id = fields.Int(required=True)
    valid_until = DateField(required=True)
    series_number = fields.Str(allow_none=True)


class UpdatePassportSchema(BaseSchema):
    received_date = DateField(allow_none=True)


class UpdateTenureAwardSchema(BaseSchema):
    is_received = fields.Bool()
    received_date = DateField(allow_none=True)


class NotificationRuleSchema(BaseSchema):
    recipient_user_id = fields.Str(
        required=True, validate=validate.Length(min=1, max=128)
    )
    recipient_display_name = fields.Str(allow_none=True)
    event_type = fields.Str(allow_none=True)
    is_enabled = fields.Bool(load_default=True)
    remind_days_before = fields.Int(load_default=0)
    repeat_interval_days = fields.Int(load_default=7)
    overdue_interval_days = fields.Int(load_default=3)
    escalation_recipient_user_id = fields.Str(allow_none=True)
    escalation_recipient_display_name = fields.Str(allow_none=True)
    escalation_after_days = fields.Int(allow_none=True)
    send_time_moscow = fields.Str(load_default="09:00")


class NotificationTestSchema(BaseSchema):
    recipient_user_id = fields.Str(required=True)
    message = fields.Str(load_default="Тестовое уведомление Bookuchet")


class ImportConfirmSchema(BaseSchema):
    row_actions = fields.Dict(keys=fields.Raw(), values=fields.Raw(), load_default=dict)
    mark_reached_tenure = fields.Bool(load_default=True)
    update_existing_tenure = fields.Bool(load_default=True)


class LoginSchema(BaseSchema):
    username = fields.Str(required=True, validate=validate.Length(min=1, max=64))
    password = fields.Str(required=True, validate=validate.Length(min=1))


def parse_query_date(value: str | None, *, field_name: str = "date") -> date | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError({field_name: ["Invalid date format, expected YYYY-MM-DD"]}) from exc


def validate_role_name(value: str) -> str:
    try:
        RoleName(value)
    except ValueError as exc:
        raise ValidationError({"role": [f"Invalid role: {value}"]}) from exc
    return value
