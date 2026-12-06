# Omphalos

A **lightweight home page for a LAN**: one catalogue of your self-hosted services with live health, and views for Docker containers, MCP servers, machines and overall health.

The backend is the **Python standard library only**; the frontend is **React + Vite + Tailwind**. Everything is read-only: Omphalos observes, it never starts, stops or changes anything.

![Home view](docs/screenshots/home-dark.png)

---

## Infrastructure

- **To run it**: Docker with Compose on the host to observe. The app reads the host's `/proc` and `/` read-only, and Docker through a filtering socket proxy that only allows container reads.
- **To build and test it**: Python 3.11+ (`tomllib`), Node.js 22 and npm, GNU `make`, `timeout` (coreutils) and `rsync`.
- **To regenerate the screenshots** (optional): Playwright with its Chromium, in a dedicated Python virtualenv.

Optional integrations, each one off unless configured:

| Integration | Needs | Without it |
|---|---|---|
| Remote machines | `machine-control.py` as a user service on the host, SSH aliases to the targets, `fastfetch` on them | machines with `source = "relay"` show offline |
| Network storage | a share mounted on the host | the storage card shows "not mounted" |
| MCP servers | a JSON health endpoint per server | the MCP view lists only what is catalogued |
| Argos activity | a catalogue service with id `argos` exposing its run routes | the Argos panels show unavailable |
| Kiosk screen | a kiosk controller on the host, port 8765, same token | kiosk buttons report an error |

### Quick start

```bash
# local configuration (git-ignored): start from the templates
for name in services machines mcps; do cp config/$name.example.toml config/$name.local.toml; done
cp .env.example .env            # bind address, port, host name, token, relay targets

docker compose up -d --build    # http://<OMPHALOS_BIND_ADDRESS>:<OMPHALOS_PORT>, default 127.0.0.1:3141
docker compose logs -f omphalos
```

Copy the three catalogues **before** the first `docker compose up`: a missing bind-mount source is created by Docker as an empty directory, and the catalogue then loads empty. Without `.env`, Compose falls back on `127.0.0.1:3141` and no token.

For development, with the same local catalogues:

```bash
npm ci
python -m backend.server        # API on :8080
npm run dev                     # http://localhost:5173, /api proxied to :8080
```

---

## Logic

**Backend (`backend/`)**: one threaded HTTP server serves the built frontend and JSON routes.

