"""schema_guard checks model JSON responses against a small JSON schema."""

from .model import FieldRule, Schema, SchemaError, ValidationIssue, validate_row

__all__ = ["FieldRule", "Schema", "SchemaError", "ValidationIssue", "validate_row"]
__version__ = "0.1.0"
