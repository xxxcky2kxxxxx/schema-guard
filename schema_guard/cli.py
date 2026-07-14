"""Command line front end: read JSONL, validate rows, fill the quarantine."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .model import Schema, SchemaError, ValidationIssue, validate_row

EXIT_OK = 0
EXIT_REJECTED = 1
EXIT_USAGE = 2

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS rejected (
    line_no  INTEGER PRIMARY KEY,
    payload  TEXT NOT NULL,
    issues   TEXT NOT NULL,
    seen_at  TEXT NOT NULL
)
"""


class Quarantine:
    """Thin wrapper around the sqlite table that holds rejected rows."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.conn = sqlite3.connect(str(path))
        self.conn.execute(SCHEMA_SQL)
        self.conn.commit()

    def add(self, line_no: int, payload: str, issues: Iterable[ValidationIssue]) -> None:
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        encoded = json.dumps([issue.as_dict() for issue in issues])
        self.conn.execute(
            "INSERT OR REPLACE INTO rejected (line_no, payload, issues, seen_at)"
            " VALUES (?, ?, ?, ?)",
            (line_no, payload, encoded, stamp),
        )

    def count(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM rejected").fetchone()
        return int(row[0])

    def close(self) -> None:
        self.conn.commit()
        self.conn.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="schema-guard",
        description="Validate model JSON responses and quarantine the bad ones.",
    )
    parser.add_argument("responses", type=Path, help="JSONL file with model responses")
    parser.add_argument("--schema", type=Path, required=True, help="schema JSON document")
    parser.add_argument("--quarantine", type=Path, default=Path("quarantine.db"))
    parser.add_argument("--report", type=Path, default=None, help="write a JSON summary here")
    parser.add_argument("--strict", action="store_true", help="reject unknown keys")
    return parser


def run(args: argparse.Namespace) -> int:
    try:
        schema = Schema.load(args.schema)
    except SchemaError as exc:
        print(f"schema error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.strict:
        schema = Schema(fields=schema.fields, strict=True)
    try:
        lines = args.responses.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print(f"cannot read {args.responses}: {exc}", file=sys.stderr)
        return EXIT_USAGE

    store = Quarantine(args.quarantine)
    accepted = 0
    rejected = 0
    try:
        for line_no, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                row: Any = json.loads(line)
            except json.JSONDecodeError as exc:
                store.add(line_no, line, [ValidationIssue("<row>", "json", str(exc))])
                rejected += 1
                continue
            if not isinstance(row, dict):
                store.add(line_no, line, [ValidationIssue("<row>", "shape", "row is not an object")])
                rejected += 1
                continue
            issues = validate_row(schema, row)
            if issues:
                store.add(line_no, line, issues)
                rejected += 1
            else:
                accepted += 1
        store.conn.commit()
    finally:
        total = store.count()
        store.close()

    summary = {
        "responses": str(args.responses),
        "schema": str(args.schema),
        "accepted": accepted,
        "rejected": rejected,
        "quarantined": total,
    }
    if args.report is not None:
        args.report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"accepted={accepted} rejected={rejected} quarantined={total}")
    return EXIT_REJECTED if rejected else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    return run(build_parser().parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
