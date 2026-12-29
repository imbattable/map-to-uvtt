import subprocess
import sys
import time
from contextlib import contextmanager
from urllib.parse import urlsplit, urlunsplit

from PIL import Image
from playwright.sync_api import Page, expect


def test_second_launch_opens_only_its_own_battlemat(page: Page, tmp_path):
    with running_editor() as (_, url):
        page.goto(url)
        path = tmp_path / "second map.png"
        Image.new("RGB", (300, 200)).save(path)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "map_to_uvtt.cli",
                "--no-browser",
                "--port",
                str(urlsplit(url).port),
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        other = page.context.new_page()
        other.goto(result.stdout.split()[1])
        expect(other.locator("#status")).to_contain_text(path.name)
        page.reload()
        expect(page.locator("#hint")).to_be_visible()
        other.reload()
        expect(other.locator("#status")).to_contain_text(path.name)
        other.close()
        image = urlunsplit(urlsplit(result.stdout.split()[1])._replace(path="/api/launch/image"))
        deadline = time.monotonic() + 2.0
        while page.request.get(image).status != 404:
            assert time.monotonic() < deadline
            time.sleep(0.05)
        page.close()


@contextmanager
def running_editor(start_timeout: float = 60):
    with subprocess.Popen(
        [
            sys.executable,
            "-c",
            "from map_to_uvtt import cli; cli.CLOSE_DELAY = 0.25; "
            f"cli.START_TIMEOUT = {start_timeout}; "
            "cli.main(['--no-browser', '--port', '0'])",
        ],
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            assert process.stdout
            yield process, process.stdout.readline().split()[1]
        finally:
            if process.poll() is None:
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    raise


def test_second_launch_has_its_own_start_deadline(page: Page):
    with running_editor(start_timeout=1.4) as (process, first):
        root = first.partition("?")[0]
        identity = page.request.get(root + "api/instance").json()["identity"]
        time.sleep(0.8)
        launch = page.request.post(
            root + "api/launch", headers={"X-Map-To-Uvtt-Instance": identity}
        )
        time.sleep(0.8)
        assert process.poll() is None
        page.goto(root + "?tab=" + launch.json()["id"])
        expect(page.locator("#version")).not_to_be_empty()
        page.close()


def test_new_version_does_not_replace_running_editor(page: Page):
    with running_editor() as (process, url):
        page.goto(url)
        port = urlsplit(url).port
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from map_to_uvtt import cli; cli.VERSION = 'new'; "
                f"cli.main(['--no-browser', '--port', '{port}'])",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert result.returncode == 1
        assert "Export changes" in result.stderr
        assert "15 seconds" in result.stderr
        assert process.poll() is None
        page.close()


def test_second_manual_launch_gets_time_to_connect_after_original_tab_closes(page: Page):
    with running_editor() as (process, url):
        page.goto(url)
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "map_to_uvtt.cli",
                "--no-browser",
                "--port",
                str(urlsplit(url).port),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        page.close()
        time.sleep(0.45)
        assert process.poll() is None
        other = page.context.new_page()
        other.goto(result.stdout.split()[1])
        expect(other.locator("#version")).not_to_be_empty()
        other.close()
        assert process.wait(timeout=4) == 0


def test_last_tab_closes_server_but_reload_and_second_tab_keep_it_alive(page: Page):
    with running_editor() as (process, url):
        page.goto(url)
        other = page.context.new_page()
        other.goto(url)
        page.close()
        time.sleep(0.45)
        for _ in range(4):
            other.reload()
            expect(other.locator("#version")).not_to_be_empty()
        time.sleep(0.45)
        assert process.poll() is None
        other.close()
        assert process.wait(timeout=4) == 0


def test_no_browser_exits_with_retry_instructions_if_no_tab_connects():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from map_to_uvtt import cli; cli.START_TIMEOUT = 0.2; "
            "cli.main(['--no-browser', '--port', '0'])",
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 1
    assert "http://127.0.0.1:" in result.stdout
    assert "0.2 seconds" in result.stdout
    assert "Start map-to-uvtt again" in result.stderr
