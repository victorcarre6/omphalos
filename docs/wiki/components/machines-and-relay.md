---
type: component
title: Machines and relay
description: local, relay and mount sources; the SSH metrics relay.
tags: [machines, ssh, fastfetch, relay]
sources:
  - id: s1
    resource: backend/server.py
  - id: s2
    resource: machine-control.py
  - id: s3
    resource: machine-control.service
  - id: s4
    resource: backend/remote_metrics.py
  - id: s5
    resource: src/views/MachinesView.tsx
  - id: s6
    resource: config/machines.example.toml
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Sources
`config/machines.local.toml` lists the machines; each has a `source`[^s6]:
- `local`: the host running the container, measured through the read-only `/proc` and `/` mounts[^s1];
- `relay`: a remote machine read through `metrics_url`, the authenticated relay below[^s1];
- `mount`: a storage share checked in `/proc/1/mounts` and measured with `disk_usage` on its `mount_path`[^s1].

The machine view shows cards in catalogue order and nests the `mount` storage inside the `local` machine card; badges stay independent, so a share outage does not hide the host metrics[^s5].

# SSH relay
`machine-control.py` runs as a user service on the host. It answers `GET /metrics/<id>` with a bearer token (`OMPHALOS_MACHINE_TOKEN`, falling back on the kiosk token) and refuses to start without one. Only the SSH aliases listed in `OMPHALOS_MACHINE_TARGETS` are allowed[^s2].

For each request it runs `fastfetch` in JSON over SSH with `BatchMode`, a connection timeout and a global timeout, then normalises the answer to [LAN Metrics 1.0](/concepts/lan-metrics-format.md). The container never holds an SSH key, a shell or an arbitrary command[^s2][^s4].

The unit file in the repository is a template: replace `/srv/omphalos` with the checkout path, copy it to `~/.config/systemd/user/`, then `systemctl --user enable --now machine-control`. It reads the same `.env` as Compose[^s3].

[^s1]: Machine status builders and mount observer.
[^s2]: Relay allowlist, token and HTTP handler.
[^s3]: User unit template.
[^s4]: fastfetch command and normalisation.
[^s5]: Card order and storage nesting.
[^s6]: Example machine catalogue.
