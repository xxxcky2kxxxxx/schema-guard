# schema-guard

Small CLI that reads a JSONL file of model responses, checks every row
against a schema you control, and copies the bad rows into a SQLite
quarantine table so they can be inspected later.

## Quick start

```console
$ python -m schema_guard.cli responses.jsonl --schema out.schema.json
accepted=42 rejected=3 quarantined=3
```

Rows that pass are only counted; the input file is never rewritten. Rows
that fail are stored with the list of issues, so nothing is lost.

## Schema file

The schema is plain JSON, no draft spec required:

```json
{
  "strict": false,
  "fields": [
    {"name": "id", "type": "integer", "min": 1},
    {"name": "answer", "type": "string"},
    {"name": "score", "type": "number", "min": 0, "max": 1, "required": false},
    {"name": "label", "type": "string", "pattern": "^[a-z][a-z0-9-]*$"}
  ]
}
```

Supported types are `string`, `integer`, `number`, `boolean`, `object`
and `array`. Set `strict` to `true` when unknown keys should also fail.

## Options

| Flag | Default | Meaning |
| --- | --- | --- |
| `responses` | required | JSONL file to read |
| `--schema` | required | schema document |
| `--quarantine` | `quarantine.db` | SQLite file for rejected rows |
| `--report` | none | write a JSON summary to this path |
| `--strict` | off | treat unknown keys as errors |

Exit codes: `0` everything passed, `1` at least one row was rejected,
`2` the schema or the input file could not be read.

## Inside the quarantine

```console
$ sqlite3 quarantine.db 'SELECT line_no, issues FROM rejected LIMIT 1;'
1|[{"field": "id", "code": "minimum", "detail": "below 1"}]
```

Every rejected row keeps its payload, its issues and a UTC timestamp.
Re-running the tool replaces earlier entries for the same line number.

## Project layout

```text
schema_guard/model.py   field rules, schema loading, validate_row
schema_guard/cli.py     argparse entry point and sqlite store
tests/                  unittest coverage for the model layer
```

## Development

```console
$ git clone https://github.com/xxxcky2kxxxxx/schema-guard
$ python -m unittest discover -s tests
```

Nothing outside the standard library is imported, so there is no
virtualenv step and no lockfile to keep in sync.

## Limitations

Schemas describe a flat set of fields; nested objects are checked for
type only. The quarantine is keyed by line number, which suits one file
per run rather than a shared queue. Licensed under MIT.
