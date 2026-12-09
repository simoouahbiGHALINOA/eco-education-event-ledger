"""Append-only, verifiable education activity events backed by SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any, Mapping
from uuid import UUID, uuid4

_GENESIS = "0" * 64
_EVENT_ENTITIES = {
    "assessment.recorded": "assessment",
    "cohort.created": "cohort",
    "cohort.enrolled": "learner",
    "course.completed": "learner",
    "course.created": "course",
    "course.updated": "course",
    "learner.enrolled": "learner",
    "resource.published": "resource",
}


def _canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _digest(sequence: int, previous: str, payload: str) -> str:
    material = json.dumps(
        [sequence, previous, payload], separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class EcoEducationEventLedgerStore:
    """Persist and verify a hash-chained sequence of education domain events."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        self._memory_uri = (
            f"file:education-ledger-{uuid4().hex}?mode=memory&cache=shared"
            if self.database == ":memory:"
            else None
        )
        self._memory_anchor = (
            sqlite3.connect(self._memory_uri, uri=True) if self._memory_uri else None
        )
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS events "
                "(sequence INTEGER PRIMARY KEY, payload TEXT NOT NULL, digest TEXT NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        if self._memory_uri is not None:
            return sqlite3.connect(self._memory_uri, uri=True, timeout=30)
        return sqlite3.connect(self.database, timeout=30)

    @staticmethod
    def _normalize_event(event: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(event, Mapping):
            raise ValueError("event must be a mapping")
        event_type = event.get("event_type")
        if not isinstance(event_type, str) or event_type not in _EVENT_ENTITIES:
            raise ValueError(f"unsupported education event_type: {event_type!r}")

        entity_type = event.get("entity_type", _EVENT_ENTITIES[event_type])
        if entity_type != _EVENT_ENTITIES[event_type]:
            raise ValueError(f"{event_type} requires entity_type {_EVENT_ENTITIES[event_type]!r}")
        entity_id = event.get("entity_id")
        if not isinstance(entity_id, str) or not entity_id.strip() or len(entity_id) > 128:
            raise ValueError("entity_id must be a non-empty string of at most 128 characters")

        occurred_at = event.get("occurred_at")
        if occurred_at is None:
            occurred_at = datetime.now(timezone.utc).isoformat()
        if not isinstance(occurred_at, str):
            raise ValueError("occurred_at must be an ISO-8601 timestamp")
        try:
            parsed_at = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("occurred_at must be an ISO-8601 timestamp") from exc
        if parsed_at.tzinfo is None:
            raise ValueError("occurred_at must include a timezone")

        event_id = event.get("event_id")
        if event_id is None:
            event_id = str(uuid4())
        if not isinstance(event_id, str):
            raise ValueError("event_id must be a UUID string")
        try:
            event_id = str(UUID(event_id))
        except ValueError as exc:
            raise ValueError("event_id must be a UUID string") from exc
        normalized: dict[str, Any] = {
            "event_id": event_id,
            "event_type": event_type,
            "entity_type": entity_type,
            "entity_id": entity_id.strip(),
            "occurred_at": occurred_at,
        }
        for field in ("learner_id", "course_id", "cohort_id", "actor_id"):
            value = event.get(field)
            if value is not None:
                if not isinstance(value, str) or not value.strip() or len(value) > 128:
                    raise ValueError(f"{field} must be a non-empty string of at most 128 characters")
                normalized[field] = value.strip()
        if event_type in {"learner.enrolled", "course.completed"} and not normalized.get("course_id"):
            raise ValueError(f"{event_type} requires course_id")
        if event_type == "cohort.enrolled" and not normalized.get("cohort_id"):
            raise ValueError("cohort.enrolled requires cohort_id")
        data = event.get("data", {})
        if not isinstance(data, Mapping):
            raise ValueError("data must be a mapping")
        try:
            normalized["data"] = json.loads(_canonical_json(data))
        except (TypeError, ValueError) as exc:
            raise ValueError("event data must contain JSON-serializable values") from exc
        try:
            _canonical_json(normalized)
        except (TypeError, ValueError) as exc:
            raise ValueError("event data must contain JSON-serializable values") from exc
        return normalized

    def append(self, event: Mapping[str, Any]) -> dict[str, Any]:
        """Validate and atomically append an event, returning its sequence and digest."""
        normalized = self._normalize_event(event)
        encoded = _canonical_json(normalized)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT sequence, digest FROM events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            sequence = 1 if row is None else row[0] + 1
            previous = _GENESIS if row is None else row[1]
            digest = _digest(sequence, previous, encoded)
            connection.execute(
                "INSERT INTO events(sequence, payload, digest) VALUES (?, ?, ?)",
                (sequence, encoded, digest),
            )
        return {"sequence": sequence, "event": normalized, "digest": digest}

    def events(self, *, after_sequence: int = 0, limit: int = 100) -> list[dict[str, Any]]:
        """Return persisted events in sequence order, with an exclusive cursor."""
        if isinstance(after_sequence, bool) or not isinstance(after_sequence, int) or after_sequence < 0:
            raise ValueError("after_sequence must be a non-negative integer")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT sequence, payload, digest FROM events "
                "WHERE sequence > ? ORDER BY sequence LIMIT ?",
                (after_sequence, limit),
            ).fetchall()
        return [
            {"sequence": sequence, "event": json.loads(payload), "digest": digest}
            for sequence, payload, digest in rows
        ]

    def verify(self) -> bool:
        """Check sequence continuity, event validity, canonical encoding, and every digest."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT sequence, payload, digest FROM events ORDER BY sequence"
            ).fetchall()
        previous = _GENESIS
        for expected, (sequence, encoded, digest) in enumerate(rows, start=1):
            if sequence != expected:
                return False
            try:
                event = json.loads(encoded)
                normalized = self._normalize_event(event)
                if _canonical_json(normalized) != encoded:
                    return False
            except (TypeError, ValueError, json.JSONDecodeError):
                return False
            calculated = _digest(sequence, previous, encoded)
            if digest != calculated:
                return False
            previous = digest
        return True


__all__ = ["EcoEducationEventLedgerStore"]
