# 01: Launch the tool, open a battlemat, and type the grid size

Spec: [Battlemat to UVTT](../../battlemat-to-uvtt/spec.md)

**What to build:** The GM installs the tool with uv and runs `enrich-uvtt`. A server starts on localhost only and the browser opens on the UI. The GM opens a battlemat (PNG/JPG/WebP) with the file picker, by drag and drop, or with `enrich-uvtt <path>`, and sees it on a pannable, zoomable canvas. The GM types a pixels-per-grid value and the grid is drawn over the battlemat. This is the walking skeleton: the project layout, the server and static vanilla JS UI (per ADR 0001), and both test suites, all set up and green.

**Blocked by:** None (can start immediately).

**Status:** resolved

- [ ] uv-managed project with `requires-python >= 3.12` and an `enrich-uvtt [path]` entry point; works with `uv run` and `uv tool install`
- [ ] FastAPI + uvicorn server bound only to `127.0.0.1`; serves the static UI (no build step, ES modules, `// @ts-check`) and opens the browser on start
- [ ] The GM can open a battlemat with the file picker, drag and drop, or a CLI path; PNG, JPG, and WebP are accepted
- [ ] The canvas shows the battlemat with pan and zoom
- [ ] A typed pixels-per-grid draws a square grid overlay from origin 0,0
- [ ] pytest (FastAPI TestClient, synthetic images generated in tests) and Playwright for Python run, each with at least one passing test of this flow
- [ ] One documented local check command per platform runs ruff (lint + format), pyright, and both test suites; it passes on Windows and on the Red Hat 9 VM

## Comments

- 2026-11-21: Resolved. Built via `/implement-spec` on `integration/battlemat-to-uvtt`, merged to `main`; code-review findings fixed in `9ac4bc7`.
