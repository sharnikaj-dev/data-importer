"""HTTP routes for health checks, schemas, and import jobs."""

from __future__ import annotations

from flask import Blueprint, Response, current_app, jsonify, request
from pydantic import ValidationError
from sqlalchemy import select, text
from werkzeug.utils import secure_filename

from ..api_schemas import RowUpdateRequest, TargetSchemaCreate, ValidateRequest
from ..db import session_scope
from ..errors import ApiError
from ..models import ImportRow, TargetSchema
from ..services import exporter
from ..services.file_parser import FileParseError, parse_file
from ..services.job_service import (
    create_import_job,
    get_job,
    load_rows,
    revalidate_row,
    source_columns_for_job,
    validate_job,
)
from ..services.validator import MappingError, normalize_mapping

health_bp = Blueprint("health", __name__)
schemas_bp = Blueprint("schemas", __name__)
imports_bp = Blueprint("imports", __name__)


def _parse_model(model, payload):
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        details = []
        for error in exc.errors(include_url=False):
            item = dict(error)
            if "ctx" in item:
                item["ctx"] = {key: str(value) for key, value in item["ctx"].items()}
            details.append(item)
        raise ApiError("Request validation failed.", 422, "validation_error", details) from exc


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@health_bp.get("/health")
def health():
    engine = current_app.extensions.get("db_engine")
    if engine is None:
        return (
            jsonify(
                {
                    "status": "error",
                    "service": "data-importer-api",
                    "database": {"status": "unavailable"},
                }
            ),
            503,
        )

    try:
        with session_scope() as db:
            db.execute(text("SELECT 1"))
            dialect = engine.dialect.name
            version_sql = "SELECT VERSION()" if dialect in {"mysql", "mariadb"} else "SELECT sqlite_version()"
            version = db.scalar(text(version_sql))
        return jsonify(
            {
                "status": "ok",
                "service": "data-importer-api",
                "database": {
                    "status": "connected",
                    "dialect": dialect,
                    "version": str(version) if version is not None else None,
                    "url": current_app.config.get("ACTIVE_DATABASE_URL"),
                    "sqlite_fallback": bool(current_app.config.get("DATABASE_IS_FALLBACK")),
                },
            }
        )
    except Exception as exc:
        current_app.logger.exception("Health check database failure")
        return (
            jsonify(
                {
                    "status": "error",
                    "service": "data-importer-api",
                    "database": {"status": "unavailable", "error": str(exc)},
                }
            ),
            503,
        )


@schemas_bp.get("/schemas")
def list_schemas():
    with session_scope() as db:
        schemas = list(db.scalars(select(TargetSchema).order_by(TargetSchema.id)))
        payload = [schema.to_dict() for schema in schemas]
    return jsonify({"schemas": payload, "count": len(payload)})


@schemas_bp.post("/schemas")
def create_schema():
    body = _parse_model(TargetSchemaCreate, request.get_json(silent=True) or {})
    with session_scope() as db:
        existing = db.scalar(select(TargetSchema).where(TargetSchema.name == body.name))
        if existing is not None:
            raise ApiError(
                "A schema with this name already exists.",
                409,
                "schema_name_conflict",
            )
        schema = TargetSchema(
            name=body.name,
            description=body.description,
            fields_json=[field.model_dump(exclude_none=True) for field in body.fields],
        )
        db.add(schema)
        db.flush()
        payload = schema.to_dict()
    return jsonify({"schema": payload}), 201


@imports_bp.post("/imports/upload")
def upload_import():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        raise ApiError("A file is required in the `file` field.", 400, "file_required")

    schema_id_raw = request.form.get("schema_id")
    try:
        schema_id = int(schema_id_raw or "")
    except (TypeError, ValueError):
        raise ApiError("A valid `schema_id` is required.", 400, "schema_id_required")

    data = uploaded.read()
    max_bytes = current_app.config["MAX_UPLOAD_MB"] * 1024 * 1024
    if len(data) > max_bytes:
        raise ApiError(
            f"File exceeds the {current_app.config['MAX_UPLOAD_MB']} MB upload limit.",
            413,
            "file_too_large",
        )

    original_filename = secure_filename(uploaded.filename) or "upload.csv"
    extension = "." + original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
    if extension not in {".csv", ".xlsx"}:
        raise ApiError("Upload a .csv or .xlsx file.", 400, "unsupported_file_type")

    try:
        parsed = parse_file(original_filename, data)
    except FileParseError as exc:
        raise ApiError(str(exc), 400, "file_parse_error") from exc

    with session_scope() as db:
        schema = db.get(TargetSchema, schema_id)
        if schema is None:
            raise ApiError("Target schema not found.", 404, "schema_not_found")
        job = create_import_job(db, schema, original_filename, parsed)
        response = {
            "job_id": job.id,
            "job": job.to_dict(),
            "source_columns": parsed.columns,
            "row_count": parsed.row_count,
            "preview": parsed.preview(),
            "sheet_name": parsed.sheet_name,
        }
    return jsonify(response), 201


