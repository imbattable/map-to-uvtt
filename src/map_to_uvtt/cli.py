"""Command line entry point: `map-to-uvtt [path]`."""

import argparse
import asyncio
import errno
import json
import socket
import sys
import webbrowser
from http.client import HTTPConnection, HTTPException
from importlib.metadata import version
from pathlib import Path
from typing import Never
from urllib.parse import urlencode

HOST = "127.0.0.1"
START_TIMEOUT = 60
CLOSE_DELAY = 15
VERSION = version("map-to-uvtt")
_MAX_LAUNCH_BYTES = 100_000_000


def _read_launch_bytes(path: Path) -> bytes:
    with path.open("rb") as file:
        data = file.read(_MAX_LAUNCH_BYTES + 1)
    if len(data) > _MAX_LAUNCH_BYTES:
        raise ValueError("Use a battlemat file of at most 100 MB.")
    return data


def fail(message: str) -> Never:
    if sys.stderr is None:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, "map-to-uvtt", 16)
    raise SystemExit(message)


def identity_file(port: int) -> Path:
    return Path.home() / f".map-to-uvtt-{port}.id"


def open_editor(url: str, manual: bool):
    if manual:
        print(f"Open {url} within {START_TIMEOUT} seconds.", flush=True)
    elif not webbrowser.open(url):
        fail(f"Could not open the browser. Start map-to-uvtt again or use --no-browser.\n{url}")


def reuse(port: int, path: Path | None, manual: bool):
    data = _read_launch_bytes(path) if path else b""
    conflict = f"Port {port} is in use. Close the other application or use --port."
    connection = HTTPConnection(HOST, port, timeout=5)
    try:
        identity = identity_file(port).read_text()
        connection.request("GET", "/api/instance")
        response = connection.getresponse()
        info = json.loads(response.read(1024))
        if not isinstance(info, dict) or info.get("identity") != identity:
            fail(conflict)
        if info.get("version") != VERSION:
            fail(
                "Another version is running. Export changes, close all editor tabs, "
                "wait 15 seconds, then start the new version."
            )
        query = "?" + urlencode({"name": path.name}) if path else ""
        connection.request(
            "POST",
            "/api/launch" + query,
            data,
            {"X-Map-To-Uvtt-Instance": identity},
        )
        response = connection.getresponse()
        result = json.loads(response.read(1024))
        if response.status != 200:
            fail(result["detail"])
        key = result["id"]
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        fail(conflict)
    finally:
        connection.close()
    open_editor(f"http://{HOST}:{port}/?tab={key}", manual)


async def serve(listener: socket.socket, path: Path | None, manual: bool) -> None:
    import uvicorn

    from map_to_uvtt.app import EditorTabs, create_app
    from map_to_uvtt.battlemat import load_battlemat, read_path

    port = listener.getsockname()[1]
    tabs = EditorTabs(CLOSE_DELAY, START_TIMEOUT)
    image = load_battlemat(path.name, read_path(path)).source if path else None
    app = create_app(tabs=tabs)
    config = uvicorn.Config(app, log_config=None, access_log=False, ws="websockets-sansio")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        if task.done():
            await task
            fail("Could not start the local server.")
        await asyncio.sleep(0.02)
    marker = identity_file(port)
    marker.unlink(missing_ok=True)
    with marker.open("x") as output:
        output.write(tabs.identity)
    key = tabs.register(image, initial=True)
    url = f"http://{HOST}:{port}/" + (f"?tab={key}" if key else "")
    await asyncio.to_thread(open_editor, url, manual)
    closed = asyncio.create_task(tabs.closed.wait())
    await asyncio.wait([closed, task], return_when=asyncio.FIRST_COMPLETED)
    closed.cancel()
    server.should_exit = True
    await task
    if not tabs.connected:
        fail("No editor connected. Start map-to-uvtt again and open the editor.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="map-to-uvtt")
    parser.add_argument("path", nargs="?", type=Path, help="battlemat image to open")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)

    if args.path is not None and not args.path.is_file():
        parser.error(f"no such file: {args.path}")
    try:
        with socket.socket() as listener:
            try:
                listener.bind((HOST, args.port))
            except OSError as exc:
                if exc.errno != errno.EADDRINUSE:
                    raise
                reuse(args.port, args.path, args.no_browser)
                return
            marker = identity_file(listener.getsockname()[1])
            try:
                # Windows Proactor can lose the disconnect when a reload resets the socket.
                asyncio.run(
                    serve(listener, args.path, args.no_browser),
                    loop_factory=asyncio.SelectorEventLoop,
                )
            finally:
                marker.unlink(missing_ok=True)
    except (ValueError, OSError) as exc:
        fail(str(exc))


if __name__ == "__main__":
    main()
