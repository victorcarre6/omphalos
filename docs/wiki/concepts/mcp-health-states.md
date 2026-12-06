---
type: concept
title: MCP health states
description: Four-state verdict of an MCP probe — critical keys, optional keys, declared servers.
tags: [mcp, probe, health]
sources:
  - id: s1
    resource: backend/mcps.py
  - id: s2
    resource: config/mcps.example.toml
  - id: s3
    resource: tests/tdd/test_mcps.py
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Catalogue entry
An entry describes what cannot be probed (purpose, repository, tools and their parameters, resources, known limits) and what can: `health_url`, the boolean keys expected in the probe body (`health_keys`, each `critical` or not) and the counters to display (`facts`). An HTTP entry without a probe URL is dropped: it could only show an invented badge[^s1][^s2].

# Verdict
| `status` | When |
|---|---|
| `healthy` | probe answered below 400 and every expected field and health key holds |
| `degraded` | a non-critical key is not true — the server works with a capability lost — or the code is a 4xx |
| `down` | a critical key is not true (whatever the HTTP code), an `expect` field differs, a 5xx without a parsable body, or a deployed server refuses the connection |
| `stopped` | `state = "declared"` and the connection is refused: catalogued but never started, not an incident |

A `stdio` server listens on no port: it is catalogued, never probed, and stays `unknown`[^s1][^s3].

# Reading the body
The body of a `503` is parsed like a `200`: that is where the dependency detail lives. Counters are shown because a green badge does not prove a populated index. An unparsable body falls back on the HTTP code: below 400 `healthy`, 4xx `degraded`, 5xx `down`[^s1][^s3].

[^s1]: Parser, probe and verdict.
[^s2]: Example catalogue with an optional dependency and a declared server.
[^s3]: Verdict and probe cases.
