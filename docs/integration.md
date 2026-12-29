# Booking platform integration

Proposed production boundary. The local simulation uses the browser only.

```mermaid
flowchart LR
  B[Booking platform] -->|Signed visit.created / visit.changed| I[Webhook inbox]
  I -->|Deduplicate event ID| P[(PostgreSQL)]
  B -->|GET /visits?date=tomorrow| A[Sync worker]
  A --> P
  U[Browser] -->|POST /turn or WS /voice| G[LangGraph]
  G -->|Reserve / release / promote| P
  G -->|Transcript and trace ID| M[(MongoDB)]
  P --> O[Transactional outbox]
  O -->|PATCH /visits/id with version| B
  O -->|handoff.requested| H[Human review queue]
  O -->|visit.confirmed / cancelled / promoted| N[Booking notifications]
```

- **Ownership.** Import external visit IDs, versions, local service dates and customer contact preferences. The booking platform owns availability. Reconcile tomorrow’s snapshot against webhook updates before opening a call.
- **Writes.** Persist customers, technicians, slots, visits, waitlist, call_responses and outbox events together. Send the same idempotency key on retry. For external inventory, require a successful conditional reservation before announcing confirmation.
- **Conflicts.** On a version conflict, refresh the schedule and offer alternatives. Keep the previous reservation until a replacement is accepted. Promote the earliest matching ticket under the schedule lock.
- **Failures.** Verify webhook signatures and timestamps, acknowledge only after durable inbox storage. Retry timeouts and 5xx with backoff. Quarantine exhausted retries, alert operations and reconcile ambiguous commits by event ID. Replay MongoDB audit events by trace ID after an outage.
- **Handoffs.** Prioritize urgent cases. Route unresolved cases with a reason, visit ID and restricted transcript link. Propagate opt-outs before further outreach. Require authenticated operators, scoped access, retention limits and redaction before enabling remote tracing.
