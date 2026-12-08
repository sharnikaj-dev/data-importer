"""CSV / XLSX parsing into normalized source rows."""

from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_PREVIEW_ROWS = 10
_UNNAMED_HEADER = re.compile(r"^Unnamed:\s*\d+$", re.IGNORECASE)


class FileParseError(ValueError):
    """Raised when an uploaded file cannot be parsed into tabular rows."""


@dataclass(frozen=True)
class ParsedFile:
    columns: list[str]
    rows: list[dict[str, Any]]
    row_numbers: list[int]
    row_count: int
    sheet_name: str | None = None

    def preview(self, limit: int = MAX_PREVIEW_ROWS) -> list[dict[str, Any]]:
        return [
            {"row_number": row_number, "data": row}
            for row_number, row in zip(self.row_numbers[:limit], self.rows[:limit])
        ]


def parse_file(filename: str, content: bytes) -> ParsedFile:
    """Parse a CSV/XLSX byte payload using the first sheet for workbooks."""
    if not content:
        raise FileParseError("The uploaded file is empty.")

    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise FileParseError("Unsupported file type. Upload a .csv or .xlsx file.")

    try:
        if extension == ".csv":
            frame = _read_csv(content)
            sheet_name = None
        else:
            frame = _read_xlsx(content)
            sheet_name = _first_sheet_name(content)
    except FileParseError:
        raise
    except Exception as exc:  # pandas raises several parser-specific errors
        raise FileParseError(f"Could not parse the file: {exc}") from exc

    if frame is None or frame.shape[1] == 0:
        raise FileParseError("No columns were detected in the file.")
    if frame.shape[0] == 0:
        raise FileParseError("The file contains headers but no data rows.")

    frame = frame.dropna(axis=1, how="all")
    if frame.shape[1] == 0:
        raise FileParseError("No populated columns were detected in the file.")

    columns = _normalize_headers([str(column) for column in frame.columns])
    frame.columns = columns

    rows: list[dict[str, Any]] = []
    row_numbers: list[int] = []
    for index, series in frame.iterrows():
        values = {column: _cell_to_value(series[column]) for column in columns}
        if all(value is None for value in values.values()):
            continue
        rows.append(values)
        # Header occupies row 1; preserve original file row numbers after filtering.
        row_numbers.append(int(index) + 2)

    if not rows:
        raise FileParseError("The file does not contain any populated data rows.")

    return ParsedFile(
        columns=list(columns),
        rows=rows,
        row_numbers=row_numbers,
        row_count=len(rows),
        sheet_name=sheet_name,
    )


def _read_csv(content: bytes) -> pd.DataFrame:
    text = _decode_csv(content)
    if not text.strip():
        raise FileParseError("The CSV file is empty.")

    try:
        frame = pd.read_csv(
            io.StringIO(text),
            dtype=str,
            keep_default_na=False,
            sep=None,
            engine="python",
            skipinitialspace=True,
        )
    except pd.errors.ParserError:
        # Fall back to a conventional comma delimiter for files with uneven rows.
        frame = pd.read_csv(
            io.StringIO(text),
            dtype=str,
            keep_default_na=False,
            sep=",",
            engine="python",
            skipinitialspace=True,
        )
    return frame


def _decode_csv(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FileParseError("The CSV encoding is not supported. Save it as UTF-8.")


def _read_xlsx(content: bytes) -> pd.DataFrame:
    try:
        frame = pd.read_excel(
            io.BytesIO(content),
            sheet_name=0,
            dtype=str,
            keep_default_na=False,
            engine="openpyxl",
        )
    except Exception as exc:
        raise FileParseError(f"Could not read the Excel workbook: {exc}") from exc
    return frame


def _first_sheet_name(content: bytes) -> str | None:
    try:
        with pd.ExcelFile(io.BytesIO(content), engine="openpyxl") as workbook:
            return str(workbook.sheet_names[0]) if workbook.sheet_names else None
    except Exception:
        return None


def _normalize_headers(headers: list[str]) -> list[str]:
    normalized: list[str] = []
    used: set[str] = set()
    for index, header in enumerate(headers):
        base = str(header).strip()
        if not base or _UNNAMED_HEADER.match(base):
            base = f"column_{index + 1}"
        candidate = base
        suffix = 2
        while candidate.casefold() in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate.casefold())
        normalized.append(candidate)
    return normalized


def _cell_to_value(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    if isinstance(value, pd.Timestamp):
        if value.time() == datetime.min.time():
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, datetime):
        if value.time() == datetime.min.time():
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value
