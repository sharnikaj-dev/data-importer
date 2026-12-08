"""Schema mapping checks and row-level type/rule validation."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%m/%d/%Y %H:%M:%S",
    "%d-%m-%Y",
    "%d/%m/%Y",
)

TRUE_VALUES = {"true", "1", "yes", "y", "t"}
FALSE_VALUES = {"false", "0", "no", "n", "f"}
SUPPORTED_TYPES = {"string", "email", "number", "integer", "date", "boolean"}


class MappingError(ValueError):
    def __init__(self, message: str, details: dict[str, Any]) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


def normalize_mapping(
    mapping: dict[str, str],
    fields: Iterable[dict[str, Any]],
    source_columns: Iterable[str],
) -> dict[str, str]:
    """Validate a target->source mapping and raise a structured error if invalid."""
    field_names = {field["name"] for field in fields}
    column_set = set(source_columns)

    unknown_targets = sorted(set(mapping) - field_names)
    unknown_sources = sorted(set(mapping.values()) - column_set)

    usage: dict[str, list[str]] = {}
    for target, source in mapping.items():
        usage.setdefault(source, []).append(target)
    duplicate_sources = {
        source: targets for source, targets in usage.items() if len(targets) > 1
    }

    details: dict[str, Any] = {}
    if unknown_targets:
        details["unknown_target_fields"] = unknown_targets
    if unknown_sources:
        details["unknown_source_columns"] = unknown_sources
    if duplicate_sources:
        details["duplicate_source_columns"] = duplicate_sources

    if details:
        raise MappingError("The column mapping is invalid.", details)
    return dict(mapping)


def unmapped_required_fields(
    fields: Iterable[dict[str, Any]], mapping: dict[str, str]
) -> list[str]:
    return [
        field["name"]
        for field in fields
        if field.get("required") and field["name"] not in mapping
    ]


def validate_row(
    raw_data: dict[str, Any],
    fields: Iterable[dict[str, Any]],
    mapping: dict[str, str],
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Coerce and validate one source row against a target schema.

    Returns the cleaned mapped payload and a list of field-level errors. All
    rules are evaluated so users can see every problem in a row at once.
    """
    mapped: dict[str, Any] = {}
    errors: list[dict[str, str]] = []

    for field in fields:
        name = field["name"]
        field_type = field.get("type", "string")
        required = bool(field.get("required"))
        source = mapping.get(name)
        raw_value = raw_data.get(source) if source else None

        if _is_empty(raw_value):
            mapped[name] = None
            if required:
                errors.append(
                    {
                        "field": name,
                        "code": "required",
                        "message": "Required field is missing",
                    }
                )
            continue

        if field_type not in SUPPORTED_TYPES:
            errors.append(
                {
                    "field": name,
                    "code": "invalid_schema",
                    "message": f"Unsupported field type: {field_type}",
                }
            )
            mapped[name] = None
            continue

        converted, type_error = _coerce_value(raw_value, field_type)
        if type_error is not None:
            mapped[name] = None
            errors.append(
                {
                    "field": name,
                    "code": f"invalid_{field_type}",
                    "message": type_error,
                }
            )
            continue

        mapped[name] = converted

        allowed_values = field.get("allowed_values")
        if allowed_values and not _matches_allowed(converted, raw_value, allowed_values):
            errors.append(
                {
                    "field": name,
                    "code": "not_allowed",
                    "message": (
                        "Value must be one of: " + ", ".join(str(v) for v in allowed_values)
                    ),
                }
            )

        regex = field.get("regex")
        if regex:
            try:
                matches = re.fullmatch(regex, str(converted)) is not None
            except re.error:
                matches = True  # schema-level validation reports bad patterns
            if not matches:
                errors.append(
                    {
                        "field": name,
                        "code": "pattern_mismatch",
                        "message": "Value does not match the required pattern",
                    }
                )

    return mapped, errors


def _coerce_value(
    raw_value: Any, field_type: str
) -> tuple[Any, str | None]:
    if field_type == "string":
        return str(raw_value).strip(), None

    if field_type == "email":
        value = str(raw_value).strip()
        if not EMAIL_PATTERN.fullmatch(value):
            return None, "Invalid email format"
        return value.lower(), None

    if field_type in {"number", "integer"}:
        cleaned = _clean_numeric(raw_value)
        try:
            numeric = Decimal(cleaned)
        except (InvalidOperation, ValueError):
            return None, "Expected number" if field_type == "number" else "Expected integer"
        if not numeric.is_finite():
            return None, "Expected number" if field_type == "number" else "Expected integer"
        if field_type == "number":
            return float(numeric), None
        if numeric != numeric.to_integral_value():
            return None, "Expected integer"
        return int(numeric), None

    if field_type == "date":
        value = str(raw_value).strip()
        for date_format in DATE_FORMATS:
            try:
                parsed = datetime.strptime(value, date_format)
                return parsed.date().isoformat(), None
            except ValueError:
                continue
        return None, "Expected date (YYYY-MM-DD)"

    if field_type == "boolean":
        value = str(raw_value).strip().casefold()
        if value in TRUE_VALUES:
            return True, None
        if value in FALSE_VALUES:
            return False, None
        return None, "Expected boolean (true/false)"

    return None, f"Unsupported field type: {field_type}"


def _clean_numeric(raw_value: Any) -> str:
    value = str(raw_value).strip()
    value = value.replace(",", "").replace(" ", "")
    for symbol in ("$", "€", "£"):
        value = value.replace(symbol, "")
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]
    return value


def _matches_allowed(
    converted: Any, raw_value: Any, allowed_values: Iterable[Any]
) -> bool:
    allowed = {str(item).strip().casefold() for item in allowed_values}
    candidates = {str(converted).strip().casefold(), str(raw_value).strip().casefold()}
    return bool(candidates & allowed)


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False
