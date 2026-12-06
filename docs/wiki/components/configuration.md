---
type: component
title: Configuration
description: TOML catalogues, environment variables and local files.
tags: [configuration, toml, env, local-files]
sources:
  - id: s1
    resource: config/services.example.toml
  - id: s2
    resource: config/machines.example.toml
  - id: s3
    resource: config/mcps.example.toml
  - id: s4
    resource: .env.example
  - id: s5
    resource: docker-compose.yml
  - id: s6
    resource: .gitignore
  - id: s7
    resource: Dockerfile
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Catalogues
Three TOML catalogues, read with `tomllib`, mounted read-only and re-read without rebuilding the image[^s5]:

| Local file (git-ignored) | Template | Reader |
|---|---|---|
| `config/services.local.toml` | `services.example.toml` | `load_services` |
| `config/machines.local.toml` | `machines.example.toml` | `load_machines` |
| `config/mcps.local.toml` | `mcps.example.toml` | `load_mcps` |

Each template starts with its rules. An invalid file yields an empty catalogue instead of a crash; invalid entries (no `http(s)` URL, duplicate id, missing probe) are skipped one by one[^s1][^s2][^s3].

# Local files
Anything named `*.local.*` is git-ignored, synchronised to the host and protected there by `rsync.sh`: catalogues, third-party logos (`public/service-icons/<name>.local.<ext>`), a favicon override (`public/favicon.local.svg`, copied over `favicon.svg` at image build), the rsync target (`rsync.local.conf`) and the machine latency reference[^s6][^s7].

# Environment
`.env` is never versioned nor synchronised; `.env.example` lists the keys[^s4]:

| Key | Default | Use |
|---|---|---|
| `OMPHALOS_BIND_ADDRESS` | `127.0.0.1` | address published by Compose |
| `OMPHALOS_PORT` | `3141` | published port |
| `OMPHALOS_HOSTNAME` | system name | name shown for the host |
| `OMPHALOS_KIOSK_TOKEN` | — | kiosk and relay bearer token |
| `OMPHALOS_MACHINE_TARGETS` | — | SSH aliases allowed by the relay |

[^s1]: Service catalogue rules.
[^s2]: Machine catalogue rules.
[^s3]: MCP catalogue rules.
[^s4]: Deployment variables.
[^s5]: Mounts and interpolation.
[^s6]: Ignored paths.
[^s7]: Favicon override at image build.
