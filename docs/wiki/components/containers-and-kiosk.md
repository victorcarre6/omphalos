---
type: component
title: Containers and kiosk
description: Read-only Docker proxy, shared inventory, kiosk view control.
tags: [docker, proxy, kiosk, security]
sources:
  - id: s1
    resource: backend/docker_client.py
  - id: s2
    resource: docker-compose.yml
  - id: s3
    resource: backend/server.py
  - id: s4
    resource: tests/tdd/test_docker_client.py
  - id: s5
    resource: tests/tdd/test_kiosk_contract.py
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Docker
Only the `docker-proxy` sidecar mounts the Docker socket; it publishes no port, blocks POST methods and shares an internal network with the app (`OMPHALOS_DOCKER_API_URL`)[^s2].

`/containers/json?all=true` gives one inventory shared by both views, stopped containers included. The summary keeps five string fields; the detailed view adds inspection (state, health, uptime, exit code, restarts, limits, ports, networks, mounts) and a bounded log tail per container, loaded on demand. The persisted inventory excludes environment variables, labels, commands, mount sources and logs. A container removed during inspection yields a per-container error[^s1][^s4].

# Kiosk
The container never touches the kiosk's tmux session. `GET` / `POST /api/kiosk` relay to a host controller (`OMPHALOS_KIOSK_URL`, bearer `OMPHALOS_KIOSK_TOKEN`, never serialised to the frontend). Both sides validate the allowlist `live`, `resources`, `logs`, `health`[^s3][^s5].

A switch gets 22 s (the controller allows 20 s to its subprocess). After a timeout the relay re-reads the view: a match confirms the switch, otherwise the answer is uncertain with the observed view. The active button follows the view the controller reports[^s3][^s5].

[^s1]: Inventory, details and log decoding.
[^s2]: Proxy permissions and internal network.
[^s3]: Kiosk relay, allowlist and timeouts.
[^s4]: Summary availability during a blocked log load.
[^s5]: Kiosk contract cases.
