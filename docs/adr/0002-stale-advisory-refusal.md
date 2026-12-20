# ADR 0002 — Stale-advisory refusal
Status: accepted (2026-12-20)
An advisory older than 12 hours produces STALE_ADVISORY for every
segment and allocates nothing. A stale fix can recall boats into
the storm's new path. Refusing is the product behaviour, not an
error: the sheet tells the coordinator exactly what to obtain
(a fresh official advisory) before any decision.
