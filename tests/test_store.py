import unittest

from eco_education_event_ledger import EcoEducationEventLedgerStore


def enrollment(learner_id: str = "learner-1") -> dict[str, object]:
    return {
        "event_type": "learner.enrolled",
        "entity_id": learner_id,
        "course_id": "course-1",
        "occurred_at": "2026-09-01T09:00:00+00:00",
        "data": {"term": "autumn"},
    }


class EventLedgerTests(unittest.TestCase):
    def test_append_order_pagination_and_integrity(self) -> None:
        store = EcoEducationEventLedgerStore(":memory:")
        first = store.append(enrollment())
        second = store.append(
            {
                "event_type": "course.completed",
                "entity_id": "learner-1",
                "course_id": "course-1",
                "occurred_at": "2026-12-01T12:15:00Z",
                "data": {"grade": "A"},
            }
        )

        self.assertEqual((first["sequence"], second["sequence"]), (1, 2))
        self.assertEqual(store.events(after_sequence=1)[0]["event"]["event_type"], "course.completed")
        self.assertTrue(store.verify())

    def test_rejects_invalid_domain_events_without_appending(self) -> None:
        store = EcoEducationEventLedgerStore(":memory:")
        invalid_events = [
            {"event_type": "attendance", "entity_id": "learner-1"},
            {"event_type": [], "entity_id": "learner-1"},
            {"event_type": "learner.enrolled", "entity_id": "learner-1"},
            {
                **enrollment(),
                "occurred_at": "2026-09-01T09:00:00",
            },
            {**enrollment(), "data": {"unsupported": object()}},
        ]
        for event in invalid_events:
            with self.subTest(event=event.get("event_type")):
                with self.assertRaises(ValueError):
                    store.append(event)
        self.assertEqual(store.events(), [])
        self.assertTrue(store.verify())

    def test_verification_detects_payload_tampering(self) -> None:
        store = EcoEducationEventLedgerStore(":memory:")
        store.append(enrollment())
        with store._connect() as connection:
            connection.execute(
                "UPDATE events SET payload = ? WHERE sequence = 1",
                ('{"event_type":"course.created"}',),
            )
        self.assertFalse(store.verify())

    def test_rejects_invalid_pagination(self) -> None:
        store = EcoEducationEventLedgerStore(":memory:")
        with self.assertRaises(ValueError):
            store.events(after_sequence=-1)
        with self.assertRaises(ValueError):
            store.events(limit=0)


if __name__ == "__main__":
    unittest.main()
