from __future__ import annotations

import pytest

from app.services.validator import (
    MappingError,
    normalize_mapping,
    unmapped_required_fields,
    validate_row,
)

FIELDS = [
    {"name": "full_name", "type": "string", "required": True},
    {"name": "email", "type": "email", "required": True},
    {"name": "phone", "type": "string", "required": False},
    {"name": "company", "type": "string", "required": False},
    {
        "name": "plan_tier",
        "type": "string",
        "required": True,
        "allowed_values": ["free", "pro", "enterprise"],
    },
]
MAPPING = {
    "full_name": "Full Name",
    "email": "Email",
    "phone": "Phone",
    "company": "Company",
    "plan_tier": "Plan",
}


def test_valid_row_is_cleaned_and_mapped():
    mapped, errors = validate_row(
        {
            "Full Name": "  Ada Lovelace ",
            "Email": "ADA@EXAMPLE.COM",
            "Phone": "+44 20 7946 0958",
            "Company": "Analytical Engines",
            "Plan": "Enterprise",
        },
        FIELDS,
        MAPPING,
    )

    assert errors == []
    assert mapped["full_name"] == "Ada Lovelace"
    assert mapped["email"] == "ada@example.com"
    assert mapped["plan_tier"] == "Enterprise"


def test_required_field_missing():
    mapped, errors = validate_row(
        {"Full Name": "  ", "Email": "ada@example.com", "Plan": "pro"},
        FIELDS,
        MAPPING,
    )

    assert mapped["full_name"] is None
    assert {"field": "full_name", "code": "required", "message": "Required field is missing"} in errors


def test_invalid_email_format():
    _, errors = validate_row(
        {
            "Full Name": "Ada",
            "Email": "ada[at]example.com",
            "Plan": "pro",
        },
        FIELDS,
        MAPPING,
    )

    assert any(
        error["field"] == "email"
        and error["code"] == "invalid_email"
        and error["message"] == "Invalid email format"
        for error in errors
    )


def test_allowed_values_are_case_insensitive():
    _, errors = validate_row(
        {"Full Name": "Ada", "Email": "ada@example.com", "Plan": "PRO"},
        FIELDS,
        MAPPING,
    )
    assert errors == []


def test_allowed_values_rejects_unknown_plan():
    _, errors = validate_row(
        {"Full Name": "Ada", "Email": "ada@example.com", "Plan": "team"},
        FIELDS,
        MAPPING,
    )
    assert any(error["field"] == "plan_tier" and error["code"] == "not_allowed" for error in errors)


def test_regex_rule():
    fields = [
        {"name": "sku", "type": "string", "required": True, "regex": r"^[A-Z0-9-]{3,20}$"}
    ]
    mapping = {"sku": "SKU"}

    _, good_errors = validate_row({"SKU": "SKU-1001"}, fields, mapping)
    _, bad_errors = validate_row({"SKU": "sku-1001"}, fields, mapping)

    assert good_errors == []
    assert any(error["code"] == "pattern_mismatch" for error in bad_errors)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("42", 42.0),
        ("$1,299.50", 1299.5),
        ("(12.50)", -12.5),
        ("0", 0.0),
    ],
)
def test_number_casting(value, expected):
    fields = [{"name": "price", "type": "number", "required": True}]
    mapped, errors = validate_row({"Price": value}, fields, {"price": "Price"})
    assert errors == []
    assert mapped["price"] == expected


@pytest.mark.parametrize("value", ["abc", "", "NaN", "Infinity"])
def test_number_rejects_invalid_values(value):
    fields = [{"name": "price", "type": "number", "required": True}]
    mapped, errors = validate_row({"Price": value}, fields, {"price": "Price"})
    assert mapped["price"] is None
    if value == "":
        assert errors[0]["code"] == "required"
    else:
        assert errors[0]["message"] == "Expected number"


def test_integer_casting_and_fractional_rejection():
    fields = [{"name": "stock", "type": "integer", "required": True}]
    mapping = {"stock": "Stock"}

    mapped, errors = validate_row({"Stock": "12.0"}, fields, mapping)
    assert errors == []
    assert mapped["stock"] == 12

    _, fractional_errors = validate_row({"Stock": "12.5"}, fields, mapping)
    assert fractional_errors[0]["message"] == "Expected integer"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2024-05-01", "2024-05-01"),
        ("2024/05/01", "2024-05-01"),
        ("05/01/2024", "2024-05-01"),
        ("2024-05-01 00:00:00", "2024-05-01"),
    ],
)
def test_date_formats_are_normalized(value, expected):
    fields = [{"name": "started_on", "type": "date", "required": True}]
    mapped, errors = validate_row({"Date": value}, fields, {"started_on": "Date"})
    assert errors == []
    assert mapped["started_on"] == expected


def test_invalid_date():
    fields = [{"name": "started_on", "type": "date", "required": True}]
    _, errors = validate_row({"Date": "not-a-date"}, fields, {"started_on": "Date"})
    assert errors[0]["message"] == "Expected date (YYYY-MM-DD)"


@pytest.mark.parametrize(
    ("value", "expected"),
    [("true", True), ("YES", True), ("0", False), ("n", False)],
)
def test_boolean_casting(value, expected):
    fields = [{"name": "active", "type": "boolean", "required": True}]
    mapped, errors = validate_row({"Active": value}, fields, {"active": "Active"})
    assert errors == []
    assert mapped["active"] is expected


def test_boolean_rejects_unknown_value():
    fields = [{"name": "active", "type": "boolean", "required": True}]
    _, errors = validate_row({"Active": "maybe"}, fields, {"active": "Active"})
    assert errors[0]["message"] == "Expected boolean (true/false)"


def test_multiple_errors_are_reported_together():
    _, errors = validate_row(
        {"Email": "bad-email", "Plan": "team"},
        FIELDS,
        MAPPING,
    )
    codes = {error["code"] for error in errors}
    assert "required" in codes  # full_name missing
    assert "invalid_email" in codes
    assert "not_allowed" in codes


def test_mapping_validation_unknown_columns_and_duplicates():
    fields = [{"name": "email", "type": "email", "required": True}]
    with pytest.raises(MappingError) as error_info:
        normalize_mapping({"email": "Nope"}, fields, ["Email Address"])
    assert "unknown_source_columns" in error_info.value.details

    with pytest.raises(MappingError) as duplicate_info:
        normalize_mapping(
            {"email": "Email Address", "full_name": "Email Address"},
            [{"name": "email"}, {"name": "full_name"}],
            ["Email Address"],
        )
    assert "duplicate_source_columns" in duplicate_info.value.details


def test_unmapped_required_fields():
    assert unmapped_required_fields(FIELDS, {"email": "Email"}) == ["full_name", "plan_tier"]
