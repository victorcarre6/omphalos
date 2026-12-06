---
type: procedure
title: Tests and non-regression
description: make test under budget, make tnr on a frozen fictitious set, alternated latency.
tags: [tests, non-regression, latency, unittest]
sources:
  - id: s1
    resource: Makefile
  - id: s2
    resource: data/tnr/generate.py
  - id: s3
    resource: data/tnr/run.py
  - id: s4
    resource: data/tnr/latency.py
  - id: s5
    resource: tests/tnr/test_quality.py
  - id: s6
    resource: tests/toml_inline.py
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Commands
| Command | What it checks |
|---|---|
| `make test` | `tests/tdd/`, fast mocked unittest cases, under a 1 s budget enforced by `timeout` (2 × the measured median)[^s1] |
| `make tnr` | `tests/tnr/`: normalised outputs of 68 fictitious units against frozen references[^s5] |
| `TNR_LATENCE=1 make tnr` | adds `GET /api/status` latency against `data/tnr/latency.local.json`, a git-ignored per-machine reference[^s4] |
| `make tnr-refs` | regenerates `units.json` and `references.json`; manual only, never to make a change pass[^s1] |

# Non-regression set
- A seeded generator (`20261204`) produces 6 sources (fastfetch, Docker, MCP probe, Argos, catalogues, snapshot) × 4 states (ok, degraded, offline, malformed) on `example.lan` and `192.0.2.0/24` only[^s2].
- The parsers are deterministic, so the sample is the full set. Two path cells are defined by unit structure: declared vs deployed MCP servers offline, and snapshots stale by age vs by error[^s2].
- The runner freezes the clock, mocks `urlopen`, the Argos fetch and the Docker client, and writes catalogues to a temporary TOML file through `tests/toml_inline.py` (`tomllib` only reads). When a file format changes, only the runner changes; the frozen references stay the proof[^s3][^s6].

# Guards
- Three planted regressions (`run.MUTATIONS`: GPU percentage, declared shown as down, freshness ignored) must each change at least one output[^s3][^s5].
- Latency alternates a frozen baseline tree and the current tree (6 rounds × 30 GET). Tolerance is twice the spread of the baseline medians; an overrun counts only after a second series[^s4].
- Pitfall: the request handler logs every request to stdout, so the bench reads only the last line of the child process[^s4].

[^s1]: Targets and budget.
[^s2]: Seeded fictitious generator.
[^s3]: Runner, mocks and planted regressions.
[^s4]: Latency bench and alternated control.
[^s5]: Reference comparison and sensitivity test.
[^s6]: Minimal TOML writer for fixtures.
