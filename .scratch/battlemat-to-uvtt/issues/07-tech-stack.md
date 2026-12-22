# Tech stack

Type: grilling
Status: resolved
Blocked by: 05, 06

## Question

What is the tech stack for the local tool: the detection backend's language and libraries, the browser canvas UI framework, how the two talk to each other, and how the GM installs and launches the tool? The likely starting point is a Python detection backend with a browser canvas UI, fitted to the review UI prototype. [Detection approach bake-off](05-detection-bake-off.md) chose classical computer vision only (OpenCV-style operations: edge projections, colour masks, contours, line-segment detection, morphology), which runs in seconds on a CPU. No ML runtime or GPU is needed, so detection could also run in the browser (for example opencv.js) if that simplifies installation.

## Answer

The tool uses a **Python backend with a vanilla JS canvas UI**, talking over a local HTTP API. See [ADR 0001: Python backend for detection](../../../docs/adr/0001-python-backend-for-detection.md) for why detection does not run in the browser.

- **Detection:** Python, reusing the bake-off's classical detectors: `opencv-python-headless` (no GUI/OpenGL system libraries), numpy, shapely, scikit-image, Pillow.
- **Review UI:** vanilla JS (ES modules, JSDoc types with `// @ts-check`) on an HTML canvas, served as static files. It has no build step and no Node, and grows out of the [review UI prototype](../prototype/review-ui.html).
- **Transport:** a FastAPI + uvicorn server bound only to `127.0.0.1`. It serves the UI and a JSON API, and opens the browser when it starts.
- **Draft ownership:** the backend is stateless.
  - The browser holds the working draft and sign-off state, and autosaves them to local storage keyed by battlemat, with a "discard and start over" action.
  - The API has three calls: `detect` (battlemat plus confirmed grid in, draft out), re-detect walls, and `export` (reviewed draft in, validated UVTT file out). Export builds the file in Python with the image embedded, so the cross-importer checklist and colour format live in one tested place.
- **Opening a battlemat:** a file picker or drag-and-drop in the browser (uploaded to the local server), plus an optional `enrich-uvtt <path>` that opens one directly.
- **Install and launch:** a uv-managed `pyproject.toml` project with `requires-python >= 3.12`. uv downloads its own Python, so RHEL 9's system Python 3.9 doesn't matter. Run it with `uv run enrich-uvtt` from a clone, or install it with `uv tool install`.
- **Platforms:** Windows (native) and Linux (the GM's Red Hat 9 VMware VM, driven over SSH from Windows) are both tested. There's no WSL, which isn't installed and would mean slow, OneDrive-sensitive `/mnt/c` access. macOS should work but is untested.
- **Testing:**
  - pytest covers the detectors, UVTT export and API, using only small synthetic battlemats generated in the tests, never benchmark art.
  - A few Playwright-for-Python end-to-end flows cover open, review, sign-off and export.
  - Both suites run on Windows and the VM. The repo has no remote, so the VM gets code through a bare repo over SSH or a `git bundle`.
- **Benchmark harness:** the bake-off scoring (wall F1, portal and light matching against `answer-key.uvtt`) becomes a permanent dev command for regression checks. It runs on Windows only, since the benchmark art is git-ignored and stays local.
- **Quality checks:** ruff (lint and format) and pyright for Python, and editor-only checking for JS. There's one documented local check command per platform, and no CI until the repo has a remote; then GitHub Actions on Windows and Ubuntu.
- **Setup for implementation, not a decision:** SSH key login and a host alias for the VM.
