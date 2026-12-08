from __future__ import annotations

import csv
import io
import json
from types import SimpleNamespace

from app.services.exporter import (
    build_records,
    export_filename,
    records_to_csv,
    records_to_json,
)

FIELDS = [
    {"name": "full_name", "type": "string", "required": True},
    {"name": "email", "type": "email", "required": True},
    {"name": "plan_tier", "type": "string", "required": True},
]


def make_row(row_number, mapped, valid, errors=None):
    return SimpleNamespace(
        row_number=row_number,
        mapped_data_json=mapped,
        is_valid=valid,
        errors_json=errors or [],
    )


def test_json_export_only_valid_preserves_field_order():
    rows = [
        make_row(2, {"full_name": "Ada", "email": "ada@example.com", "plan_tier": "pro"}, True),
        make_row(
            3,
            {"full_name": "Grace", "email": None, "plan_tier": "pro"},
            False,
            [{"field": "email", "code": "required", "message": "Required field is missing"}],
        ),
    ]

    records = build_records(rows, FIELDS, only_valid=True)
    assert len(records) == 1
    assert list(records[0]) == ["full_name", "email", "plan_tier"]

    payload = json.loads(records_to_json(records))
    assert payload[0]["email"] == "ada@example.com"


def test_json_export_including_invalid_adds_diagnostics():
    rows = [
        make_row(
            3,
            {"full_name": "Grace", "email": None, "plan_tier": "pro"},
            False,
            [{"field": "email", "code": "required", "message": "Required field is missing"}],
        )
    ]
    record = build_records(rows, FIELDS, only_valid=False)[0]
    assert record["_row_number"] == 3
    assert record["_is_valid"] is False
    assert "email: Required field is missing" in record["_errors"]


def test_csv_export_headers_and_rows():
    rows = [
        make_row(2, {"full_name": "Ada", "email": "ada@example.com", "plan_tier": "pro"}, True)
    ]
    records = build_records(rows, FIELDS, only_valid=True)
    output = records_to_csv(records, FIELDS)
    parsed = list(csv.DictReader(io.StringIO(output)))

    assert output.startswith("full_name,email,plan_tier\n")
    assert parsed[0]["full_name"] == "Ada"


def test_export_filename_is_safe():
    assert export_filename("../../My Contacts 2024!.csv", "json") == "My_Contacts_2024_export.json"
    assert export_filename("", "csv") == "import_export.csv"
