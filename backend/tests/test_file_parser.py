from __future__ import annotations

import io

import pandas as pd
import pytest

from app.services.file_parser import FileParseError, parse_file


def test_parse_csv_detects_headers_and_extra_columns(sample_dir):
    content = (sample_dir / "customer_contacts_messy.csv").read_bytes()
    parsed = parse_file("customer_contacts_messy.csv", content)

    assert parsed.row_count == 10
    assert "Full Name" in parsed.columns
    assert "Lead Source" in parsed.columns  # extra source column is preserved
    assert all(len(row) == len(parsed.columns) for row in parsed.rows)
    assert parsed.rows[0]["Email Address"] == "ada@analytical.io"
    assert parsed.row_numbers[:2] == [2, 3]


def test_parse_csv_skips_blank_rows_and_handles_blank_values():
    content = b"Name,Age,Notes\nAda,36,hello\n,, \nGrace,,navy\n"
    parsed = parse_file("people.csv", content)

    assert parsed.row_count == 2
    assert parsed.rows[0] == {"Name": "Ada", "Age": "36", "Notes": "hello"}
    assert parsed.rows[1]["Age"] is None
    assert parsed.rows[1]["Notes"] == "navy"


def test_parse_xlsx_first_sheet():
    frame = pd.DataFrame(
        [
            {"Email": "ada@example.com", "Plan": "pro"},
            {"Email": "bad-email", "Plan": "team"},
        ]
    )
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="Contacts")

    parsed = parse_file("contacts.xlsx", buffer.getvalue())

    assert parsed.columns == ["Email", "Plan"]
    assert parsed.row_count == 2
    assert parsed.sheet_name == "Contacts"
    assert parsed.rows[1]["Email"] == "bad-email"


def test_parse_normalizes_duplicate_headers():
    parsed = parse_file("dupes.csv", b"Email,Email, Notes\none@example.com,two@example.com,hi\n")
    assert parsed.columns[0] == "Email"
    assert parsed.columns[2] == "Notes"
    assert len(set(parsed.columns)) == 3
    assert parsed.rows[0][parsed.columns[1]] == "two@example.com"


def test_parse_rejects_unsupported_extension():
    with pytest.raises(FileParseError, match="Unsupported file type"):
        parse_file("contacts.txt", b"a,b\n1,2\n")


def test_parse_rejects_empty_file():
    with pytest.raises(FileParseError, match="empty"):
        parse_file("contacts.csv", b"")


def test_parse_rejects_header_only_file():
    with pytest.raises(FileParseError, match="no data rows"):
        parse_file("contacts.csv", b"Email,Plan\n")


def test_preview_is_limited():
    content = b"Name,Email\n" + b"".join(
        f"User {index},user{index}@example.com\n".encode() for index in range(15)
    )
    parsed = parse_file("contacts.csv", content)
    preview = parsed.preview(limit=5)

    assert len(preview) == 5
    assert preview[0]["row_number"] == 2
    assert preview[-1]["data"]["Name"] == "User 4"
