"""Run an in-memory education event ledger example."""

import json

from . import EcoEducationEventLedgerStore


def main() -> None:
    store = EcoEducationEventLedgerStore(":memory:")
    record = store.append(
        {
            "event_type": "learner.enrolled",
            "entity_id": "learner-104",
            "course_id": "course-python-foundations",
            "occurred_at": "2026-09-01T09:00:00+00:00",
            "data": {"term": "autumn-2026"},
        }
    )
    print(json.dumps(record, indent=2))
    print(f"integrity_verified={store.verify()}")


if __name__ == "__main__":
    main()
