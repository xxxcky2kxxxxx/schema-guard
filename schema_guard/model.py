"""Data model and validation rules for schema_guard.

Only the standard library is used here, so the checker can run inside a
bare python image with no install step.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

SUPPORTED_TYPES = ("string", "integer", "number", "boolean", "object", "array")

_CHECKERS: dict[str, Callable[[Any], bool]] = {
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
}


class SchemaError(ValueError):
    """Raised when the schema document itself cannot be used."""


@dataclass(frozen=True)
class FieldRule:
    """One expected field in a model response."""

    name: str
    type: str = "string"
    required: bool = True
    minimum: float | None = None
    maximum: float | None = None
    pattern: str | None = None

    def accepts(self, value: Any) -> bool:
        checker = _CHECKERS.get(self.type)
        if checker is None:
            raise SchemaError(f"unknown type {self.type!r} on field {self.name!r}")
        return checker(value)

    def problems(self, value: Any) -> list["ValidationIssue"]:
        found: list[ValidationIssue] = []
        if not self.accepts(value):
            found.append(ValidationIssue(self.name, "type", f"expected {self.type}"))
            return found
        if isinstance(value, str) and self.pattern is not None:
            if re.search(self.pattern, value) is None:
                found.append(ValidationIssue(self.name, "pattern", f"does not match {self.pattern}"))
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if self.minimum is not None and value < self.minimum:
                found.append(ValidationIssue(self.name, "minimum", f"below {self.minimum}"))
            if self.maximum is not None and value > self.maximum:
                found.append(ValidationIssue(self.name, "maximum", f"above {self.maximum}"))
        return found

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "FieldRule":
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            raise SchemaError("each field needs a non-empty name")
        kind = raw.get("type", "string")
        if kind not in SUPPORTED_TYPES:
            raise SchemaError(f"field {name!r} uses unsupported type {kind!r}")
        pattern = raw.get("pattern")
        if pattern is not None:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise SchemaError(f"field {name!r} has a broken pattern: {exc}") from exc
        return cls(
            name=name,
            type=kind,
            required=bool(raw.get("required", True)),
            minimum=raw.get("min"),
            maximum=raw.get("max"),
            pattern=pattern,
        )


@dataclass(frozen=True)
class ValidationIssue:
    """A single reason why a row was rejected."""

    field: str
    code: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"field": self.field, "code": self.code, "detail": self.detail}


@dataclass(frozen=True)
class Schema:
    """An ordered collection of field rules plus a strictness flag."""

    fields: tuple[FieldRule, ...] = ()
    strict: bool = False

    @property
    def names(self) -> set[str]:
        return {rule.name for rule in self.fields}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Schema":
        if not isinstance(raw, dict):
            raise SchemaError("schema must be a JSON object")
        raw_fields = raw.get("fields")
        if not isinstance(raw_fields, list) or not raw_fields:
            raise SchemaError("schema needs a non-empty 'fields' list")
        rules = tuple(FieldRule.from_dict(item) for item in raw_fields)
        seen: set[str] = set()
        for rule in rules:
            if rule.name in seen:
                raise SchemaError(f"duplicate field {rule.name!r}")
            seen.add(rule.name)
        return cls(fields=rules, strict=bool(raw.get("strict", False)))

    @classmethod
    def load(cls, path: Path) -> "Schema":
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise SchemaError(f"cannot read {path}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise SchemaError(f"{path} is not valid JSON: {exc}") from exc
        return cls.from_dict(raw)


def validate_row(schema: Schema, row: dict[str, Any]) -> list[ValidationIssue]:
    """Return every problem found in the row; an empty list means accepted."""
    issues: list[ValidationIssue] = []
    for rule in schema.fields:
        if rule.name not in row:
            if rule.required:
                issues.append(ValidationIssue(rule.name, "missing", "required field is absent"))
            continue
        value = row[rule.name]
        if value is None:
            if rule.required:
                issues.append(ValidationIssue(rule.name, "null", "required field is null"))
            continue
        issues.extend(rule.problems(value))
    if schema.strict:
        for extra in sorted(set(row) - schema.names):
            issues.append(ValidationIssue(extra, "unexpected", "field is not in the schema"))
    return issues
