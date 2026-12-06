---
type: component
title: Snapshots
description: Background collectors, SQLite durability, budgets and late results.
tags: [snapshots, sqlite, cache, collectors]
sources:
  - id: s1
    resource: backend/snapshots.py
  - id: s2
    resource: backend/server.py
  - id: s3
    resource: docker-compose.yml
  - id: s4
    resource: tests/tdd/test_snapshots.py
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Publication
Each source (`status`, `docker`, and the four Argos envelopes) has its own interval and collection budget. Readers get the last value published in memory; a GET never starts a collection. At start-up SQLite restores, per source, the last success with its date and the outcome and date of the last attempt[^s1][^s2].

| Source | Interval | Budget |
|---|---:|---:|
| `status` | 10 s (`OMPHALOS_CACHE_SECONDS`) | 8 s |
| `docker` | 5 s | 3 s |
| `argos.<mode>.progress` | 5 s | 3 s |
| `argos.<mode>.history` | 30 s | 3 s |

# Failures and late results
- A source runs at most one collection at a time. A collection over budget is recorded as a failure; the stuck collector must finish before the next call of that source, and its late result is discarded. Other sources and their readers stay available[^s1][^s4].
- A failed collection keeps the last success, marked `stale`, so a consumer can keep showing it with its original date[^s1].
- A successful request can describe an unavailable target: that is data, not a collection error[^s2].
- The refresh POST joins any running or pending cycle and answers with the generation to exceed[^s2].

# Storage
One SQLite row per source, written in a transaction, in the Compose volume mounted at `/var/lib/omphalos` (database `state/snapshots.sqlite3`, overridable with `OMPHALOS_SNAPSHOT_DB`). It survives image rebuilds; outside Compose the default lives under `~/.local/state/omphalos/`[^s1][^s3].

[^s1]: Store, sources, budgets and freshness.
[^s2]: Source wiring, refresh route and status assembly.
[^s3]: Volume and read-only root filesystem.
[^s4]: Concurrency, date recovery, row replacement, partial Argos outage.
