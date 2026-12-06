---
type: concept
title: LAN Metrics 1.0
description: JSON schema shared by local, relayed and mounted machines.
tags: [metrics, schema, json, machines]
sources:
  - id: s1
    resource: backend/server.py
  - id: s2
    resource: backend/remote_metrics.py
  - id: s3
    resource: tests/tdd/test_remote_metrics.py
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Shape
Each machine entry carries one object with `schema_version: "1.0"`; anything else is rejected as an unsupported schema[^s1].

| Block | Keys |
|---|---|
| top level | `schema_version`, `agent {name, version}`, `collected_at`, `collection_duration_ms`, `capabilities[]`, `errors[]` |
| `system` | `hostname`, `os {name, version, pretty_name}`, `kernel`, `architecture`, `model`, `uptime_seconds` |
| `cpu` | `model`, `physical_cores`, `logical_cores`, `usage_percent`, `load_1m/5m/15m`, `temperature_c` |
| `memory`, `swap` | `total_bytes`, `used_bytes`, `available_bytes`, `usage_percent` |
| `gpus[]` | `id`, `vendor`, `name`, `driver_version`, `utilization_percent`, `memory_total_bytes`, `memory_used_bytes`, `temperature_c`, `power_watts` |
| `filesystems[]` | `device`, `mountpoint`, `filesystem`, `total_bytes`, `used_bytes`, `available_bytes`, `usage_percent` |
| `power` | `ac_connected`, `batteries[] {id, model, status, capacity_percent}` |

# Rules
- Units: bytes, seconds, degrees Celsius, percentages between 0 and 100.
- Every key is present. An unknown metric is `null`, never `0`; the list fields (`gpus`, `filesystems`, `batteries`, `capabilities`, `errors`) are always arrays, possibly empty.
- A failing collector does not fail the response: its field is `null` or `[]`, its capability is absent, and `errors[]` gets `{collector, code, message}` with a short message and no secrets[^s2].

# Producers
- `local`: built from the container's own `/proc` reading[^s1].
- `relay`: normalised from `fastfetch` JSON by the SSH relay; NVIDIA utilisation and memory come from a second fixed `nvidia-smi` call, whose failure stays partial[^s2][^s3].
- `mount`: a storage-only object (one filesystem, device as model) for a mounted share[^s1].

[^s1]: Local and mount producers, schema check on relayed answers.
[^s2]: fastfetch normalisation and GPU enrichment.
[^s3]: Normalisation cases and bounded SSH command.
