# AgentRT: English summary

The main README and REPORT are in Russian. This file is a short English overview.

## What it is
A custom event-driven runtime (harness) for long-running agent tasks. Scenario: a report-preparation agent (fetch documents, extract, draft with an LLM, human approval, save and publish to a test service).

## Stack and guarantees
- Durable state: SQLite (WAL) with triggers; terminal states are immutable (trigger `trg_terminal_immutable`); transitions use compare-and-set (`Store._cas`).
- Delivery: worker leases (lease 3.0 s, heartbeat 0.25 s), retries with backoff 0.5-8.0 s, max_attempts 4; transient vs permanent errors.
- Idempotency: unique index on (tenant_id, idempotency_key) for job creation; idempotency key for publication; event deduplication via `events` / `event_receipts`.
- Scheduling: deficit round robin with aging; global and per-tenant concurrency limits; queue limit returns HTTP 429 (REJECTED / queue_full); optional `max_queue_per_tenant`.
- Jobs waiting for approval (WAITING_EVENT) do not occupy execution slots.

## Guarantee boundaries
LLM and tool calls are at-least-once. Exactly-once is claimed only for the logical publication (idempotency key plus unique constraint), within the boundary of this database and the test publisher service.

## Limitations
Single node and single SQLite writer, synchronous=NORMAL, outbox without a dead-letter queue, `recover_own` trusts the worker name, small samples in some experiments, no confidence intervals, race outcome proportions in E5 are not reproducible (invariants are).

## Run
See README.md and the scripts/ directory (`scripts/test.sh`, `scripts/run_all_experiments.sh`, `scripts/report.sh`). Details and raw data: REPORT.md, results/.
