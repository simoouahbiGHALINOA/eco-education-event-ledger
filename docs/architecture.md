# Architecture: education event ledger

## Purpose and domain

The package records auditable education lifecycle facts: course creation and updates, learner enrollment and completion, cohort creation and enrollment, assessment results, and learning-resource publication. A fact is immutable once appended; corrections should be represented as additional domain events rather than rewriting the original.

## Event contract

Every event includes a supported `event_type`, its corresponding `entity_type`, a non-empty `entity_id`, and a timezone-aware ISO-8601 `occurred_at`. `event_id` is generated when omitted. Optional relationship IDs (`learner_id`, `course_id`, `cohort_id`, `actor_id`) and a JSON object in `data` capture contextual information. Course enrollment/completion and cohort enrollment enforce their required relationship IDs.

## Persistence and integrity

SQLite stores canonical JSON payloads in sequence order. `append` normalizes and validates the event, enters `BEGIN IMMEDIATE`, reads the current tail, then inserts the next sequence and SHA-256 digest in the same transaction. Each digest covers the sequence number, preceding digest, and canonical payload; the first record links to a fixed zero digest. This serializes competing writers and makes accidental edits, deletion, insertion, and reordering detectable.

`events(after_sequence, limit)` supplies bounded forward pagination. `verify()` checks contiguous numbering, payload schema and canonical representation, and every digest link. The store is local and synchronous; it does not claim authorization, non-repudiation, replication, or protection against a privileged actor rebuilding the database and all hashes.

## Module boundaries

- `EcoEducationEventLedgerStore`: SQLite schema, event validation, append, pagination, and chain verification.
- `__main__`: deterministic in-memory demonstration without creating a database file.
- `tests`: domain validation, required relations, pagination, integrity, and tamper-detection coverage.
