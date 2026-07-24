import json
import tempfile
import unittest
from pathlib import Path

from schema_guard.model import FieldRule, Schema, SchemaError, validate_row


def make_schema(**overrides):
    raw = {
        "fields": [
            {"name": "id", "type": "integer", "min": 1, "max": 999},
            {"name": "label", "type": "string", "pattern": "^[a-z][a-z0-9-]*$"},
            {"name": "tags", "type": "array", "required": False},
        ]
    }
    raw.update(overrides)
    return Schema.from_dict(raw)


class FieldRuleTest(unittest.TestCase):
    def test_unknown_type_is_refused(self):
        with self.assertRaises(SchemaError):
            FieldRule.from_dict({"name": "x", "type": "date"})

    def test_broken_pattern_is_refused(self):
        with self.assertRaises(SchemaError):
            FieldRule.from_dict({"name": "x", "pattern": "("})

    def test_name_is_required(self):
        with self.assertRaises(SchemaError):
            FieldRule.from_dict({"type": "string"})

    def test_bool_is_not_an_integer(self):
        rule = FieldRule(name="count", type="integer")
        self.assertFalse(rule.accepts(True))
        self.assertTrue(rule.accepts(7))


class SchemaTest(unittest.TestCase):
    def test_duplicate_fields_fail(self):
        with self.assertRaises(SchemaError):
            Schema.from_dict({"fields": [{"name": "a"}, {"name": "a"}]})

    def test_empty_field_list_fails(self):
        with self.assertRaises(SchemaError):
            Schema.from_dict({"fields": []})

    def test_load_reads_a_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.schema.json"
            path.write_text(json.dumps({"fields": [{"name": "id", "type": "integer"}]}), encoding="utf-8")
            schema = Schema.load(path)
        self.assertEqual(schema.names, {"id"})

    def test_load_reports_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(SchemaError):
                Schema.load(path)


class ValidateRowTest(unittest.TestCase):
    def test_clean_row_has_no_issues(self):
        self.assertEqual(validate_row(make_schema(), {"id": 4, "label": "answer-1"}), [])

    def test_missing_required_field(self):
        issues = validate_row(make_schema(), {"id": 4})
        self.assertEqual([(i.field, i.code) for i in issues], [("label", "missing")])

    def test_optional_field_may_be_absent(self):
        self.assertEqual(validate_row(make_schema(), {"id": 4, "label": "a"}), [])

    def test_range_and_pattern_are_both_reported(self):
        issues = validate_row(make_schema(), {"id": 0, "label": "Bad Label"})
        self.assertEqual(sorted(issue.code for issue in issues), ["minimum", "pattern"])

    def test_strict_schema_flags_extra_fields(self):
        issues = validate_row(make_schema(strict=True), {"id": 2, "label": "ok", "extra": True})
        self.assertEqual([(i.field, i.code) for i in issues], [("extra", "unexpected")])


if __name__ == "__main__":
    unittest.main()
