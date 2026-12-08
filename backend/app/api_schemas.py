"""Pydantic request/response contracts for the public API."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FieldType = Literal["string", "email", "number", "integer", "date", "boolean"]


class FieldDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(
        min_length=1,
        max_length=80,
        pattern=r"^[A-Za-z_][A-Za-z0-9_]*$",
        description="Target field key, for example `email` or `plan_tier`.",
    )
    type: FieldType = "string"
    required: bool = False
    allowed_values: list[str] | None = None
    regex: str | None = None

    @field_validator("allowed_values")
    @classmethod
    def _clean_allowed_values(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = [value.strip() for value in values if value.strip()]
        if not cleaned:
            raise ValueError("allowed_values must contain at least one non-empty value.")
        return cleaned

    @field_validator("regex")
    @classmethod
    def _validate_regex(cls, pattern: str | None) -> str | None:
        if pattern is None:
            return None
        pattern = pattern.strip()
        if not pattern:
            return None
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid regular expression: {exc}") from exc
        return pattern


class TargetSchemaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    fields: list[FieldDefinition] = Field(min_length=1, max_length=100)

    @field_validator("description")
    @classmethod
    def _empty_description_to_none(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()

    @model_validator(mode="after")
    def _unique_field_names(self) -> "TargetSchemaCreate":
        names = [field.name.lower() for field in self.fields]
        if len(names) != len(set(names)):
            raise ValueError("Field names must be unique (case-insensitive).")
        return self


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mapping: dict[str, str] = Field(default_factory=dict)

    @field_validator("mapping")
    @classmethod
    def _clean_mapping(cls, mapping: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for target, source in mapping.items():
            if not isinstance(target, str) or not isinstance(source, str):
                raise ValueError("Mapping keys and values must be strings.")
            target = target.strip()
            source = source.strip()
            if not target or not source:
                raise ValueError("Mapping entries cannot be empty.")
            cleaned[target] = source
        return cleaned


class RowUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_field: str | None = None
    source_column: str | None = None
    value: str | int | float | bool | None = None

    @model_validator(mode="after")
    def _one_identifier(self) -> "RowUpdateRequest":
        if bool(self.target_field) == bool(self.source_column):
            raise ValueError("Provide exactly one of `target_field` or `source_column`.")
        return self
