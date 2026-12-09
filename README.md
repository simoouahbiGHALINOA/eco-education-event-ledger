# eco-education-event-ledger

An append-only Python event ledger for academic and course activity. It validates education events, assigns a stable sequence, and links each canonical JSON record to the previous SHA-256 digest so accidental edits and gaps can be detected.

## Supported event types

`course.created`, `course.updated`, `learner.enrolled`, `course.completed`, `cohort.created`, `cohort.enrolled`, `assessment.recorded`, and `resource.published`. Each event has an entity type and ID, a timezone-aware ISO-8601 timestamp, and optional course/cohort/learner/actor references and JSON data. Enrollment and completion events require a course ID; cohort enrollment requires a cohort ID.

## Quick start

Requires Python 3.11 or newer. The core uses only the standard library.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e '.[dev]'
python -m eco_education_event_ledger
```

```python
from eco_education_event_ledger import EcoEducationEventLedgerStore

ledger = EcoEducationEventLedgerStore("education.sqlite")
record = ledger.append({
    "event_type": "learner.enrolled",
    "entity_id": "learner-104",
    "course_id": "course-python-foundations",
    "occurred_at": "2026-09-01T09:00:00+00:00",
    "data": {"term": "autumn-2026"},
})
print(record["sequence"], ledger.verify())
print(ledger.events(after_sequence=0, limit=100))
```

`append` performs a write-locked transaction so concurrent writers receive unique sequence numbers. `events` supports an exclusive sequence cursor. `verify` checks domain validity, canonical encoding, contiguous sequence numbers, and every digest from the genesis record. This local ledger provides tamper evidence, not cryptographic proof against an administrator who can rewrite the entire database and chain.

## Development

```powershell
python -m unittest discover -s tests -v
ruff check .
python -m compileall -q src tests
python -m pip wheel --no-deps --no-build-isolation . -w dist
```

See [architecture](docs/architecture.md) and the [project page](https://simoouahbiGHALINOA.github.io/eco-education-event-ledger/).
