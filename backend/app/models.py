"""SQLAlchemy models and JSON serializers for the Phase 1 data model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .db_types import JSONType


def utcnow() -> datetime:
    """Naive UTC timestamp (portable across MySQL and SQLite)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def isoformat(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


class Base(DeclarativeBase):
    pass


class TargetSchema(Base):
    __tablename__ = "target_schemas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    fields_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    import_jobs: Mapped[list["ImportJob"]] = relationship(
        back_populates="schema", cascade="all, delete-orphan"
    )

    @property
    def fields(self) -> list[dict[str, Any]]:
        payload = self.fields_json or []
        if isinstance(payload, dict):  # forwards-compatible with {"fields": [...]}
            payload = payload.get("fields", [])
        return list(payload)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "fields": self.fields,
            "created_at": isoformat(self.created_at),
        }


class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    schema_id: Mapped[int] = mapped_column(
        ForeignKey("target_schemas.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="uploaded", nullable=False, index=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mapping_json: Mapped[dict[str, str] | None] = mapped_column(JSONType, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    schema: Mapped[TargetSchema] = relationship(back_populates="import_jobs")
    rows: Mapped[list["ImportRow"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="ImportRow.row_number"
    )

    def to_dict(self, include_schema_name: bool = True) -> dict[str, Any]:
        payload = {
            "id": self.id,
            "schema_id": self.schema_id,
            "original_filename": self.original_filename,
            "status": self.status,
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "invalid_rows": self.invalid_rows,
            "mapping": self.mapping_json or {},
            "created_at": isoformat(self.created_at),
        }
        if include_schema_name and self.schema is not None:
            payload["schema_name"] = self.schema.name
        return payload


class ImportRow(Base):
    __tablename__ = "import_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("import_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_data_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    mapped_data_json: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    errors_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)

    job: Mapped[ImportJob] = relationship(back_populates="rows")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "job_id": self.job_id,
            "row_number": self.row_number,
            "raw_data": self.raw_data_json or {},
            "mapped_data": self.mapped_data_json or {},
            "is_valid": bool(self.is_valid),
            "errors": self.errors_json or [],
        }