- Background collectors refresh each source on its own interval and time budget: service probes and machine metrics (`status`), the Docker inventory, Argos progress and history. Each result is stored in SQLite and published in memory; GET routes only read it, with `generated_at`, `checked_at`, `freshness` and `error` on every snapshot ([supervision API](docs/wiki/concepts/supervision-api.md), [snapshots](docs/wiki/components/snapshots.md)).
- Machines share one [LAN Metrics 1.0](docs/wiki/concepts/lan-metrics-format.md) schema, whatever their source: `local` (the host's `/proc`), `relay` (SSH relay normalising `fastfetch`) or `mount` (a storage share) ([machines and relay](docs/wiki/components/machines-and-relay.md)).
- MCP servers are probed against the keys their catalogue entry declares, with four verdicts: `healthy`, `degraded`, `down` and `stopped` ([MCP health states](docs/wiki/concepts/mcp-health-states.md)).
- Docker access goes through `docker-socket-proxy`, on an internal network with POST blocked ([containers and kiosk](docs/wiki/components/containers-and-kiosk.md)).

**Frontend (`src/`)**: `views/` (Home, Containers, MCP servers, Machines, Health), `components/`, `hooks/useDashboard.ts` (loading and refresh), `lib/` (defensive parsing and formatting). Every response is parsed defensively; a missing value stays visibly missing, never zero.

**Configuration**: three TOML catalogues, each with its rules at the top of its template ([configuration](docs/wiki/components/configuration.md)):

| File | Content |
|---|---|
| `config/services.local.toml` | services: name, role, category, URL, optional health URL and icon |
| `config/machines.local.toml` | machines: `local`, `relay` or `mount` source |
| `config/mcps.local.toml` | MCP servers: purpose, tools, health URL, expected keys, counters |

The catalogues are mounted read-only and re-read without rebuilding the image.

---

## Diagrams

**Network**: what Omphalos reaches, all read-only.

```mermaid
flowchart LR
  user([Browser]) -- "HTTP :3141" --> app["omphalos<br/>(Python, read-only root)"]
  app -- "HTTP, internal network" --> proxy["docker-proxy<br/>(containers read, POST blocked)"]
  proxy -- "socket, ro" --> docker[(Docker engine)]
  app -- "HTTP probes" --> services["LAN services<br/>and MCP servers"]
  app -- "/proc, / (ro)" --> host[(Host)]
  app -- "HTTP + token" --> relay["machine-control<br/>(host user service)"]
  relay -- "SSH, fixed commands" --> machines["Remote machines<br/>(fastfetch)"]
  app -- "HTTP + token" --> kiosk["Kiosk controller<br/>(optional)"]
```

**Flow**: collectors publish snapshots, readers never trigger a collection.

```mermaid
flowchart LR
  sched["collectors<br/>interval + budget per source"] --> probes["probes, metrics,<br/>Docker, Argos"]
  probes --> store[("SQLite<br/>last success + last attempt")]
  store --> mem["published snapshot<br/>(in memory)"]
  mem --> api["GET /api/status, /api/containers,<br/>/api/argos/status"]
  api --> ui["React views"]
  ui -- "POST /api/status/refresh" --> sched
```

**Tree**: the repository.

```mermaid
flowchart TD
  root["omphalos/"] --> backend["backend/<br/>HTTP server, collectors"]
  root --> src["src/<br/>React views"]
  root --> config["config/<br/>*.example.toml"]
  root --> tests["tests/"]
  root --> data["data/tnr/<br/>fictitious set + frozen refs"]
  root --> docs["docs/"]
  root --> scripts["scripts/<br/>screenshots"]
  root --> deploy["Dockerfile, docker-compose.yml,<br/>rsync.sh, machine-control.*"]
  tests --> tdd["tdd/<br/>unit tests"]
  tests --> tnr["tnr/<br/>non-regression"]
  docs --> wiki["wiki/<br/>canonical project wiki"]
  docs --> shots["screenshots/"]
```

---

## Tests

```bash
make test        # tests/tdd/: fast mocked unit tests, under a time budget
make tnr         # tests/tnr/: 68 fictitious units vs frozen references
npm run lint     # oxlint
npm run build    # type check and production build
```

- All test data is fictitious (`example.lan`, `192.0.2.0/24`): `data/tnr/generate.py` builds the set with a fixed seed, `data/tnr/` holds it with its frozen references.
- `make tnr-refs` regenerates the references, only after an intended and reviewed change of output.
- An optional latency check compares `GET /api/status` with a frozen baseline (`TNR_LATENCE=1 make tnr`).

Details: [docs/wiki/procedures/tests-and-non-regression.md](docs/wiki/procedures/tests-and-non-regression.md).

---

## Screenshots

Captured by `make screenshots` on the example catalogues, real backend and fixtures, no network ([procedure](docs/wiki/procedures/capture-screenshots.md)).

| Home | Containers |
|---|---|
| ![Home](docs/screenshots/home-dark.png) | ![Containers](docs/screenshots/containers-dark.png) |
| **MCP servers** | **Machines** |
| ![MCP servers](docs/screenshots/mcps-dark.png) | ![Machines](docs/screenshots/machines-dark.png) |
| **Health** | |
| ![Health](docs/screenshots/health-dark.png) | |

Light theme: [home](docs/screenshots/home-light.png), [containers](docs/screenshots/containers-light.png), [MCP servers](docs/screenshots/mcps-light.png), [machines](docs/screenshots/machines-light.png), [health](docs/screenshots/health-light.png).

---

## Adapting it

- **Your services, machines and MCP servers**: edit `config/*.local.toml`; the rules are at the top of each `*.example.toml`. No rebuild needed.
- **Service icons**: put the file in `public/service-icons/` and point `favicon_url` at it; name third-party logos `<name>.local.<ext>` so they stay out of git. Icons need a rebuild, since the image copies `public/`. Likewise, `public/favicon.local.svg` replaces the published favicon in the image.
- **Remote machines**: install `machine-control.service` as a user unit (template paths inside), list SSH aliases in `OMPHALOS_MACHINE_TARGETS` and declare the machines with `source = "relay"`.
- **Deploying to another host**: `./rsync.sh` mirrors the checkout to the target written in `rsync.local.conf` (template `rsync.example.conf`), never sends `.env` and keeps `*.local.*` files on the target ([deploy](docs/wiki/procedures/deploy.md)).
- **Exposure**: Omphalos has no login and shows container log tails. Bind it to a LAN address only and keep it off the internet.
- **Every change**: start with a test in `tests/tdd/`, run `make test`, `make tnr`, the lint and the build; rerun `make screenshots` after a visible change.

Project knowledge for humans and coding agents: [docs/wiki/index.md](docs/wiki/index.md) and [AGENTS.md](AGENTS.md).

---

## Prompt after cloning

Run a coding agent at the repository root with:

```text
Read AGENTS.md and docs/wiki/index.md. Copy config/*.example.toml to config/*.local.toml and .env.example to .env. Run npm ci, make test, make tnr and npm run build, and report the results. Then explain which files and settings I must edit to describe my own LAN (services, machines, MCP servers, bind address), without editing anything yet.
```

---

## License

MIT — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
