"""Import job orchestration: persistence, validation runs, and count refreshes."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ImportJob, ImportRow, TargetSchema
from .file_parser import ParsedFile
from .validator import unmapped_required_fields, validate_row


def create_import_job(
    session: Session,
    schema: TargetSchema,
    original_filename: str,
    parsed: ParsedFile,
) -> ImportJob:
    job = ImportJob(
        schema_id=schema.id,
        original_filename=original_filename,
        status="uploaded",
        total_rows=parsed.row_count,
        valid_rows=0,
        invalid_rows=0,
        mapping_json=None,
    )
    session.add(job)
    session.flush()

    session.add_all(
        [
            ImportRow(
                job_id=job.id,
                row_number=row_number,
                raw_data_json=raw_data,
                mapped_data_json=None,
                is_valid=False,
                errors_json=[],
            )
            for row_number, raw_data in zip(parsed.row_numbers, parsed.rows)
        ]
    )
    session.flush()
    return job


def get_job(session: Session, job_id: int) -> ImportJob | None:
    return session.get(ImportJob, job_id)


def source_columns_for_job(session: Session, job_id: int) -> list[str]:
    first_row = session.scalars(
        select(ImportRow)
        .where(ImportRow.job_id == job_id)
        .order_by(ImportRow.row_number)
        .limit(1)
    ).first()
    if first_row is None:
        return []
    return list((first_row.raw_data_json or {}).keys())


def load_rows(session: Session, job_id: int) -> list[ImportRow]:
    return list(
        session.scalars(
            select(ImportRow)
            .where(ImportRow.job_id == job_id)
            .order_by(ImportRow.row_number, ImportRow.id)
        )
    )


def refresh_job_counts(session: Session, job: ImportJob) -> None:
    valid = session.scalar(
        select(func.count())
        .select_from(ImportRow)
        .where(ImportRow.job_id == job.id, ImportRow.is_valid.is_(True))
    ) or 0
    invalid = session.scalar(
        select(func.count())
        .select_from(ImportRow)
        .where(ImportRow.job_id == job.id, ImportRow.is_valid.is_(False))
    ) or 0
    job.valid_rows = int(valid)
    job.invalid_rows = int(invalid)
    job.total_rows = int(valid) + int(invalid)
    session.flush()


def validate_job(
    session: Session,
    job: ImportJob,
    mapping: dict[str, str],
) -> tuple[list[ImportRow], dict[str, Any]]:
    fields = job.schema.fields
    rows = load_rows(session, job.id)

    for row in rows:
        mapped_data, errors = validate_row(row.raw_data_json or {}, fields, mapping)
        row.mapped_data_json = mapped_data
        row.errors_json = errors
        row.is_valid = not errors

    job.mapping_json = dict(mapping)
    job.status = "validated"
    session.flush()

    refresh_job_counts(session, job)
    return rows, build_summary(job, rows)


def revalidate_row(session: Session, job: ImportJob, row: ImportRow) -> dict[str, Any]:
    fields = job.schema.fields
    mapping = job.mapping_json or {}
    mapped_data, errors = validate_row(row.raw_data_json or {}, fields, mapping)
    row.mapped_data_json = mapped_data
    row.errors_json = errors
    row.is_valid = not errors
    session.flush()

    refresh_job_counts(session, job)
    return build_summary(job, load_rows(session, job.id))


def build_summary(job: ImportJob, rows: list[ImportRow]) -> dict[str, Any]:
    field_errors: Counter[str] = Counter()
    for row in rows:
        for error in row.errors_json or []:
            field = error.get("field")
            if field:
                field_errors[field] += 1

    mapping = job.mapping_json or {}
    return {
        "total_rows": job.total_rows,
        "valid_rows": job.valid_rows,
        "invalid_rows": job.invalid_rows,
        "status": job.status,
        "errors_by_field": [
            {"field": field, "count": count}
            for field, count in sorted(field_errors.items(), key=lambda item: (-item[1], item[0]))
        ],
        "unmapped_required_fields": unmapped_required_fields(job.schema.fields, mapping),
    }
