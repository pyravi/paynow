# ADR 0002: PostgreSQL-native double-entry ledger

Status: accepted (implementation in Sprint 3). Immutable entries, balanced transactions, integer paise, idempotency keys,
row locking for reservations, compensating entries for corrections. Blnk may be integrated later behind a ledger interface;
there must never be two independently editable balance sources.
