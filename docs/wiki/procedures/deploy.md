---
type: procedure
title: Deploy
description: .env, local catalogues, rsync.sh and rebuild order.
tags: [deploy, compose, rsync, systemd]
sources:
  - id: s1
    resource: rsync.sh
  - id: s2
    resource: rsync.example.conf
  - id: s3
    resource: docker-compose.yml
  - id: s4
    resource: .env.example
  - id: s5
    resource: tests/tdd/test_rsync.py
  - id: s6
    resource: Dockerfile
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Synchronise
`./rsync.sh` mirrors the checkout to the host written in `rsync.local.conf` (one line, template `rsync.example.conf`) and fails when that file is missing. Extra arguments go to rsync: `./rsync.sh -n --itemize-changes` is the dry run[^s1][^s2].

With `--delete`, three rules keep the host safe[^s1][^s5]:
- `.env` is excluded, so never sent and never deleted on the host;
- `*.local.*` files are sent and protected (`--filter 'P *.local.*'`), so a host-only local file survives;
- `lab/`, `.claude/`, caches, `node_modules/` and `dist/` are not sent.

# Activate, in this order
1. Fill the host `.env` from `.env.example` — without `OMPHALOS_BIND_ADDRESS` Compose publishes on `127.0.0.1` only[^s3][^s4].
2. Restart the relay when its code or targets changed: `systemctl --user restart machine-control`.
3. Rebuild the app only: `docker compose up -d --no-deps --build omphalos`[^s3].

Catalogue edits need no rebuild: the files are mounted and re-read. Code, `public/` assets and `index.html` need one, since the image copies `public/`, `src/` and `backend/`[^s6].

[^s1]: Target file, exclusions and protections.
[^s2]: Target template.
[^s3]: Bind address, mounts and services.
[^s4]: Deployment variables.
[^s5]: Survival of `.env` and local files across `--delete`.
[^s6]: Image contents.
