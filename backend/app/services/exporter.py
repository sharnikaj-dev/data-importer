"""Export clean mapped records as JSON or CSV."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any, Iterable

from ..models import ImportRow


def build_records(
    rows: Iterable[ImportRow],
    fields: Iterable[dict[str, Any]],
    only_valid: bool = True,
) -> list[dict[str, Any]]:
    field_names = [field["name"] for field in fields]
    records: list[dict[str, Any]] = []

    for row in rows:
        if only_valid and not row.is_valid:
            continue
        mapped = row.mapped_data_json or {}
        record = {name: mapped.get(name) for name in field_names}
        if not only_valid:
            record["_row_number"] = row.row_number
            record["_is_valid"] = bool(row.is_valid)
            record["_errors"] = " | ".join(
                f"{error.get('field')}: {error.get('message')}"
                for error in (row.errors_json or [])
            )
        records.append(record)

    return records


def records_to_json(records: list[dict[str, Any]]) -> str:
    return json.dumps(records, ensure_ascii=False, indent=2, default=str) + "\n"


def records_to_csv(records: list[dict[str, Any]], fields: Iterable[dict[str, Any]]) -> str:
    headers = [field["name"] for field in fields]
    if records and "_row_number" in records[0]:
        headers.extend(["_row_number", "_is_valid", "_errors"])
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=headers, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return output.getvalue()


def export_filename(original_filename: str, extension: str) -> str:
    stem = Path(original_filename).stem or "import"
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "import"
    return f"{safe_stem}_export.{extension}"