@imports_bp.post("/imports/<int:job_id>/validate")
def validate_import(job_id: int):
    body = _parse_model(ValidateRequest, request.get_json(silent=True) or {})
    with session_scope() as db:
        job = get_job(db, job_id)
        if job is None:
            raise ApiError("Import job not found.", 404, "job_not_found")

        source_columns = source_columns_for_job(db, job.id)
        try:
            normalize_mapping(body.mapping, job.schema.fields, source_columns)
        except MappingError as exc:
            raise ApiError(exc.message, 400, "invalid_mapping", exc.details) from exc

        rows, summary = validate_job(db, job, body.mapping)
        rows_payload, pagination = _paginate_rows(rows)
        response = {
            "job": job.to_dict(),
            "summary": summary,
            "fields": job.schema.fields,
            "rows": [row.to_dict() for row in rows_payload],
            "pagination": pagination,
        }
    return jsonify(response)


@imports_bp.patch("/imports/<int:job_id>/rows/<int:row_id>")
def update_import_row(job_id: int, row_id: int):
    body = _parse_model(RowUpdateRequest, request.get_json(silent=True) or {})
    with session_scope() as db:
        job = get_job(db, job_id)
        if job is None:
            raise ApiError("Import job not found.", 404, "job_not_found")
        row = db.get(ImportRow, row_id)
        if row is None or row.job_id != job.id:
            raise ApiError("Import row not found for this job.", 404, "row_not_found")
        if not job.mapping_json:
            raise ApiError(
                "Run validation before editing rows.",
                409,
                "job_not_validated",
            )

        mapping = job.mapping_json
        if body.target_field:
            source = mapping.get(body.target_field)
            if source is None:
                raise ApiError(
                    "The target field is not mapped to a source column.",
                    400,
                    "target_field_not_mapped",
                )
        else:
            source = body.source_column
            if source not in (row.raw_data_json or {}):
                raise ApiError(
                    "The source column does not exist on this row.",
                    400,
                    "source_column_not_found",
                )

        raw_data = dict(row.raw_data_json or {})
        raw_data[source] = None if body.value is None else str(body.value)
        row.raw_data_json = raw_data

        summary = revalidate_row(db, job, row)
        response = {
            "row": row.to_dict(),
            "job": job.to_dict(),
            "summary": summary,
        }
    return jsonify(response)


@imports_bp.get("/imports/<int:job_id>/export")
def export_import(job_id: int):
    export_format = (request.args.get("format") or "json").strip().lower()
    if export_format not in {"json", "csv"}:
        raise ApiError("`format` must be either `json` or `csv`.", 400, "invalid_format")
    only_valid = _parse_bool(request.args.get("only_valid"), True)

    with session_scope() as db:
        job = get_job(db, job_id)
        if job is None:
            raise ApiError("Import job not found.", 404, "job_not_found")
        if job.status == "uploaded":
            raise ApiError(
                "Run validation before exporting this import.",
                409,
                "job_not_validated",
            )

        rows = load_rows(db, job.id)
        fields = job.schema.fields
        records = exporter.build_records(rows, fields, only_valid=only_valid)
        if export_format == "json":
            body = exporter.records_to_json(records)
            mimetype = "application/json"
        else:
            body = exporter.records_to_csv(records, fields)
            mimetype = "text/csv"

        filename = exporter.export_filename(job.original_filename, export_format)

    return Response(
        body,
        mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _paginate_rows(rows: list[ImportRow]):
    page_raw = request.args.get("page")
    page_size_raw = request.args.get("page_size")
    if page_raw is None and page_size_raw is None:
        return rows, None

    try:
        page = max(int(page_raw or 1), 1)
        page_size = int(page_size_raw or 100)
    except ValueError as exc:
        raise ApiError("`page` and `page_size` must be integers.", 400, "invalid_pagination") from exc

    page_size = min(max(page_size, 1), 1000)
    total = len(rows)
    start = (page - 1) * page_size
    return rows[start : start + page_size], {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
    }
