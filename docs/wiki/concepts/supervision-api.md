---
type: concept
title: Supervision API
description: Read routes, cache fields and freshness of every published snapshot.
tags: [api, snapshots, freshness, json]
sources:
  - id: s1
    resource: backend/server.py
  - id: s2
    resource: backend/snapshots.py
  - id: s3
    resource: backend/docker_client.py
  - id: s4
    resource: tests/tdd/test_snapshots.py
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Routes
| Route | Body | Notes |
|---|---|---|
| `GET /api/health` | `{"status": "ok"}` | process liveness only |
| `GET /api/status` | `services[]`, `checks[]`, `machines[]`, `host` + cache fields | `503 {"error": "Status unavailable"}` before the first snapshot |
| `POST /api/status/refresh` | `202 {"generated_at": …}` | reference generation; requests during a running cycle join it |
| `GET /api/argos/status` | `ia` / `cyber` × `progress` / `history`, each an envelope | read from the catalogue service whose id is `argos` |
| `GET /api/containers?view=summary` | `containers[]` (5 string fields) + cache fields | `null` before the first success, `[]` when empty |
| `GET /api/containers` | detailed view: inspection and log tail per container | built on demand from the same inventory |
| `GET /api/mcps` | one entry per catalogued MCP server with its probe | own in-memory cache |
| `GET` / `POST /api/kiosk` | active kiosk view | see [Containers and kiosk](/components/containers-and-kiosk.md) |

All GET routes read published snapshots and never trigger a collection[^s1][^s2].

# Cache fields
Every published snapshot carries four fields[^s2]:
- `generated_at`: end of the last successful, stored collection (Unix seconds, may be fractional), `null` until the first success;
- `checked_at`: end of the last attempt, failed or timed out included;
- `error`: message of the last failed attempt, or `null`;
- `freshness`: `fresh` (last attempt succeeded and age ≤ interval + budget), `stale` (last success kept after an error or beyond that age), `unavailable` (no success yet, value `null`).

Per-target `checked_at` inside `checks[]` and `machines[]` are integer seconds and date the measurement of that target, not the snapshot[^s1].

# Status entries
- `checks[].status` is `healthy`, `degraded` or `down`; `status_code` is the HTTP code or `null` when no response arrived; `latency_ms` includes failed attempts[^s1].
- `machines[].status` is `online` or `offline`; `source` is `local`, `relay` or `mount`; `metrics` is a [LAN Metrics 1.0](/concepts/lan-metrics-format.md) object or `null`[^s1].
- `host` keeps the legacy flat view of the local machine for older consumers[^s1].
- A down target is a valid result of a cycle; a failed cycle keeps the previous checks and their dates[^s1][^s4].

[^s1]: Routes, probes and status assembly.
[^s2]: Snapshot store, publication and freshness.
[^s3]: Container inventory and summary.
[^s4]: Cold start, SQLite recovery, slow collectors, concurrent refresh.
