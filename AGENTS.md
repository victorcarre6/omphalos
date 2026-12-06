# AGENTS.md — Omphalos

Instructions for coding agents (Codex, Claude Code, …) working on this repository. `CLAUDE.md` imports this file.

**If `AGENTS.local.md` exists at the repository root, read it first**: it holds the instructions specific to one machine or deployment (paths, hosts, deploy steps). It is git-ignored and must never be committed or copied into a versioned file. Claude Code loads it through `CLAUDE.local.md`, also git-ignored.

## Project

Home page for a LAN: a service catalogue with health probes, and views for Docker containers, MCP servers, machines and overall health, plus control of a kiosk screen. Python standard-library backend (no dependency), React 19 + Vite + TypeScript + Tailwind frontend, one container behind a read-only Docker socket proxy.

## Layout

- `backend/`: HTTP server and probes (`server.py`), SQLite snapshots (`snapshots.py`), Docker proxy client (`docker_client.py`), MCP catalogue (`mcps.py`), relayed metrics (`remote_metrics.py`), Argos activity (`argos.py`).
- `src/`: `views/`, `components/`, `hooks/`, `lib/` (pure parsing and formatting).
- `config/*.example.toml`: catalogue templates; the real catalogues are `config/*.local.toml`, git-ignored.
- `machine-control.py` / `machine-control.service`: optional host relay that reads remote machines over SSH.
- `tests/tdd/`: fast mocked unit tests; `tests/tnr/`: non-regression on the fictitious set in `data/tnr/`.
- `scripts/screenshots.py`: captures `docs/screenshots/` from the real backend fed with fixtures.
- `docs/wiki/`: the **canonical** project wiki (OKF, English, generic). Read the relevant pages before a change; record durable knowledge there after it.
- `lab/` (optional, git-ignored): local notes and tooling of one setup; never required to build or test.

## Commands

```bash
npm ci                         # dependencies from the lockfile
npm run lint                   # oxlint
npm run build                  # tsc -b && vite build
make test                      # tests/tdd/, killed past a measured time budget (needs rsync)
make tnr                       # tests/tnr/: outputs of data/tnr/ units vs frozen references
make tnr-refs                  # regenerate the frozen references: explicit only, never to make a change pass
TNR_LATENCE=1 make tnr         # also GET /api/status latency vs data/tnr/latency.local.json
make screenshots PLAYWRIGHT_PYTHON=<python of a Playwright venv>
python -m backend.server       # backend on :8080
npm run dev                    # frontend on :5173, /api proxied to the backend
docker compose config --quiet  # validate the Compose file
```

## Data rules

- Test and demo data are fictitious only: `example.lan` names and `192.0.2.0/24` addresses (documentation range). `data/tnr/generate.py` (fixed seed) builds the non-regression set.
- Hosts, IPs, personal paths, logos of third-party services and credentials go in git-ignored local files (`*.local.*`, `.env`), never in versioned files.
- `rsync.sh` never sends `.env` and protects `*.local.*` on the target; keep both rules when changing it.

## Working rules

- Read the existing code and the relevant wiki pages before changing anything; state the assumptions that change the solution; ask when an ambiguity blocks.
- Define an observable result; for several steps, a short plan with one check per step.
- Minimal change: no speculative feature, no single-use abstraction, no adjacent refactor. Every changed line traces back to the request.
- No new runtime dependency in the backend: it stays on the Python standard library.
- A behaviour change starts with a test in `tests/tdd/`; run `make test`, `make tnr`, `npm run lint` and `npm run build` before calling it done.
- Report the checks actually run and their limits; never invent a measurement.

## Code style

- Follow the existing style. One intent per line, named intermediate values, no repeated sub-expression.
- A helper only when it has at least two callers; no boolean parameter that switches between two behaviours.
- Logical blocks separated by a blank line and a short lower-case comment; no comment on a trivial body. Open questions as explicit `TODO:`.
- Logs: build the message in a variable, then pass it to the call.
- TOML for files humans edit, JSON for files machines produce.
