---
type: procedure
title: Capture the screenshots
description: make screenshots — real backend on fixtures, Playwright, no network.
tags: [screenshots, playwright, fixtures]
sources:
  - id: s1
    resource: scripts/screenshots.py
  - id: s2
    resource: Makefile
generated:
  by: omphalos maintainers
  at: 2026-12-06T15:20:00+01:00
status: draft
---

# Command
```bash
make screenshots PLAYWRIGHT_PYTHON=/path/to/playwright-venv/bin/python
```
`PLAYWRIGHT_PYTHON` points at the Python of a virtualenv holding Playwright and Chromium; it lives outside the project. The target builds `dist/` first and fails with a clear message when the variable is missing[^s2].

# What it does
- Runs the real backend in-process on `config/*.example.toml`, so response shapes are the production ones. Only external access is patched: HTTP probes and relay through a URL table, the Docker API, kiosk, host metrics and the storage mount[^s1].
- Pre-collects the `status` and `docker` snapshots once, then serves `dist/` on `127.0.0.1` with a random port[^s1].
- Chromium at 1440×900, full page, theme set through `localStorage['omphalos-theme']` before load, tabs clicked by their `tab` role: 5 views × 2 themes into `docs/screenshots/<view>-<theme>.png`[^s1].

# Adding an example entry
- Every `health_url` (or `url` when no probe is set) of a new example service or MCP server needs an exact key in the fixture URL table; any other address is refused and renders as down[^s1].
- An example service icon must be a versioned file under `public/service-icons/`, never a `*.local.*` logo: `tests/tdd/test_server.py` enforces it. New glyphs go in `THIRD_PARTY_NOTICES.md`.
- Only the views whose content changed need committing: the footer timestamp alone makes every PNG differ by a few hundred pixels (`compare -metric AE`).

# Checks
Two runs give the same file list. Rendered texts can be extracted the same way and grepped for real host names or addresses; only `example.lan`, `192.0.2.0/24` and `127.0.0.1` should appear.

[^s1]: Fixtures, patches, server and capture loop.
[^s2]: Target and required variable.
