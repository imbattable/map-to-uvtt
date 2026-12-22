# Python backend for detection, not in-browser

Detection runs in a local Python backend (OpenCV, shapely, scikit-image) behind a FastAPI server on `127.0.0.1`, not in the browser via opencv.js or Pyodide. Running in the browser would have made installation simpler (no Python, just a page), but the classical detectors were written and scored in Python during the [detection bake-off](../../.scratch/battlemat-to-uvtt/issues/05-detection-bake-off.md), and porting them to JS risks the result that made them useful on 5 of 7 benchmark maps. shapely and scikit-image `skeletonize` also have no direct JS equivalent. uv carries the installation cost by downloading its own Python on Windows and Linux.

## Considered Options

- **opencv.js in the browser**: no backend to install, but every detector would need porting and re-scoring.
- **Pyodide**: keeps the Python code, but brings a heavy first load and slower runs.
