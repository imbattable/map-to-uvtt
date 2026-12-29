import io
import json
import os
import re
import socket
import subprocess
import threading
import time
import zipfile
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

import pytest
import uvicorn
from PIL import Image, ImageDraw
from playwright.sync_api import Page, expect

from map_to_uvtt.app import create_app


@contextmanager
def serve(app):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


_DEFAULT_VIEWPORT = {"width": 1280, "height": 720}


def _png_bytes(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


_CRYPT_PNG = _png_bytes(400, 400, (60, 160, 60))
_SMALL_PNG = _png_bytes(300, 200, (60, 160, 60))


@pytest.fixture(scope="module")
def server_url():
    with serve(create_app()) as url:
        yield url


@pytest.fixture(scope="module")
def _e2e_context(browser):
    context = browser.new_context(viewport=_DEFAULT_VIEWPORT)
    primary = context.new_page()
    cdp = context.new_cdp_session(primary)
    yield context, [primary, cdp]
    context.close()


@pytest.fixture
def page(_e2e_context, server_url):
    context, slot = _e2e_context
    if slot[0].is_closed():
        slot[0] = context.new_page()
        slot[1] = context.new_cdp_session(slot[0])
    p = slot[0]
    yield p
    for extra in list(context.pages):
        if extra is not p:
            extra.close()
    if p.is_closed():
        slot[0] = context.new_page()
        slot[1] = context.new_cdp_session(slot[0])
    else:
        impl = getattr(p, "_impl_obj", None)
        if impl is not None:
            impl.remove_all_listeners("dialog")
        p.unroute_all(behavior="ignoreErrors")
        for btn in ("left", "middle", "right"):
            p.mouse.up(button=btn)
        for key in ("Alt", "Control", "Shift", "Meta"):
            p.keyboard.up(key)
        p.goto("about:blank")
        if p.viewport_size != _DEFAULT_VIEWPORT:
            p.set_viewport_size(_DEFAULT_VIEWPORT)
    slot[1].send("Storage.clearDataForOrigin", {"origin": server_url, "storageTypes": "all"})
    context.clear_cookies()


def test_editor_links_installed_version_to_latest_release(page: Page, server_url):
    page.goto(server_url)
    link = page.get_by_role("link", name=f"v{version('map-to-uvtt')} · Updates")
    expect(link).to_be_visible()
    expect(link).to_have_attribute(
        "href", "https://github.com/imbattable/map-to-uvtt/releases/latest"
    )


def test_battlemat_given_at_launch_opens_and_survives_reload(page: Page, server_url):
    identity = page.request.get(server_url + "/api/instance").json()["identity"]
    tab = page.request.post(
        server_url + "/api/launch?name=launch.png",
        headers={"X-Map-To-Uvtt-Instance": identity},
        data=_SMALL_PNG,
    ).json()["id"]
    page.goto(f"{server_url}?tab={tab}")
    expect(page.locator("#status")).to_contain_text("launch.png (300×200)")
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")
    page.reload()
    expect(page.locator("#status")).to_contain_text("launch.png")


COUNT_RED = """() => {
  const c = document.getElementById('canvas');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let n = 0;
  for (let i = 0; i < d.length; i += 4) if (d[i] - d[i + 1] > 60 && d[i] - d[i + 2] > 60) n++;
  return n;
}"""


def test_open_battlemat_type_grid_and_zoom(page: Page, server_url: str, tmp_path):
    path = tmp_path / "mat.png"
    path.write_bytes(_SMALL_PNG)

    page.goto(server_url)
    page.set_input_files("#file", str(path))
    expect(page.locator("#status")).to_contain_text("mat.png")
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")
    page.fill("#ppg", "")
    assert page.evaluate(COUNT_RED) == 0

    page.fill("#ppg", "50")
    page.wait_for_function(f"({COUNT_RED})() > 0")
    at_fit = page.evaluate(COUNT_RED)

    box = page.locator("#canvas").bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.wheel(0, -400)
    page.wait_for_function(f"({COUNT_RED})() > {at_fit}")


def test_cursor_readout_shows_battlemat_pixels_and_cell_across_zoom_and_pan(
    page: Page, server_url: str, tmp_path
):
    page.goto(server_url)
    page.set_input_files("#file", str(gridded_mat(tmp_path)))
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")
    readout = page.locator("header #cursor-readout")
    expect(readout).to_have_text("–")
    expect(page.locator("body > header > :last-child")).to_have_text("–")
    slot = readout.bounding_box()
    assert slot is not None
    buttons = page.locator("body > header button:visible").all()
    positions = [button.bounding_box() for button in buttons]

    to_page = image_to_page(page, 600, 400)
    canvas_box = page.locator("#canvas").bounding_box()
    page.mouse.move(*to_page(125, 75))
    expect(readout).to_have_text(re.compile(r"x 12[45], y 7[45] · cell 2,1"))
    assert readout.bounding_box() == slot
    assert [button.bounding_box() for button in buttons] == positions
    assert page.locator("#canvas").bounding_box() == canvas_box

    page.mouse.wheel(0, -400)
    expect(page.locator("#canvas")).not_to_have_attribute("data-zoom", "")
    expect(readout).to_have_text(re.compile(r"x 12[45], y 7[45] · cell 2,1"))

    # pan: drag the map by (+100, +50); the point under the cursor travels with it
    zoom = float(page.locator("#canvas").get_attribute("data-zoom") or 0)
    cx, cy = to_page(125, 75)
    page.mouse.down()
    page.mouse.move(cx + 100, cy + 50)
    page.mouse.up()
    expect(readout).to_have_text(re.compile(r"x 12[45], y 7[45] · cell 2,1"))
    page.mouse.move(cx + 100 + 80, cy + 50)
    x = int(125 + 80 / zoom)
    expect(readout).to_have_text(re.compile(rf"x ({x - 1}|{x}|{x + 1}), y 7[45] · cell \d,1"))
    page.mouse.move(5, 5)
    expect(readout).to_have_text("–")
    assert [button.bounding_box() for button in buttons] == positions
    page.mouse.move(*to_page(-50, -50))
    expect(readout).to_have_text("–")
    page.mouse.move(cx + 100, cy + 50)
    page.mouse.down()
    page.mouse.move(cx + 100, 5)
    expect(readout).to_have_text("–")
    page.mouse.up()


def test_narrow_editor_keeps_header_buttons_and_readout_reachable_and_still(
    page: Page, server_url: str, tmp_path
):
    page.set_viewport_size({"width": 800, "height": 720})
    at = open_walls_step(page, server_url, tmp_path)
    header = page.get_by_role("banner")
    readout = header.locator("#cursor-readout")
    controls = [*header.get_by_role("button").all(), readout]
    for control in controls:
        expect(control).to_be_in_viewport(ratio=1)
    positions = [control.bounding_box() for control in controls]
    page.mouse.move(*at(4, 4))
    expect(readout).to_contain_text("cell")
    assert [control.bounding_box() for control in controls] == positions
    page.mouse.move(5, 5)
    expect(readout).to_have_text("–")
    assert [control.bounding_box() for control in controls] == positions


def gridded_mat(tmp_path, width=600, height=400, size=50):
    image = Image.new("RGB", (width, height), (200, 200, 200))
    for x in range(0, width, size):
        for y in range(height):
            image.putpixel((x, y), (20, 20, 20))
    for y in range(0, height, size):
        for x in range(width):
            image.putpixel((x, y), (20, 20, 20))
    path = tmp_path / "grid.png"
    image.save(path)
    return path


def panel_grid(page: Page):
    section = page.get_by_role("complementary").locator("details").filter(has_text="Grid and scale")
    section.get_by_text("Grid and scale", exact=True).click()
    return section


def test_confirming_a_runner_up_moves_grid_choices_to_the_panel(
    page: Page, server_url: str, tmp_path
):
    page.goto(server_url)
    page.set_input_files("#file", str(gridded_mat(tmp_path)))
    expect(page.locator("#grid-sizes button").first).to_have_text("50 px")
    expect(page.locator("#grid-reminder")).to_contain_text("hex")
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")

    runner_up = page.locator("#grid-sizes button").nth(1)
    size = runner_up.get_attribute("data-size")
    assert size is not None and size != "50"
    runner_up.click()
    expect(page.locator("#canvas")).to_have_attribute("data-grid", size)
    expect(page.locator("#ppg")).to_have_value(size)
    expect(page.locator("#grid-warning")).to_be_hidden()

    page.click("#confirm")
    expect(page.locator("#grid-step")).to_be_hidden()
    expect(page.get_by_role("banner").get_by_role("button", name="Change grid")).to_have_count(0)
    section = panel_grid(page)
    expect(section.get_by_role("button", name="50 px")).to_be_visible()
    expect(section.get_by_role("button", name=f"{size} px")).to_be_visible()
    expect(section.get_by_label("Other")).to_have_value(size)
    expect(section.get_by_label("Feet per square")).to_be_visible()
    expect(section.get_by_label("Baked lighting")).to_be_visible()
    expect(section.get_by_label("Ambient light")).to_be_visible()


def test_cancelling_panel_grid_choices_keeps_the_signed_draft(
    page: Page, server_url: str, tmp_path
):
    open_walls_step(page, server_url, tmp_path)
    sign_off_all(page)
    section = panel_grid(page)
    other = section.get_by_label("Other")
    messages = []
    requests = []

    def cancel(dialog):
        messages.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", cancel)
    page.route("**/api/detect", lambda route: requests.append(route) or route.abort())
    other.fill("70")
    section.get_by_role("button", name="100 px").click()
    expect(other).to_have_value("50")
    other.fill("70")
    other.press("Tab")
    expect(other).to_have_value("50")
    expect(section.get_by_text("This size does not tile", exact=False)).to_be_hidden()
    section.get_by_role("button", name="50 px").click()
    other.fill("50.5")
    other.press("Tab")
    expect(other).to_have_value("50")
    assert len(messages) == 2
    assert not requests
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: sign off Lights")
    assert download_uvtt(page)["resolution"]["pixels_per_grid"] == 50


def test_failed_grid_change_keeps_the_draft_and_its_panel_grid(
    page: Page, server_url: str, tmp_path
):
    open_walls_step(page, server_url, tmp_path)
    sign_off_all(page)
    section = panel_grid(page)
    page.route("**/api/detect", lambda route: route.abort())
    page.once("dialog", lambda dialog: dialog.accept())
    section.get_by_role("button", name="100 px").click()
    expect(section.get_by_label("Other")).to_have_value("50")
    expect(page.locator("#grid-step")).to_be_hidden()
    expect(page.locator("#export")).to_be_enabled()
    expect(page.locator("#status")).to_contain_text("Detection failed")


def test_typed_size_that_does_not_tile_warns(page: Page, server_url: str, tmp_path):
    page.goto(server_url)
    page.set_input_files("#file", str(gridded_mat(tmp_path)))
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")
    page.fill("#ppg", "70")
    expect(page.locator("#grid-warning")).to_be_visible()
    expect(page.locator("#grid-warning")).to_contain_text("stretch")
    page.fill("#ppg", "100")
    expect(page.locator("#grid-warning")).to_be_hidden()


def test_other_field_in_grid_step_previews_rejects_bad_input_and_confirms(
    page: Page, server_url: str, tmp_path
):
    page.goto(server_url)
    page.set_input_files("#file", str(gridded_mat(tmp_path)))
    other = page.locator("#grid-step #ppg")
    expect(other).to_be_visible()
    expect(page.locator("#grid-step")).to_contain_text("Other")

    other.fill("100")
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "100")
    expect(page.locator("#grid-warning")).to_be_hidden()
    for bad in ["50.5", "0", "-20"]:
        other.fill(bad)
        expect(page.locator("#canvas")).to_have_attribute("data-grid", "0")
        expect(page.locator("#confirm")).to_be_disabled()

    other.fill("100")
    expect(page.locator("#confirm")).to_be_enabled()
    page.click("#confirm")
    expect(page.locator("#stage")).to_have_attribute("data-grid-confirmed", "100")
    expect(page.locator("#grid-step")).to_be_hidden()


COUNT_COLOR = """([r, g, b]) => {
  const c = document.getElementById('canvas');
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let n = 0;
  for (let i = 0; i < d.length; i += 4)
    if (Math.abs(d[i] - r) < 40 && Math.abs(d[i + 1] - g) < 40 && Math.abs(d[i + 2] - b) < 40) n++;
  return n;
}"""
STRUCTURAL, OUTLINE = [0, 80, 255], [255, 154, 0]


def test_draft_panel_stays_open_while_inventory_groups_fold(page: Page, server_url: str, tmp_path):
    open_walls_step(page, server_url, tmp_path)
    panel = page.get_by_role("complementary")
    expect(panel).to_be_visible()
    expect(page.get_by_role("button", name="Hide panel")).to_have_count(0)
    group = panel.get_by_role("button", name="Structural")
    wall = panel.get_by_role("button", name="Wall 1", exact=True)
    group.click()
    expect(wall).to_be_hidden()
    expect(panel.get_by_text("Wall strategy")).to_be_visible()
    group.click()
    expect(wall).to_be_visible()


def test_confirm_grid_shows_spinner_then_walls_step_with_both_layers(
    page: Page, server_url: str, tmp_path
):
    path = tmp_path / "mat.png"
    path.write_bytes(_CRYPT_PNG)

    pending = []
    page.route("**/api/detect", lambda route: pending.append(route))
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    expect(page.locator("#status")).to_contain_text("mat.png")
    page.fill("#ppg", "40")
    page.click("#confirm")

    expect(page.locator("#spinner")).to_be_visible()
    pending[0].fulfill(
        json={
            "structural_walls": [
                {"points": [[1, 1], [9, 1], [9, 9]], "source": "detector"},
            ],
            "object_outlines": [
                {"points": [[4, 5], [5, 5], [5, 6], [4, 6], [4, 5]], "source": "detector"},
            ],
            "auto_strategy": "floor-boundary",
            "strategy_used": "floor-boundary",
        }
    )
    expect(page.locator("#review")).to_be_visible()
    expect(page.locator("#spinner")).to_be_hidden()
    assert page.evaluate(COUNT_COLOR, STRUCTURAL) > 0
    assert page.evaluate(COUNT_COLOR, OUTLINE) > 0

    to_page = image_to_page(page)
    page.mouse.click(*to_page(360, 200))
    expect(page.locator("#canvas")).to_have_attribute("data-selected", "structural")


@pytest.mark.parametrize("failure", ["network", "non-json"])
def test_failed_wall_detection_restores_strategy(page: Page, server_url, tmp_path, failure):
    open_walls_step(page, server_url, tmp_path)
    if failure == "network":
        page.route("**/api/redetect-walls", lambda route: route.abort())
    else:
        page.route("**/api/redetect-walls", lambda route: route.fulfill(status=500, body="Error"))
    page.click("#strategy-paired-edges input")
    expect(page.locator("#spinner")).to_be_hidden()
    expect(page.locator("#strategy-floor-boundary input")).to_be_checked()
    expect(page.locator("#status")).to_contain_text("Wall detection failed")


def test_switch_wall_strategy_confirms_lost_edits_and_replaces_walls(
    page: Page, server_url: str, tmp_path
):
    path = tmp_path / "mat.png"
    path.write_bytes(_CRYPT_PNG)
    gm_wall = {"points": [[2, 2], [3, 2]], "source": "gm-edited"}
    page.route(
        "**/api/detect",
        lambda route: route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 1], [9, 1]], "source": "detector"}, gm_wall],
                "object_outlines": [],
                "auto_strategy": "floor-boundary",
                "strategy_used": "floor-boundary",
            }
        ),
    )
    page.route(
        "**/api/redetect-walls",
        lambda route: route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 9], [9, 9]], "source": "detector"}],
                "object_outlines": [],
                "strategy_used": "paired-edges",
            }
        ),
    )
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#review")).to_be_visible()
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/0")

    expect(page.locator("#strategy-floor-boundary")).to_contain_text("Floor outline")
    expect(page.locator("#strategy-floor-boundary")).to_contain_text("plain background")
    expect(page.locator("#strategy-floor-boundary em")).to_be_visible()
    expect(page.locator("#strategy-paired-edges")).to_contain_text("Wall centrelines")
    expect(page.locator("#strategy-paired-edges")).to_contain_text("thick drawn walls")
    expect(page.locator("#strategy-paired-edges em")).to_be_hidden()

    page.once("dialog", lambda d: d.dismiss())
    page.click("#strategy-paired-edges input")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/0")

    messages = []

    def accept(dialog):
        messages.append(dialog.message)
        dialog.accept()

    page.once("dialog", accept)
    page.click("#strategy-paired-edges input")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/0")
    assert "gm-edited" not in messages[0] and "(2, 2)" in messages[0]
    expect(page.locator("#strategy-paired-edges input")).to_be_checked()


def test_detect_export_shows_summary_and_downloads_uvtt(page: Page, server_url: str, tmp_path):
    path = tmp_path / "crypt.png"
    path.write_bytes(_CRYPT_PNG)
    page.route(
        "**/api/detect",
        lambda route: route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 1], [9, 1], [9, 9]], "source": "detector"}],
                "object_outlines": [
                    {"points": [[4, 5], [5, 5], [5, 6], [4, 5]], "source": "detector"}
                ],
                "auto_strategy": "floor-boundary",
                "strategy_used": "floor-boundary",
            }
        ),
    )
    page.goto(server_url)
    expect(page.locator("#export")).to_be_disabled()
    page.set_input_files("#file", str(path))
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#export")).to_be_disabled()
    sign_off_all(page)
    expect(page.locator("#export")).to_be_enabled()
    page.click("#export")

    dialog = page.locator("#export-dialog")
    expect(dialog).to_contain_text("Walls: 1")
    expect(dialog).to_contain_text("Object outlines: 1")
    expect(dialog).to_contain_text("Ambient light is not read")
    with page.expect_download() as info:
        page.click("#export-download")
    download = info.value
    assert download.suggested_filename == "crypt-smoke.uvtt"
    parsed = json.loads(Path(download.path()).read_text())
    assert parsed["format"] == 0.3
    assert len(parsed["line_of_sight"]) == 1
    expect(page.locator("#review")).to_be_visible()
    assert page.evaluate("dispatchEvent(new Event('beforeunload', {cancelable: true}))")


DOOR = [0, 176, 80]


def test_portals_are_drawn_without_a_step_and_export_contains_them(
    page: Page, server_url: str, tmp_path
):
    path = tmp_path / "crypt.png"
    path.write_bytes(_CRYPT_PNG)
    portal = {
        "position": [5, 5],
        "bounds": [[4, 5], [6, 5]],
        "rotation": 0,
        "closed": True,
        "freestanding": False,
        "source": "detector",
    }
    page.route(
        "**/api/detect",
        lambda route: route.fulfill(
            json={
                "structural_walls": [
                    {"points": [[1, 5], [4, 5]], "source": "detector"},
                    {"points": [[6, 5], [9, 5]], "source": "detector"},
                ],
                "object_outlines": [],
                "portals": [portal],
                "auto_strategy": "floor-boundary",
                "strategy_used": "floor-boundary",
            }
        ),
    )
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    expect(page.locator("#status")).to_contain_text("crypt.png")
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    page.wait_for_function(f"({COUNT_COLOR})({DOOR}) > 0")

    page.keyboard.press("p")
    page.mouse.click(*image_to_page(page)(80, 80))
    page.mouse.click(*image_to_page(page)(120, 80))
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "2")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "2")
    expect(page.locator("#popup")).to_contain_text("Door")

    sign_off_all(page)
    page.click("#export")
    expect(page.locator("#export-dialog")).to_contain_text("Doors: 2")
    with page.expect_download() as info:
        page.click("#export-download")
    parsed = json.loads(Path(info.value.path()).read_text())
    assert len(parsed["portals"]) == 2
    assert parsed["portals"][0]["bounds"] == [{"x": 4, "y": 5}, {"x": 6, "y": 5}]
    assert parsed["portals"][0]["closed"] is True


def test_edit_portals_toggle_move_bounds_delete_and_windows_note(
    page: Page, server_url: str, tmp_path
):
    path = tmp_path / "crypt.png"
    path.write_bytes(_CRYPT_PNG)
    portal = {
        "position": [5, 5],
        "bounds": [[4, 5], [6, 5]],
        "rotation": 0,
        "closed": True,
        "freestanding": False,
        "source": "detector",
    }
    page.route(
        "**/api/detect",
        lambda route: route.fulfill(
            json={
                "structural_walls": [
                    {"points": [[1, 5], [4, 5]], "source": "detector"},
                    {"points": [[6, 5], [9, 5]], "source": "detector"},
                ],
                "object_outlines": [],
                "portals": [portal],
                "auto_strategy": "floor-boundary",
                "strategy_used": "floor-boundary",
            }
        ),
    )
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    expect(page.locator("#canvas")).to_have_attribute("data-grid", "50")
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    to_page = image_to_page(page)

    def click_image(x: float, y: float):
        page.mouse.click(*to_page(x, y))

    click_image(200, 200)
    expect(page.locator("#canvas")).to_have_attribute("data-selected", "portal")
    popup = page.locator("#popup")
    expect(page.locator("#portal-door")).to_have_attribute("aria-pressed", "true")
    page.click("#portal-window")
    expect(page.locator("#portal-window")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: edit portal")

    # drag the right end from grid x = 6 onto x = 7
    page.mouse.move(*to_page(240, 200))
    page.mouse.down()
    page.mouse.move(*to_page(280, 200), steps=5)
    page.mouse.up()
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: move portal")
    expect(page.locator("#portal-width")).to_have_text("3")

    page.keyboard.press("p")
    click_image(80, 80)
    click_image(120, 80)
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "2")
    expect(popup).to_be_visible()
    page.click("#portal-delete")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    expect(popup).to_be_hidden()

    sign_off_all(page)
    page.click("#export")
    dialog = page.locator("#export-dialog")
    expect(dialog).to_contain_text("Doors: 0")
    expect(dialog).to_contain_text("Windows: 1")
    expect(dialog).to_contain_text("1 window will import as an open door; use *Enable Window*")
    page.select_option("#export-target", "foundry")
    expect(dialog).not_to_contain_text("Enable Window")
    page.select_option("#export-target", "smoke")
    with page.expect_download() as info:
        page.click("#export-download")
    parsed = json.loads(Path(info.value.path()).read_text())
    assert len(parsed["line_of_sight"]) == 2
    assert len(parsed["portals"]) == 1
    assert parsed["portals"][0]["bounds"] == [{"x": 4, "y": 5}, {"x": 7, "y": 5}]
    assert parsed["portals"][0]["closed"] is False


def open_walls_step(
    page: Page,
    server_url: str,
    tmp_path,
    *,
    outlines=(),
    portals=(),
    lights=(),
    structural=None,
):
    """Opens a mocked draft: one structural wall and one square outline, plus any extras."""
    path = tmp_path / "crypt.png"
    path.write_bytes(_CRYPT_PNG)
    page.route(
        "**/api/detect",
        lambda route: route.fulfill(
            json={
                "structural_walls": structural
                or [{"points": [[1, 1], [7, 1], [7, 7]], "source": "detector"}],
                "object_outlines": [
                    {"points": [[3, 4], [4, 4], [4, 5], [3, 5], [3, 4]], "source": "detector"},
                    *outlines,
                ],
                "portals": list(portals),
                "lights": list(lights),
                "auto_strategy": "floor-boundary",
                "strategy_used": "floor-boundary",
            }
        ),
    )
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    expect(page.locator("#grid-sizes button").first).to_have_text("50 px")
    page.click("#confirm")
    expect(page.locator("#toolbar")).to_be_visible()
    expect(page.locator("#spinner")).to_be_hidden()
    to_page = image_to_page(page)
    # grid units (50 px each) to page coordinates
    return lambda gx, gy: to_page(gx * 50, gy * 50)


def image_to_page(page: Page, width: int = 400, height: int = 400):
    """Maps battlemat pixels to page coordinates at the initial fit-to-canvas view."""
    box = page.locator("#canvas").bounding_box()
    assert box is not None
    scale = min(box["width"] / width, box["height"] / height, 1)
    left = box["x"] + (box["width"] - width * scale) / 2
    top = box["y"] + (box["height"] - height * scale) / 2
    return lambda x, y: (left + x * scale, top + y * scale)


def form_fields(request) -> dict[str, str]:
    """The plain form fields of a multipart request, leaving out the image file."""
    body = request.post_data_buffer or b""
    pattern = rb'name="(\w+)"\r\n\r\n([^\r]*)\r\n'
    return {m[1].decode(): m[2].decode() for m in re.finditer(pattern, body)}


def reopen(page: Page, tmp_path):
    """Opens the battlemat from open_walls_step again, as the GM does after a reload."""
    page.set_input_files("#file", str(tmp_path / "crypt.png"))


def sign_off_all(page: Page):
    for step in ("walls", "portals", "lights"):
        button = page.locator(f"#signoff-{step}")
        if button.get_attribute("data-signed") != "true":
            button.click()


def signed(page: Page) -> list[str]:
    return [
        step
        for step in ("walls", "portals", "lights")
        if page.locator(f"#signoff-{step}").get_attribute("data-signed") == "true"
    ]


def test_sign_off_gates_export_and_edits_clear_sign_offs(page: Page, server_url: str, tmp_path):
    page.route(
        "**/api/redetect-walls",
        lambda route: route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 9], [9, 9]], "source": "detector"}],
                "object_outlines": [],
                "strategy_used": "paired-edges",
            }
        ),
    )
    at = open_walls_step(page, server_url, tmp_path)
    export = page.locator("#export")
    expect(export).to_be_disabled()

    sign_off_all(page)
    expect(export).to_be_enabled()
    assert signed(page) == ["walls", "portals", "lights"]

    page.click("#signoff-walls")
    assert signed(page) == ["portals", "lights"]
    expect(export).to_be_disabled()
    page.click("#signoff-walls")
    expect(export).to_be_enabled()

    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.click(*at(5, 6))
    page.mouse.dblclick(*at(5, 6))
    assert signed(page) == ["portals", "lights"]
    expect(export).to_be_disabled()

    sign_off_all(page)
    page.click("#outlines-as-walls")
    assert signed(page) == ["portals", "lights"]

    sign_off_all(page)
    page.keyboard.press("p")
    page.mouse.click(*at(6, 6))
    page.mouse.click(*at(5, 6))
    assert signed(page) == ["walls", "lights"]

    sign_off_all(page)
    page.keyboard.press("l")
    page.mouse.click(*at(8, 2))
    assert signed(page) == ["walls", "portals"]

    sign_off_all(page)
    page.click("#export")
    page.select_option("#export-target", "foundry")
    assert signed(page) == ["walls", "portals", "lights"]
    with page.expect_download():
        page.click("#export-download")
    assert signed(page) == ["walls", "portals", "lights"]
    expect(export).to_be_enabled()

    page.once("dialog", lambda d: d.accept())
    page.click("#strategy-paired-edges input")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/0")
    assert signed(page) == ["lights"]
    expect(export).to_be_disabled()


def download_uvtt(page: Page) -> dict:
    sign_off_all(page)
    page.click("#export")
    with page.expect_download() as info:
        page.click("#export-download")
    return json.loads(Path(info.value.path()).read_text())


@pytest.mark.skipif("MAP_TO_UVTT_ZIP" not in os.environ, reason="requires Windows release ZIP")
def test_portable_zip(page: Page, tmp_path):
    with zipfile.ZipFile(os.environ["MAP_TO_UVTT_ZIP"]) as archive:
        archive.extractall(tmp_path)
    folder = tmp_path / "map-to-uvtt"
    assert not list(folder.rglob("opencv_videoio_ffmpeg*.dll"))
    notices = folder / "notices"
    assert b"Apache License" in (notices / "OpenSSL.txt").read_bytes()
    assert b"libffi - Copyright" in (notices / "libffi.txt").read_bytes()
    exe = folder / "map-to-uvtt.exe"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}/"
    with subprocess.Popen([exe, "--no-browser", "--port", str(port)], cwd=tmp_path) as app:
        try:
            deadline = time.monotonic() + 40
            while True:
                assert app.poll() is None, "Executable exited before startup"
                with socket.socket() as probe:
                    if probe.connect_ex(("127.0.0.1", port)) == 0:
                        break
                assert time.monotonic() < deadline, "Executable did not start"
                time.sleep(0.1)
            page.goto(url)
            expect(page.locator("#version")).to_have_text(version("map-to-uvtt"))
            launch = subprocess.run(
                [
                    exe.with_name("map-to-uvtt-cli.exe"),
                    "--no-browser",
                    "--port",
                    str(port),
                    gridded_mat(tmp_path),
                ],
                text=True,
                capture_output=True,
                timeout=20,
                check=True,
            )
            assert launch.stdout.startswith(f"Open {url}?tab=")
            page.goto(launch.stdout.split()[1])
            expect(page.locator("#status")).to_contain_text("grid.png")
            page.fill("#ppg", "50")
            page.click("#confirm")
            page.click("#tool-draw")
            at = image_to_page(page, 600, 400)
            page.mouse.click(*at(250, 250))
            page.mouse.dblclick(*at(400, 250))
            result = download_uvtt(page)
            assert result["line_of_sight"]
            assert result["resolution"]["pixels_per_grid"] == 50
            assert result["image"]
            page.close()
            assert app.wait(timeout=22) == 0
        finally:
            if app.poll() is None:
                app.kill()


def test_edit_walls_draw_drag_split_delete_promote_then_export(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    draft = page.locator("#canvas")

    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.click(*at(5, 6))
    page.mouse.dblclick(*at(5, 6))
    expect(draft).to_have_attribute("data-draft", "2/1")
    expect(draft).to_have_attribute("data-selected", "structural")

    page.click("#tool-split")
    page.mouse.click(*at(3, 6))
    expect(draft).to_have_attribute("data-draft", "3/1")
    page.click("#tool-delete")
    expect(draft).to_have_attribute("data-draft", "2/1")

    page.mouse.click(*at(4, 1))
    expect(draft).to_have_attribute("data-selected", "structural")
    page.mouse.move(*at(7, 1))
    page.mouse.down()
    page.mouse.move(*at(6, 2), steps=4)
    page.mouse.up()
    expect(draft).to_have_attribute("data-selected", "structural")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: move wall")

    page.mouse.click(*at(3.5, 4))
    expect(draft).to_have_attribute("data-selected", "outlines")
    page.locator("#popup").get_by_role("button", name="Structural", exact=True).click()
    expect(draft).to_have_attribute("data-draft", "3/0")
    expect(draft).to_have_attribute("data-selected", "structural")

    parsed = download_uvtt(page)
    lines = [[(p["x"], p["y"]) for p in line] for line in parsed["line_of_sight"]]
    assert [(1, 1), (6, 2), (7, 7)] in lines
    assert [(2, 6), (3, 6)] in lines or [(3, 6), (5, 6)] in lines
    assert [(3, 4), (4, 4), (4, 5), (3, 5), (3, 4)] in lines
    assert len(lines) == 3
    assert parsed["objects_line_of_sight"] == []


def test_wall_popup_counts_points_closes_and_deletes_only_a_whole_line(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    popup = page.locator("#popup")
    page.mouse.click(*at(4, 1))
    expect(popup).to_be_visible()
    box = popup.bounding_box()
    assert box is not None and box["x"] > at(7, 1)[0]
    expect(popup).to_contain_text(re.compile(r"Points\s*3"))

    page.mouse.click(*at(7, 1))
    expect(page.locator("#tool-delete-point")).to_be_visible()
    expect(popup).to_be_hidden()
    page.mouse.click(*at(3.5, 4))
    # The square has four corners; the closing point is the starting point.
    expect(popup).to_contain_text(re.compile(r"Points\s*4"))
    popup.get_by_role("button", name="Close").click()
    expect(popup).to_be_hidden()
    page.mouse.click(*at(3.5, 4))
    page.keyboard.press("Escape")
    expect(popup).to_be_hidden()
    page.mouse.click(*at(3.5, 4))
    popup.get_by_role("button", name=re.compile("^Delete")).click()
    expect(popup).to_be_hidden()
    expect(page.get_by_role("button", name="Outline 1", exact=True)).to_have_count(0)

    # Zoom into one section so the wall's centre is no longer on the canvas.
    spot = at(4, 1)
    fit_pixels = count_color(page, STRUCTURAL)
    page.mouse.move(*spot)
    page.mouse.wheel(0, -1600)
    page.wait_for_function(f"({COUNT_COLOR})({STRUCTURAL}) > {fit_pixels}")
    page.mouse.click(*spot)
    expect(popup).to_be_visible()
    box = popup.bounding_box()
    panel = page.get_by_role("complementary").bounding_box()
    assert box is not None and panel is not None and box["x"] >= panel["x"] + panel["width"]


def test_wall_popup_hides_when_zoomed_into_the_empty_interior_of_an_l(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    page.mouse.click(*at(4, 1))
    expect(page.locator("#popup")).to_be_visible()
    page.mouse.move(*at(4, 4))
    page.mouse.wheel(0, -1600)
    page.wait_for_function(f"({COUNT_COLOR})({[0, 224, 255]}) === 0")
    expect(page.locator("#popup")).to_be_hidden()
    page.get_by_role("button", name="Wall 1", exact=True).click()
    expect(page.locator("#popup")).to_be_visible()


def test_wall_popup_switches_layers_and_undo_restores_the_walls_sign_off(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(
        page,
        server_url,
        tmp_path,
        structural=[
            {"points": [[1, 1], [7, 1]], "source": "detector"},
            {"points": [[1, 2], [2, 2]], "source": "detector"},
        ],
    )
    popup = page.locator("#popup")
    structural = popup.get_by_role("button", name="Structural", exact=True)
    outline = popup.get_by_role("button", name="Object outline", exact=True)
    wall_item = page.get_by_role("button", name="Wall 2", exact=True)
    outline_item = page.get_by_role("button", name="Outline 2", exact=True)

    structural_pixels = count_color(page, STRUCTURAL)
    page.mouse.click(*at(4, 1))
    expect(structural).to_have_attribute("aria-pressed", "true")
    sign_off_all(page)
    outline.click()
    expect(outline).to_have_attribute("aria-pressed", "true")
    expect(wall_item).to_have_count(0)
    expect(outline_item).to_be_visible()
    expect(page.locator("#toolbar").get_by_text("Make structural", exact=True)).to_have_count(0)
    assert signed(page) == ["portals", "lights"]
    page.keyboard.press("Escape")
    assert count_color(page, STRUCTURAL) < structural_pixels

    page.click("#undo")
    expect(wall_item).to_be_visible()
    expect(outline_item).to_have_count(0)
    expect(page.locator("#export")).to_be_enabled()
    page.click("#redo")
    expect(outline).to_have_attribute("aria-pressed", "true")
    sign_off_all(page)
    structural.click()
    expect(structural).to_have_attribute("aria-pressed", "true")
    expect(wall_item).to_be_visible()
    expect(outline_item).to_have_count(0)
    assert signed(page) == ["portals", "lights"]
    page.keyboard.press("Escape")
    assert count_color(page, STRUCTURAL) == structural_pixels

    page.click("#undo")
    expect(wall_item).to_have_count(0)
    expect(outline_item).to_be_visible()
    expect(page.locator("#export")).to_be_enabled()


def test_switching_a_drawn_wall_to_a_hidden_outline_frees_its_portal_and_back_hosts_it(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    popup = page.locator("#popup")
    page.uncheck("#show-outlines")
    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.click(*at(6, 6))
    page.keyboard.press("Enter")
    place_portal(page, at(3, 6), at(4, 6))
    expect(popup).to_contain_text("on Wall 2")
    page.keyboard.press("Escape")

    page.mouse.click(*at(5, 6))
    popup.get_by_role("button", name="Object outline", exact=True).click()
    expect(popup).to_be_hidden()
    expect(page.locator("#show-outlines")).not_to_be_checked()
    assert count_color(page, OUTLINE) == 0
    page.mouse.click(*at(3.5, 6))
    expect(popup).to_contain_text("freestanding")
    page.keyboard.press("Escape")

    page.check("#show-outlines")
    page.mouse.click(*at(5, 6))
    popup.get_by_role("button", name="Structural", exact=True).click()
    page.mouse.click(*at(3.5, 6))
    expect(popup).to_contain_text("on Wall 2")


def test_undo_keys_edit_the_wall_in_progress_not_history(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.dblclick(*at(3, 6))
    expect(canvas).to_have_attribute("data-draft", "2/1")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: add wall")

    page.mouse.click(*at(2, 8))
    page.mouse.click(*at(4, 8))
    page.mouse.click(*at(6, 8))
    expect(canvas).to_have_attribute("data-drawing", "3")
    page.keyboard.press("Control+Z")
    page.keyboard.press("Backspace")
    expect(canvas).to_have_attribute("data-drawing", "1")
    expect(canvas).to_have_attribute("data-draft", "2/1")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: add wall")

    page.keyboard.press("Escape")
    expect(canvas).to_have_attribute("data-drawing", "0")
    expect(canvas).to_have_attribute("data-draft", "2/1")

    page.keyboard.press("Control+Z")
    expect(canvas).to_have_attribute("data-draft", "1/1")
    page.keyboard.press("Control+Y")
    expect(canvas).to_have_attribute("data-draft", "2/1")


def test_redo_keys_and_history_buttons_are_inert_while_drawing_a_wall(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.mouse.click(*at(4, 1))
    page.mouse.click(*at(7, 1))
    page.click("#tool-delete-point")
    page.keyboard.press("Control+Z")
    expect(canvas).to_have_attribute("data-draft", "1/1")
    expect(page.locator("#redo")).to_be_enabled()

    page.click("#tool-draw")
    page.mouse.click(*at(2, 8))
    page.mouse.click(*at(4, 8))
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#redo")).to_be_disabled()
    page.keyboard.press("Control+Y")
    page.keyboard.press("Control+Shift+Z")
    assert saved_walls(page)["structural"] == [[(1, 1), (7, 1), (7, 7)]]
    expect(canvas).to_have_attribute("data-drawing", "2")

    page.keyboard.press("Escape")
    expect(canvas).to_have_attribute("data-drawing", "0")
    expect(canvas).to_have_attribute("data-tool", "wall")
    expect(page.locator("#redo")).to_be_enabled()
    page.keyboard.press("Escape")
    expect(canvas).to_have_attribute("data-tool", "select")


def test_a_selected_point_does_not_outlive_drawing_or_dragging(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.mouse.click(*at(4, 1))
    page.mouse.click(*at(7, 1))
    expect(page.locator("#tool-delete-point")).to_be_visible()

    page.click("#tool-draw")
    expect(page.locator("#tool-delete-point")).to_be_hidden()
    page.mouse.click(*at(2, 8))
    page.keyboard.press("Backspace")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    assert saved_walls(page)["structural"] == [[(1, 1), (7, 1), (7, 7)]]
    expect(canvas).to_have_attribute("data-draft", "1/1")

    page.mouse.click(*at(7, 1))
    expect(page.locator("#tool-delete-point")).to_be_visible()
    x, y = at(1, 1)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y + 30)
    page.mouse.up()
    expect(page.locator("#tool-delete-point")).to_be_hidden()
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: move wall")


def test_backspace_deletes_the_selected_point_and_a_click_with_jitter_moves_nothing(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    page.mouse.click(*at(4, 1))
    x, y = at(7, 1)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 2, y + 1)
    page.mouse.up()
    assert saved_walls(page)["structural"] == [[(1, 1), (7, 1), (7, 7)]]
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#tool-delete-point")).to_be_visible()

    page.keyboard.press("Backspace")
    assert saved_walls(page)["structural"] == [[(1, 1), (7, 7)]]


def test_deleting_a_middle_point_of_a_closed_triangle_leaves_an_open_line(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    page.click("#tool-draw")
    for p in [(2, 6), (4, 6), (3, 7.5)]:
        page.mouse.click(*at(*p))
    page.mouse.dblclick(*at(2, 6))
    page.click("#tool-draw")
    page.mouse.click(*at(4, 6))
    page.click("#tool-delete-point")
    assert saved_walls(page)["structural"][1] == [(2, 6), (3, 7.5)]


def test_export_outline_opt_in_writes_outlines_as_walls(page: Page, server_url: str, tmp_path):
    open_walls_step(page, server_url, tmp_path)
    parsed = download_uvtt(page)
    assert len(parsed["line_of_sight"]) == 1
    assert len(parsed["objects_line_of_sight"]) == 1
    page.check("#outlines-as-walls")
    parsed = download_uvtt(page)
    assert len(parsed["line_of_sight"]) == 2
    assert parsed["objects_line_of_sight"] == []


def test_detected_flame_opens_in_the_light_popup_and_export_contains_it(
    page: Page, server_url: str, tmp_path
):
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 80, 320, 320), fill=(200, 180, 140))
    draw.ellipse((175, 135, 185, 145), (255, 200, 40))
    path = tmp_path / "torch.png"
    image.save(path)

    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "1")
    expect(page.locator("#lights-count")).to_have_text("1 light(s) detected.")

    # the flame sits at grid (4.5, 3.5) = image pixel (180, 140)
    spot = page.evaluate(
        """() => {
          const c = document.getElementById('canvas');
          const r = c.getBoundingClientRect();
          const s = Math.min(c.clientWidth / 400, c.clientHeight / 400, 1);
          const ox = (c.clientWidth - 400 * s) / 2, oy = (c.clientHeight - 400 * s) / 2;
          return { x: r.left + ox + 180 * s, y: r.top + oy + 140 * s };
        }"""
    )
    page.mouse.click(spot["x"], spot["y"])
    expect(page.locator("#light-range")).to_have_value("40")
    expect(page.locator("#light-color")).to_have_value("ffffb450")

    sign_off_all(page)
    page.click("#export")
    expect(page.locator("#export-dialog")).to_contain_text("Lights: 1")
    with page.expect_download() as info:
        page.click("#export-download")
    parsed = json.loads(Path(info.value.path()).read_text())
    assert len(parsed["lights"]) == 1
    exported = parsed["lights"][0]
    assert exported["range"] == 40
    assert exported["color"] == "ffffb450"
    assert exported["shadows"] is True


def test_place_move_edit_and_delete_lights_then_export(page: Page, server_url: str, tmp_path):
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    ImageDraw.Draw(image).rectangle((80, 80, 320, 320), fill=(200, 180, 140))
    path = tmp_path / "plain.png"
    image.save(path)

    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "0")

    def at(px, py):
        return page.evaluate(
            """([px, py]) => {
              const c = document.getElementById('canvas');
              const r = c.getBoundingClientRect();
              const s = Math.min(c.clientWidth / 400, c.clientHeight / 400, 1);
              const ox = (c.clientWidth - 400 * s) / 2, oy = (c.clientHeight - 400 * s) / 2;
              return { x: r.left + ox + px * s, y: r.top + oy + py * s };
            }""",
            [px, py],
        )

    first, second = at(120, 120), at(240, 240)
    page.keyboard.press("l")
    page.mouse.click(first["x"], first["y"])
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "1")
    expect(page.locator("#light-range")).to_have_value("40")
    expect(page.locator("#light-color")).to_have_value("ffffb450")
    page.keyboard.press("Escape")
    page.keyboard.press("l")
    page.mouse.click(second["x"], second["y"])
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "2")

    # drag the second light onto grid x = 7 (image pixel 280)
    target = at(280, 240)
    page.mouse.move(second["x"], second["y"])
    page.mouse.down()
    page.mouse.move(target["x"], target["y"], steps=5)
    page.mouse.up()
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: move light")

    for field, value in [
        ("#light-range", "20"),
        ("#light-intensity", "0.5"),
        ("#light-color", "#112233"),
    ]:
        page.fill(field, value)
        page.press(field, "Enter")
    page.locator("#light-shadows").uncheck()
    expect(page.locator("#light-color")).to_have_value("ff112233")

    page.keyboard.press("Escape")
    page.mouse.click(first["x"], first["y"])
    page.click("#light-delete")
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "1")

    sign_off_all(page)
    page.click("#export")
    with page.expect_download() as info:
        page.click("#export-download")
    lights = json.loads(Path(info.value.path()).read_text())["lights"]
    assert lights == [
        {
            "position": {"x": 7, "y": 6},
            "range": 20,
            "intensity": 0.5,
            "color": "ff112233",
            "shadows": False,
        }
    ]


def test_export_dialog_blocks_draft_shortcuts(page: Page, server_url, tmp_path):
    open_walls_step(page, server_url, tmp_path)
    page.get_by_role("button", name="Wall 1", exact=True).click()
    sign_off_all(page)
    page.click("#export")
    expect(page.locator("#export-dialog")).to_be_visible()
    page.keyboard.press("Delete")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/1")
    page.keyboard.press("Control+z")
    page.keyboard.press("w")
    page.click("#export-cancel")
    expect(page.locator("#canvas")).to_have_attribute("data-selected", "structural")
    expect(page.locator("#canvas")).to_have_attribute("data-tool", "select")
    expect(page.locator("#export")).to_be_enabled()


def test_download_waits_for_the_selected_export_target(page: Page, server_url, tmp_path):
    light = {"position": [2, 2], "range": 4, "intensity": 1, "color": "ffffb450", "shadows": True}
    open_walls_step(page, server_url, tmp_path, lights=[light])
    sign_off_all(page)
    page.click("#export")
    download = page.locator("#export-download")
    expect(download).to_be_visible()
    expect(download).to_be_enabled()
    pending = []
    page.route("**/api/export", lambda route: pending.append(route))
    with page.expect_request("**/api/export"):
        page.select_option("#export-target", "foundry")
    expect(download).to_be_disabled()
    pending[0].continue_()
    with page.expect_download() as info:
        download.click()
    assert info.value.suggested_filename == "crypt-foundry.uvtt"
    assert json.loads(Path(info.value.path()).read_text())["lights"][0]["range"] == 4


def test_dialog_target_toggle_changes_range_unit_notes_and_file_name(
    page: Page, server_url: str, tmp_path
):
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 80, 320, 320), fill=(200, 180, 140))
    draw.ellipse((175, 135, 185, 145), (255, 200, 40))
    path = tmp_path / "torch.png"
    image.save(path)

    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.fill("#ppg", "40")
    page.click("#confirm")
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "1")
    expect(page.locator("#ambient")).not_to_have_attribute("open", "")
    spot = page.evaluate(
        """() => {
          const c = document.getElementById('canvas');
          const r = c.getBoundingClientRect();
          const s = Math.min(c.clientWidth / 400, c.clientHeight / 400, 1);
          const ox = (c.clientWidth - 400 * s) / 2, oy = (c.clientHeight - 400 * s) / 2;
          return { x: r.left + ox + 180 * s, y: r.top + oy + 140 * s };
        }"""
    )
    page.mouse.click(spot["x"], spot["y"])
    attrs = page.locator("#popup")
    expect(attrs).to_contain_text("Range (feet)")

    sign_off_all(page)
    page.click("#export")
    dialog = page.locator("#export-dialog")
    expect(dialog).not_to_contain_text("untested")
    page.select_option("#export-target", "foundry")
    expect(dialog).to_contain_text("Foundry import is untested.")
    expect(dialog).to_contain_text("Lights: 1")
    expect(attrs).to_contain_text("Range (squares)")
    expect(page.locator("#light-range")).to_have_value("8")
    with page.expect_download() as info:
        page.click("#export-download")
    assert info.value.suggested_filename == "torch-foundry.uvtt"
    assert json.loads(Path(info.value.path()).read_text())["lights"][0]["range"] == 8

    sign_off_all(page)
    page.click("#export")
    page.select_option("#export-target", "smoke")
    expect(page.locator("#light-range")).to_have_value("40")
    with page.expect_download() as info:
        page.click("#export-download")
    assert info.value.suggested_filename == "torch-smoke.uvtt"


def test_drop_during_detection_does_not_apply_the_previous_draft(page: Page, server_url, tmp_path):
    page.goto(server_url)
    path = gridded_mat(tmp_path)
    page.set_input_files("#file", path)
    pending = []
    page.route("**/api/detect", lambda route: pending.append(route))
    with page.expect_request("**/api/detect"):
        page.click("#confirm")
    expect(page.locator("#spinner")).to_be_visible()
    page.evaluate(
        """bytes => {
            const dataTransfer = new DataTransfer();
            dataTransfer.items.add(new File([new Uint8Array(bytes)], "other.png"));
            document.querySelector("#stage").dispatchEvent(new DragEvent("drop", {dataTransfer}));
        }""",
        list(path.read_bytes()),
    )
    expect(page.locator("#status")).to_contain_text("other.png")
    pending[0].fulfill(
        json={
            "structural_walls": [{"points": [[1, 1], [7, 1]], "source": "detector"}],
            "object_outlines": [],
            "auto_strategy": "floor-boundary",
            "strategy_used": "floor-boundary",
        }
    )
    expect(page.locator("#spinner")).to_be_hidden()
    expect(page.locator("#grid-step")).to_be_visible()
    expect(page.locator("#review")).to_be_hidden()
    page.set_input_files("#file", path)
    expect(page.locator("#status")).to_contain_text("grid.png")


def test_reopening_same_battlemat_always_restores_the_draft(page: Page, server_url, tmp_path):
    open_walls_step(page, server_url, tmp_path)
    for category in ("walls", "portals", "lights"):
        page.click(f"#signoff-{category}")
        before = signed(page)
        expect(page.locator("#undo")).to_be_enabled()
        page.set_input_files("#file", [])
        reopen(page, tmp_path)
        expect(page.locator("#undo")).to_be_disabled()
        assert signed(page) == before


def test_parallel_tabs_keep_same_battlemat_signoffs_separate(page: Page, server_url, tmp_path):
    open_walls_step(page, server_url, tmp_path)
    sign_off_all(page)
    other = page.context.new_page()
    open_walls_step(other, server_url, tmp_path)
    assert signed(other) == []
    other.click("#signoff-walls")
    page.once("dialog", lambda dialog: dialog.accept())
    page.reload()
    reopen(page, tmp_path)
    expect(page.locator("#review")).to_be_visible()
    assert signed(page) == ["walls", "portals", "lights"]
    other.once("dialog", lambda dialog: dialog.accept())
    other.reload()
    reopen(other, tmp_path)
    expect(other.locator("#review")).to_be_visible()
    assert signed(other) == ["walls"]
    other.close()


def test_draft_and_sign_offs_survive_reload(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.click(*at(5, 6))
    page.mouse.dblclick(*at(5, 6))
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/1")
    page.click("#outlines-as-walls")
    page.click("#ambient summary")
    page.fill("#feet-per-square", "10")
    page.locator("#feet-per-square").dispatch_event("change")
    sign_off_all(page)

    prompts = []
    page.once("dialog", lambda dialog: prompts.append(dialog.type) or dialog.accept())
    page.reload()
    assert prompts == ["beforeunload"]
    expect(page.locator("#hint")).to_be_visible()
    reopen(page, tmp_path)
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/1")
    expect(page.locator("#review")).to_be_visible()
    expect(page.locator("#stage")).to_have_attribute("data-grid-confirmed", "50")
    assert signed(page) == ["walls", "portals", "lights"]
    expect(page.locator("#export")).to_be_enabled()
    expect(page.locator("#outlines-as-walls")).to_be_checked()
    expect(page.locator("#feet-per-square")).to_have_value("10")


def test_discard_and_start_over_confirms_then_returns_to_grid_step(
    page: Page, server_url: str, tmp_path
):
    open_walls_step(page, server_url, tmp_path)
    sign_off_all(page)

    page.once("dialog", lambda d: d.dismiss())
    page.click("#discard")
    expect(page.locator("#review")).to_be_visible()
    assert signed(page) == ["walls", "portals", "lights"]

    page.once("dialog", lambda d: d.accept())
    page.click("#discard")
    expect(page.locator("#review")).to_be_hidden()
    expect(page.locator("#confirm")).to_be_visible()
    expect(page.locator("#grid-step").get_by_label("Other")).to_be_visible()

    page.reload()
    reopen(page, tmp_path)
    expect(page.locator("#confirm")).to_be_visible()
    expect(page.locator("#review")).to_be_hidden()


def test_reopening_a_signed_demotion_preserves_the_freestanding_portal(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(
        page,
        server_url,
        tmp_path,
        structural=[
            {"points": [[1, 2], [7, 2]], "source": "detector"},
            {"points": [[3, 5], [3, 2]], "source": "detector"},
            {"points": [[5, 2], [5, 5]], "source": "detector"},
        ],
        portals=[
            {"position": [4, 2], "bounds": [[3, 2], [5, 2]], "closed": True, "source": "detector"}
        ],
    )
    page.mouse.click(*at(6, 2))
    page.locator("#popup").get_by_role("button", name="Object outline").click()
    before = download_uvtt(page)
    assert before["portals"][0]["freestanding"] is True
    page.reload()
    reopen(page, tmp_path)
    expect(page.locator("#export")).to_be_enabled()
    page.mouse.click(*at(4, 2))
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    assert download_uvtt(page) == before


def test_change_grid_discards_draft_and_sign_offs_but_keeps_wall_strategy(
    page: Page, server_url: str, tmp_path
):
    page.route(
        "**/api/redetect-walls",
        lambda route: route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 9], [9, 9]], "source": "detector"}],
                "object_outlines": [],
                "strategy_used": "paired-edges",
            }
        ),
    )
    open_walls_step(page, server_url, tmp_path)
    page.once("dialog", lambda d: d.accept())
    page.click("#strategy-paired-edges input")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/0")
    sign_off_all(page)

    requests: list[dict] = []

    def detect(route):
        requests.append(form_fields(route.request))
        route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 1], [2, 1]], "source": "detector"}] * 3,
                "object_outlines": [],
                "auto_strategy": "floor-boundary",
                "strategy_used": "paired-edges",
            }
        )

    page.route("**/api/detect", detect)
    messages: list[str] = []

    def accept(dialog):
        messages.append(dialog.message)
        dialog.accept()

    section = panel_grid(page)
    other = section.get_by_label("Other")
    expect(other).to_be_enabled()
    other.fill("70")
    expect(section.get_by_text("This size does not tile", exact=False)).to_be_visible()
    assert not requests
    page.once("dialog", accept)
    other.press("Enter")
    assert all(word in messages[0] for word in ("draft", "sign-offs", "edits"))
    expect(page.get_by_role("button", name="Wall 3", exact=True)).to_be_visible()
    assert requests == [{"pixels_per_grid": "70", "wall_strategy": "paired-edges"}]
    expect(page.locator("#export")).to_be_disabled()
    for category in ("walls", "portals", "lights"):
        expect(page.get_by_role("button", name=f"Sign off {category}", exact=True)).to_be_visible()
    expect(page.locator("#strategy-paired-edges input")).to_be_checked()
    expect(section.get_by_text("This size does not tile", exact=False)).to_be_visible()
    expect(page.locator("#grid-step")).to_be_hidden()

    page.click("#undo")
    expect(other).to_have_value("50")
    expect(page.get_by_role("button", name="Wall 3", exact=True)).to_be_hidden()
    expect(page.locator("#export")).to_be_enabled()


def test_undo_restores_cleared_sign_off_and_redo_reapplies(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#redo")).to_be_disabled()
    sign_off_all(page)
    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.click(*at(5, 6))
    page.mouse.dblclick(*at(5, 6))
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/1")
    assert signed(page) == ["portals", "lights"]
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: add wall")

    page.click("#undo")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/1")
    assert signed(page) == ["walls", "portals", "lights"]
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: sign off Lights")
    expect(page.locator("#redo")).to_have_attribute("title", "Redo: add wall")

    page.click("#redo")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/1")
    assert signed(page) == ["portals", "lights"]
    expect(page.locator("#redo")).to_be_disabled()

    page.click("#undo")
    page.keyboard.press("Control+Shift+Z")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/1")
    page.keyboard.press("Control+Z")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/1")


def test_undo_flashes_the_category_it_changed_and_reselects_the_feature(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    page.keyboard.press("p")
    page.mouse.click(*at(6, 6))
    page.mouse.click(*at(5, 6))
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    page.keyboard.press("Escape")
    page.mouse.click(*at(6, 6))
    page.click("#portal-window")
    expect(page.locator("#portal-window")).to_have_attribute("aria-pressed", "true")

    page.click("#undo")
    expect(page.locator("#portal-door")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#canvas")).to_have_attribute("data-selected", "portal")
    expect(page.locator("#review")).to_have_attribute("data-highlight", "portals")
    expect(page.locator("#review")).not_to_have_attribute("data-highlight", "portals")


def test_undo_strategy_switch_restores_old_walls_without_redetecting(
    page: Page, server_url: str, tmp_path
):
    page.route(
        "**/api/redetect-walls",
        lambda route: route.fulfill(
            json={
                "structural_walls": [{"points": [[1, 9], [9, 9]], "source": "detector"}] * 3,
                "object_outlines": [],
                "strategy_used": "paired-edges",
            }
        ),
    )
    open_walls_step(page, server_url, tmp_path)
    page.keyboard.press("p")
    page.mouse.click(300, 300)
    portals = page.locator("#canvas").get_attribute("data-portals")
    page.once("dialog", lambda d: d.accept())
    page.click("#strategy-paired-edges input")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "3/0")

    calls: list[str] = []
    page.route("**/api/redetect-walls", lambda route: calls.append("x") or route.abort())
    page.route("**/api/detect", lambda route: calls.append("x") or route.abort())
    page.click("#undo")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "1/1")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", portals or "")
    expect(page.locator("#strategy-floor-boundary input")).to_be_checked()
    page.click("#redo")
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "3/0")
    assert calls == []


def test_history_is_empty_after_reload(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    page.click("#tool-draw")
    page.mouse.click(*at(2, 6))
    page.mouse.click(*at(5, 6))
    page.mouse.dblclick(*at(5, 6))
    expect(page.locator("#undo")).to_be_enabled()
    page.once("dialog", lambda dialog: dialog.accept())
    page.reload()
    reopen(page, tmp_path)
    expect(page.locator("#canvas")).to_have_attribute("data-draft", "2/1")
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#redo")).to_be_disabled()


def test_undo_grid_change_restores_old_grid_and_draft(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    page.click("#tool-light")
    page.mouse.click(*at(5, 6))
    light = page.get_by_role("button", name="Light 1", exact=True)
    expect(light).to_be_visible()
    section = panel_grid(page)
    other = section.get_by_label("Other")
    prompts = []
    page.on("dialog", lambda d: prompts.append(d.message) or d.accept())
    other.fill("70")
    section.get_by_role("button", name="100 px").click()
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: change grid")
    expect(light).to_be_hidden()
    expect(other).to_have_value("100")
    assert len(prompts) == 1

    page.click("#undo")
    expect(light).to_be_visible()
    expect(other).to_have_value("50")
    page.click("#redo")
    expect(light).to_be_hidden()
    expect(other).to_have_value("100")


def test_popup_edits_are_recorded_with_their_new_value(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    page.keyboard.press("p")
    page.mouse.click(*at(6, 6))
    page.mouse.click(*at(5, 6))
    page.click("#portal-window")
    expect(page.locator("#portal-window")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: edit portal")
    page.click("#undo")
    expect(page.locator("#portal-door")).to_have_attribute("aria-pressed", "true")
    page.click("#redo")
    expect(page.locator("#portal-window")).to_have_attribute("aria-pressed", "true")

    page.keyboard.press("l")
    page.mouse.click(*at(3, 3))
    page.click("#light-shadows")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: edit light")
    page.click("#undo")
    expect(page.locator("#light-shadows")).to_be_checked()
    page.click("#redo")
    expect(page.locator("#light-shadows")).not_to_be_checked()


def test_keyboard_undo_does_nothing_while_a_grid_change_is_pending(
    page: Page, server_url: str, tmp_path
):
    open_walls_step(page, server_url, tmp_path)
    page.click("#signoff-walls")
    pending = []
    page.route("**/api/detect", lambda route: pending.append(route))
    section = panel_grid(page)
    page.once("dialog", lambda d: d.accept())
    section.get_by_role("button", name="100 px").click()
    expect(page.locator("#spinner")).to_be_visible()
    expect(page.locator("#grid-step")).to_be_hidden()
    page.keyboard.press("Control+Z")
    pending[0].fulfill(
        json={
            "structural_walls": [],
            "object_outlines": [],
            "auto_strategy": "floor-boundary",
            "strategy_used": "floor-boundary",
        }
    )
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: change grid")
    page.click("#undo")
    assert signed(page) == ["walls"]


def saved_walls(page: Page) -> dict[str, list[list[tuple[float, float]]]]:
    """The structural walls and object outlines as autosaved, as lists of (x, y) points."""
    draft = page.evaluate(
        """() => {
          const key = Object.keys(localStorage).find((k) => k.startsWith('map-to-uvtt:draft:'));
          return JSON.parse(localStorage.getItem(key)).draft;
        }"""
    )
    return {
        name: [[(x, y) for x, y in wall["points"]] for wall in draft[name]]
        for name in ("structural", "outlines")
    }


def test_delete_one_point_joins_shortens_or_removes_the_line_in_one_undo_step(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    draft = page.locator("#canvas")
    page.mouse.click(*at(4, 1))
    expect(draft).to_have_attribute("data-selected", "structural")

    page.mouse.click(*at(7, 1))
    expect(draft).to_have_attribute("data-selected", "structural-point")
    page.click("#tool-delete-point")
    assert saved_walls(page)["structural"] == [[(1, 1), (7, 7)]]
    expect(draft).to_have_attribute("data-draft", "1/1")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: delete point")

    page.keyboard.press("Control+Z")
    assert saved_walls(page)["structural"] == [[(1, 1), (7, 1), (7, 7)]]

    page.mouse.click(*at(1, 1))
    page.keyboard.press("Delete")
    assert saved_walls(page)["structural"] == [[(7, 1), (7, 7)]]
    expect(draft).to_have_attribute("data-draft", "1/1")

    page.mouse.click(*at(7, 7))
    page.keyboard.press("Delete")
    expect(draft).to_have_attribute("data-draft", "0/1")
    page.keyboard.press("Control+Z")
    expect(draft).to_have_attribute("data-draft", "1/1")

    page.mouse.click(*at(3.5, 4))
    expect(draft).to_have_attribute("data-selected", "outlines")
    page.mouse.click(*at(3, 4))
    page.keyboard.press("Delete")
    assert saved_walls(page)["outlines"] == [[(4, 4), (4, 5), (3, 5), (4, 4)]]


LIGHT = [255, 180, 80]


def open_editor_with_every_feature(page: Page, server_url: str, tmp_path):
    """The walls fixture plus a crossing outline, two portals, and two lights.

    The structural wall, the crossing outline, and a light all pass through grid (5, 1);
    the first portal sits on the wall's right-hand side; the second light is in the open.
    """
    portal = {"rotation": 0, "closed": True, "source": "detector"}
    light = {"range": 4, "intensity": 1, "color": "ffffb450", "shadows": True}
    return open_walls_step(
        page,
        server_url,
        tmp_path,
        outlines=[{"points": [[5, 0], [5, 2]], "source": "detector"}],
        portals=[
            {**portal, "position": [7, 3.5], "bounds": [[7, 3], [7, 4]], "freestanding": False},
            {**portal, "position": [2.5, 3], "bounds": [[2, 3], [3, 3]], "freestanding": True},
        ],
        lights=[
            {**light, "position": [5, 1]},
            {**light, "position": [5.5, 5.5]},
        ],
    )


def test_walls_outlines_and_portals_are_drawn_together_and_lights_toggle(
    page: Page, server_url: str, tmp_path
):
    open_editor_with_every_feature(page, server_url, tmp_path)
    for color in (STRUCTURAL, OUTLINE, DOOR, LIGHT):
        assert page.evaluate(COUNT_COLOR, color) > 0

    page.uncheck("#show-lights")
    page.wait_for_function(f"({COUNT_COLOR})({LIGHT}) === 0")
    for color in (STRUCTURAL, OUTLINE, DOOR):
        assert page.evaluate(COUNT_COLOR, color) > 0

    page.check("#show-lights")
    page.wait_for_function(f"({COUNT_COLOR})({LIGHT}) > 0")


def test_one_toolbar_and_the_shortcuts_switch_tools(page: Page, server_url: str, tmp_path):
    open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    expect(canvas).to_have_attribute("data-tool", "select")
    for key, tool in [("w", "wall"), ("p", "portal"), ("l", "light"), ("v", "select")]:
        page.keyboard.press(key)
        expect(canvas).to_have_attribute("data-tool", tool)
    page.keyboard.press("w")
    expect(canvas).to_have_attribute("data-tool", "wall")
    page.keyboard.press("Escape")
    expect(canvas).to_have_attribute("data-tool", "select")

    for button, tool in [
        ("#tool-draw", "wall"),
        ("#tool-portal", "portal"),
        ("#tool-light", "light"),
        ("#tool-split", "split"),
        ("#tool-select", "select"),
    ]:
        page.click(button)
        expect(canvas).to_have_attribute("data-tool", tool)
        expect(page.locator(button)).to_have_class(re.compile("active"))
    expect(page.locator("#tool-delete")).to_be_visible()


def test_a_click_picks_the_nearest_feature_by_priority(page: Page, server_url: str, tmp_path):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    for spot, picked in [
        ((7, 1), "structural-point"),
        ((7, 3), "portal-end"),
        ((7, 3.5), "portal"),
        ((7, 5), "structural"),
        ((3.5, 5), "outlines"),
        ((5, 1), "structural"),
        ((5.5, 5.5), "light"),
        ((0.2, 5), ""),
    ]:
        page.mouse.click(*at(*spot))
        expect(canvas).to_have_attribute("data-selected", picked)

    page.uncheck("#show-lights")
    page.mouse.click(*at(5.5, 5.5))
    expect(canvas).to_have_attribute("data-selected", "")


def test_tab_cycles_the_candidates_under_the_cursor(page: Page, server_url: str, tmp_path):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.mouse.move(*at(5, 1))
    for picked in ["structural", "outlines", "light", "structural"]:
        page.keyboard.press("Tab")
        expect(canvas).to_have_attribute("data-selected", picked)
    page.keyboard.press("Shift+Tab")
    expect(canvas).to_have_attribute("data-selected", "light")

    page.uncheck("#show-lights")
    page.evaluate("document.activeElement.blur()")
    page.mouse.move(*at(5, 1))
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    expect(canvas).to_have_attribute("data-selected", "structural")


@pytest.mark.parametrize("control", ["#snap-toggle", "#strategy-floor-boundary input"])
def test_delete_works_after_checkbox_and_radio_clicks(page: Page, server_url, tmp_path, control):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    page.mouse.click(*at(5.5, 5.5))
    page.click(control)
    page.keyboard.press("Delete")
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "1")


def test_only_primary_click_places_a_light(page: Page, server_url, tmp_path):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    page.keyboard.press("l")
    canvas = page.locator("#canvas")
    page.mouse.click(*at(4, 4), button="right")
    page.mouse.click(*at(4, 4), button="middle")
    expect(canvas).to_have_attribute("data-lights", "2")
    page.mouse.click(*at(4, 4))
    expect(canvas).to_have_attribute("data-lights", "3")


def test_cancelled_press_cannot_place_a_light(page: Page, server_url, tmp_path):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    page.keyboard.press("l")
    canvas = page.locator("#canvas")
    x, y = at(4, 4)
    page.mouse.move(x, y)
    page.mouse.down()
    canvas.dispatch_event("pointercancel", {"pointerId": 1})
    page.mouse.up()
    page.mouse.click(x, y, button="right")
    expect(canvas).to_have_attribute("data-lights", "2")
    page.mouse.down()
    canvas.dispatch_event("pointerup", {"pointerId": 2, "clientX": x, "clientY": y})
    expect(canvas).to_have_attribute("data-lights", "2")
    page.mouse.up()
    expect(canvas).to_have_attribute("data-lights", "3")


def test_light_edits_keep_focus_in_the_popup(page: Page, server_url, tmp_path):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    page.mouse.click(*at(5.5, 5.5))
    page.fill("#light-range", "40")
    page.keyboard.press("Tab")
    expect(page.locator("#light-intensity")).to_be_focused()
    page.fill("#light-intensity", "2")
    page.click("#light-color")
    expect(page.locator("#light-color")).to_be_focused()


def test_light_popup_sits_beside_the_light_and_edits_in_one_undo_step(
    page: Page, server_url: str, tmp_path
):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    popup = page.locator("#popup")
    canvas = page.locator("#canvas")
    expect(popup).to_be_hidden()
    spot = at(5.5, 5.5)
    page.mouse.click(*spot)
    expect(popup).to_be_visible()
    box = popup.bounding_box()
    assert box is not None and box["x"] > spot[0]
    expect(popup).to_contain_text("Range (feet)")
    expect(page.locator("#light-range")).to_have_value("20")
    for field in ("#light-intensity", "#light-color", "#light-shadows", "#light-delete"):
        expect(page.locator(field)).to_be_visible()

    sign_off_all(page)
    page.fill("#light-range", "40")
    page.press("#light-range", "Enter")
    assert signed(page) == ["walls", "portals"]
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: edit light")
    page.click("#undo")
    assert signed(page) == ["walls", "portals", "lights"]
    expect(page.locator("#light-range")).to_have_value("20")

    # mid-gesture it steps aside, and it comes back
    page.keyboard.press("w")
    expect(popup).to_be_hidden()
    page.keyboard.press("Escape")
    expect(popup).to_be_visible()
    page.mouse.move(*spot)
    page.mouse.down()
    page.mouse.move(spot[0] + 20, spot[1], steps=4)
    expect(popup).to_be_hidden()
    page.mouse.up()
    expect(popup).to_be_visible()

    # it follows pan and zoom
    before = popup.bounding_box()
    assert before is not None
    start = at(1, 6)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + 60, start[1], steps=4)
    page.mouse.up()
    panned = popup.bounding_box()
    assert panned is not None and abs(panned["x"] - before["x"] - 60) < 2
    page.mouse.wheel(0, -300)
    page.wait_for_function(
        "(x) => document.getElementById('popup').getBoundingClientRect().x !== x",
        arg=panned["x"],
    )

    page.keyboard.press("Escape")
    expect(popup).to_be_hidden()
    expect(canvas).to_have_attribute("data-selected", "")


def test_light_popup_closes_with_x_and_deletes_the_light(page: Page, server_url: str, tmp_path):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    popup = page.locator("#popup")
    page.mouse.click(*at(5.5, 5.5))
    page.click("#popup-close")
    expect(popup).to_be_hidden()
    expect(page.locator("#canvas")).to_have_attribute("data-selected", "")

    page.mouse.click(*at(5.5, 5.5))
    page.click("#light-delete")
    expect(page.locator("#canvas")).to_have_attribute("data-lights", "1")
    expect(popup).to_be_hidden()
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: delete light")


def test_portal_popup_sits_clear_of_the_ends_and_switches_door_and_window(
    page: Page, server_url: str, tmp_path
):
    at = open_editor_with_every_feature(page, server_url, tmp_path)
    popup = page.locator("#popup")
    page.mouse.click(*at(7, 3.5))
    expect(popup).to_be_visible()
    box = popup.bounding_box()
    assert box is not None and box["x"] > at(7, 3.5)[0] + 10
    expect(page.locator("#portal-host")).to_have_text("on Wall 1")
    expect(page.locator("#portal-width")).to_have_text("1")
    expect(page.locator("#portal-door")).to_have_attribute("aria-pressed", "true")

    sign_off_all(page)
    page.click("#portal-window")
    expect(page.locator("#portal-window")).to_have_attribute("aria-pressed", "true")
    assert signed(page) == ["walls", "lights"]
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: edit portal")
    page.keyboard.press("Escape")
    page.wait_for_function(f"({COUNT_COLOR})({[176, 0, 255]}) > 0")
    page.mouse.click(*at(2.5, 3))
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    expect(page.locator("#portal-door")).to_have_attribute("aria-pressed", "true")
    page.click("#portal-delete")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    expect(popup).to_be_hidden()


def walls_of(parsed: dict) -> list[list[tuple[float, float]]]:
    return sorted([(p["x"], p["y"]) for p in line] for line in parsed["line_of_sight"])


WHOLE = [[(1, 1), (7, 1), (7, 7)]]


def place_portal(page: Page, a, b, *, alt_first=False, alt_second=False):
    """Two clicks with the portal tool; Alt on a click lets go of the wall."""
    page.keyboard.press("p")
    for point, alt in ((a, alt_first), (b, alt_second)):
        if alt:
            page.keyboard.down("Alt")
        page.mouse.click(*point)
        if alt:
            page.keyboard.up("Alt")


def undo_edit(page: Page, label: str):
    """Undoes back past any sign-offs, then the edit with this label."""
    undo = page.locator("#undo")
    while undo.get_attribute("title") != f"Undo: {label}":
        page.keyboard.press("Control+Z")
    page.keyboard.press("Control+Z")


def drag(page: Page, start, end, *, alt=False):
    page.mouse.move(*start)
    if alt:
        page.keyboard.down("Alt")
    page.mouse.down()
    page.mouse.move(*end, steps=5)
    page.mouse.up()
    if alt:
        page.keyboard.up("Alt")


def test_two_clicks_on_a_wall_place_a_portal_that_cuts_it_and_undo_heals(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    sign_off_all(page)
    # the second end is well off the wall but slides along the same wall
    place_portal(page, at(3, 1), at(5, 2.5))
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    expect(page.locator("#portal-host")).to_have_text("on Wall 1")
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: add portal")
    assert signed(page) == ["lights"]
    parsed = download_uvtt(page)
    assert walls_of(parsed) == [[(1, 1), (3, 1)], [(5, 1), (7, 1), (7, 7)]]
    assert parsed["portals"][0]["bounds"] == [{"x": 3, "y": 1}, {"x": 5, "y": 1}]
    assert parsed["portals"][0]["freestanding"] is False

    undo_edit(page, "add portal")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "0")
    assert walls_of(download_uvtt(page)) == WHOLE


def test_alt_on_a_click_lets_go_of_the_wall_so_the_portal_is_freestanding(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 1), at(4, 3), alt_first=True)
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    parsed = download_uvtt(page)
    assert walls_of(parsed) == WHOLE
    assert parsed["portals"][0]["bounds"] == [{"x": 3, "y": 1}, {"x": 4, "y": 3}]
    assert parsed["portals"][0]["freestanding"] is True

    page.keyboard.press("Delete")
    place_portal(page, at(3, 1), at(5, 3), alt_second=True)
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    assert walls_of(download_uvtt(page)) == WHOLE


def test_deleting_a_portal_heals_the_wall_it_cut(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 1), at(5, 1))
    sign_off_all(page)
    page.click("#portal-delete")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "0")
    assert signed(page) == ["lights"]
    assert walls_of(download_uvtt(page)) == WHOLE
    undo_edit(page, "delete portal")
    expect(page.locator("#canvas")).to_have_attribute("data-portals", "1")
    assert walls_of(download_uvtt(page)) == [[(1, 1), (3, 1)], [(5, 1), (7, 1), (7, 7)]]


def test_dragging_a_portal_end_along_its_wall_recuts_it(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 1), at(5, 1))
    page.keyboard.press("Escape")
    sign_off_all(page)
    page.mouse.click(*at(4, 1))
    # the end follows the wall even when the cursor leaves it
    drag(page, at(5, 1), at(6, 1.5))
    expect(page.locator("#undo")).to_have_attribute("title", "Undo: move portal")
    assert signed(page) == ["lights"]
    assert walls_of(download_uvtt(page)) == [[(1, 1), (3, 1)], [(6, 1), (7, 1), (7, 7)]]
    undo_edit(page, "move portal")
    assert walls_of(download_uvtt(page)) == [[(1, 1), (3, 1)], [(5, 1), (7, 1), (7, 7)]]


def test_dragging_a_glued_portal_end_snaps_every_open_wall_end_and_undo_restores_them(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(
        page,
        server_url,
        tmp_path,
        structural=[{"points": [[3, 4], [1, 3]], "source": "detector"}],
        outlines=[{"points": [[6, 6], [3.01, 4]], "source": "detector"}],
    )
    place_portal(page, at(2, 2), at(3, 4))
    before = download_uvtt(page)

    # The square outline also starts at (3, 4), but a closed line has no ends.
    drag(page, at(3, 4), at(4.08, 5.06))
    assert signed(page) == ["lights"]
    page.click("#undo")
    assert signed(page) == ["walls", "portals", "lights"]
    restored = download_uvtt(page)
    for key in ("portals", "line_of_sight", "objects_line_of_sight"):
        assert restored[key] == before[key]

    page.click("#redo")
    moved = download_uvtt(page)
    assert moved["portals"][0]["bounds"] == [{"x": 2, "y": 2}, {"x": 4, "y": 5}]
    assert walls_of(moved) == [[(4, 5), (1, 3)]]
    assert moved["objects_line_of_sight"] == [
        before["objects_line_of_sight"][0],
        [{"x": 6, "y": 6}, {"x": 4, "y": 5}],
    ]


def test_a_glued_drag_carries_other_portals_and_their_wall_cuts_in_one_undo(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(1, 1), at(2, 3), alt_second=True)
    place_portal(page, at(3, 1), at(5, 1))
    before = download_uvtt(page)
    drag(page, at(1, 1), at(1, 2))
    assert signed(page) == ["lights"]
    page.click("#undo")
    assert download_uvtt(page) == before
    page.click("#redo")
    moved = download_uvtt(page)
    dragged, rider = moved["portals"]
    assert dragged["bounds"] == [{"x": 1, "y": 2}, {"x": 2, "y": 3}]
    assert rider["freestanding"] is False
    start, end = [(p["x"], p["y"]) for p in rider["bounds"]]
    assert walls_of(moved) == [[(1, 2), start], [end, (7, 1), (7, 7)]]


def test_alt_dragging_a_glued_portal_end_leaves_the_wall_in_place(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(1, 1), at(2, 3), alt_second=True)
    sign_off_all(page)
    drag(page, at(1, 1), at(2, 2), alt=True)
    assert signed(page) == ["walls", "lights"]
    parsed = download_uvtt(page)
    assert walls_of(parsed) == WHOLE
    assert parsed["portals"][0]["bounds"] == [{"x": 2, "y": 2}, {"x": 2, "y": 3}]


def test_alt_during_a_glued_drag_leaves_the_wall_where_the_gm_let_go(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(1, 1), at(2, 3), alt_second=True)
    sign_off_all(page)
    page.mouse.move(*at(1, 1))
    page.mouse.down()
    page.mouse.move(*at(2, 2))
    page.mouse.move(*at(2.06, 2.08))  # a fine adjustment, not a snap to the moving wall itself
    page.keyboard.down("Alt")
    page.mouse.move(*at(3, 2))
    page.mouse.up()
    page.keyboard.up("Alt")
    assert signed(page) == ["lights"]
    parsed = download_uvtt(page)
    assert walls_of(parsed) == [[(2.06, 2.08), (7, 1), (7, 7)]]
    assert parsed["portals"][0]["bounds"] == [{"x": 3, "y": 2}, {"x": 2, "y": 3}]


def test_glued_drag_past_the_opposite_wall_end_does_not_pick_it_up(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(1, 1), at(3, 1))
    page.mouse.move(*at(1, 1))
    page.mouse.down()
    page.mouse.move(*at(7, 7))
    page.mouse.move(*at(5, 6))
    page.mouse.up()
    parsed = download_uvtt(page)
    assert walls_of(parsed) == [[(5, 6), (7, 1), (7, 7)]]
    assert parsed["portals"][0]["bounds"] == [{"x": 5, "y": 6}, {"x": 3, "y": 1}]


def test_alt_dragging_an_end_off_the_wall_frees_the_portal_and_dragging_back_attaches(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 1), at(5, 1))
    page.keyboard.press("Escape")
    page.mouse.click(*at(4, 1))
    drag(page, at(5, 1), at(5, 3), alt=True)
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    parsed = download_uvtt(page)
    assert walls_of(parsed) == WHOLE
    assert parsed["portals"][0]["bounds"] == [{"x": 3, "y": 1}, {"x": 5, "y": 3}]
    assert parsed["portals"][0]["freestanding"] is True

    drag(page, at(5, 3), at(6, 1))
    expect(page.locator("#portal-host")).to_have_text("on Wall 1")
    parsed = download_uvtt(page)
    assert walls_of(parsed) == [[(1, 1), (3, 1)], [(6, 1), (7, 1), (7, 7)]]
    assert parsed["portals"][0]["freestanding"] is False

    undo_edit(page, "move portal")
    undo_edit(page, "move portal")
    assert walls_of(download_uvtt(page)) == [[(1, 1), (3, 1)], [(5, 1), (7, 1), (7, 7)]]


def test_export_keeps_detected_jambs_attached_at_subpixel_offsets(page: Page, server_url, tmp_path):
    image = Image.new("RGB", (480, 480), (25, 25, 25))
    draw = ImageDraw.Draw(image)
    for top in (40, 280):
        draw.rectangle((40, top, 439, top + 159), fill=(200, 165, 135))
    draw.rectangle((200, 200, 239, 279), fill=(200, 165, 135))
    for y in (220, 260):
        draw.rectangle((200, y - 6, 239, y + 5), fill=(55, 45, 35))
        draw.rectangle((204, y - 4, 235, y + 3), fill=(150, 105, 90))
    path = tmp_path / "jambs.png"
    image.save(path)
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.fill("#ppg", "40")
    page.click("#confirm")
    result = download_uvtt(page)
    assert len(result["portals"]) == 2
    ends = [p for line in result["line_of_sight"] for p in (line[0], line[-1])]
    for portal in result["portals"]:
        assert all(p in ends for p in portal["bounds"])


def test_dragging_a_detected_doorway_moves_its_wall_end(page: Page, server_url: str, tmp_path):
    image = Image.new("RGB", (400, 400))
    draw = ImageDraw.Draw(image)
    for x in range(400):
        draw.line((x, 0, x, 399), fill=(170 + x // 12, 150 + x // 15, 110))
    for top, bottom in [(20, 150), (200, 350)]:
        draw.rectangle((145, top, 155, bottom), fill=(40, 30, 30))
    path = tmp_path / "doorway.png"
    image.save(path)
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.get_by_label("Other").fill("50")
    page.get_by_role("button", name="Confirm grid").click()
    expect(page.get_by_role("button", name="Wall 1", exact=True)).to_be_visible()
    before = download_uvtt(page)
    assert walls_of(before) == [[(3, 0.5), (3, 3)], [(3, 4), (3, 7)]]

    at = image_to_page(page)
    drag(page, at(150, 150), at(100, 150))
    assert signed(page) == ["lights"]
    moved = download_uvtt(page)
    assert moved["portals"][0]["bounds"] == [{"x": 2, "y": 3}, {"x": 3, "y": 4}]
    assert walls_of(moved) == [[(3, 0.5), (2, 3)], [(3, 4), (3, 7)]]
    undo_edit(page, "move portal")
    assert download_uvtt(page) == before

    # Once healed, this is the middle of a wall, not an end for a new portal to drag.
    page.mouse.click(*at(150, 175))
    page.click("#portal-delete")
    page.get_by_role("button", name="Draw portal (P)").click()
    page.mouse.click(*at(150, 150))
    page.mouse.click(*at(150, 270))
    expect(page.locator("#portal-host")).to_have_text("on Wall 1")
    drag(page, at(150, 150), at(100, 125))
    slid = download_uvtt(page)
    assert slid["portals"][0]["bounds"][0] == {"x": 3, "y": 2.5}
    assert slid["portals"][0]["freestanding"] is False


def test_a_detected_door_in_a_wall_slides_on_it_and_deleting_it_heals_the_wall(
    page: Page, server_url: str, tmp_path
):
    image = Image.new("RGB", (400, 400), (25, 25, 30))
    draw = ImageDraw.Draw(image)
    draw.rectangle((80, 80, 320, 320), fill=(200, 180, 140))
    draw.rectangle((160, 76, 200, 84), fill=(150, 90, 40))
    path = tmp_path / "room.png"
    image.save(path)
    page.goto(server_url)
    page.set_input_files("#file", str(path))
    page.get_by_label("Other").fill("40")
    page.get_by_role("button", name="Confirm grid").click()
    expect(page.get_by_role("button", name="Wall 1", exact=True)).to_be_visible()
    at = image_to_page(page)
    drag(page, at(202, 76), at(240, 120))
    expect(page.locator("#portal-host")).to_have_text("on Wall 1")
    moved = download_uvtt(page)
    start, end = moved["portals"][0]["bounds"]
    assert end == {"x": pytest.approx(6, abs=0.05), "y": pytest.approx(1.91, abs=0.03)}
    # One cut in a closed room leaves one continuous wall around the other three sides.
    (perimeter,) = walls_of(moved)
    assert perimeter[-1] == pytest.approx((start["x"], start["y"]), abs=0.01)
    assert perimeter[0] == pytest.approx((end["x"], end["y"]), abs=0.01)
    assert {(2, 2), (8, 2), (8, 8), (2, 8)} <= {(round(x), round(y)) for x, y in perimeter}
    page.click("#portal-delete")
    (healed,) = walls_of(download_uvtt(page))
    assert healed[0] == pytest.approx(healed[-1])


def test_inventory_lists_every_feature_and_follows_edits_and_undo(
    page: Page, server_url: str, tmp_path
):
    open_editor_with_every_feature(page, server_url, tmp_path)
    group = lambda name: page.locator(f'#inventory .group[data-group="{name}"] > .items li')  # noqa: E731
    expect(group("structural")).to_have_count(1)
    expect(group("outlines")).to_have_count(2)
    expect(group("portals")).to_have_count(2)
    expect(group("lights")).to_have_count(2)

    group("lights").first.click()
    expect(group("lights").first).to_have_class("selected")
    page.keyboard.press("Delete")
    expect(group("lights")).to_have_count(1)
    page.click("#undo")
    expect(group("lights")).to_have_count(2)

    page.click('#inventory .group[data-group="lights"] > header .collapse')
    expect(group("lights").first).to_be_hidden()


def test_clicking_an_inventory_item_selects_it_and_pans_it_into_view(
    page: Page, server_url: str, tmp_path
):
    open_editor_with_every_feature(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    box = canvas.bounding_box()
    assert box is not None
    page.locator('#inventory .group[data-group="lights"] li').first.click()
    expect(canvas).to_have_attribute("data-selected", "light")

    page.mouse.move(box["x"] + box["width"] - 5, box["y"] + box["height"] - 5)
    for _ in range(8):
        page.mouse.wheel(0, -400)
    expect(page.locator("#popup")).to_be_hidden()

    page.locator('#inventory .group[data-group="lights"] li').nth(1).click()
    expect(page.locator("#popup")).to_be_visible()
    expect(page.locator('#inventory .group[data-group="lights"] li').nth(1)).to_have_class(
        "selected"
    )


def test_each_inventory_group_hides_and_shows_its_features(page: Page, server_url: str, tmp_path):
    open_editor_with_every_feature(page, server_url, tmp_path)
    page.uncheck("#show-lights")
    page.uncheck("#show-portals")
    page.wait_for_function(f"({COUNT_COLOR})({DOOR}) === 0")
    page.uncheck("#show-walls")
    page.wait_for_function(
        f"({COUNT_COLOR})({STRUCTURAL}) === 0 && ({COUNT_COLOR})({OUTLINE}) === 0"
    )
    page.check("#show-lights")
    page.wait_for_function(f"({COUNT_COLOR})({LIGHT}) > 0")
    page.uncheck("#show-lights")
    page.check("#show-walls")
    page.wait_for_function(f"({COUNT_COLOR})({STRUCTURAL}) > 0 && ({COUNT_COLOR})({OUTLINE}) > 0")
    page.uncheck("#show-outlines")
    page.wait_for_function(f"({COUNT_COLOR})({OUTLINE}) === 0")
    assert page.evaluate(COUNT_COLOR, STRUCTURAL) > 0


def test_hovering_an_inventory_item_highlights_it_on_the_canvas(
    page: Page, server_url: str, tmp_path
):
    open_editor_with_every_feature(page, server_url, tmp_path)
    highlight = [255, 255, 255]
    assert page.evaluate(COUNT_COLOR, highlight) == 0
    page.locator('#inventory .group[data-group="portals"] li').first.hover()
    page.wait_for_function(f"({COUNT_COLOR})({highlight}) > 0")
    page.mouse.move(600, 600)
    page.wait_for_function(f"({COUNT_COLOR})({highlight}) === 0")


def test_sign_off_lives_in_the_group_headers_and_gates_export(
    page: Page, server_url: str, tmp_path
):
    open_editor_with_every_feature(page, server_url, tmp_path)
    for category in ("walls", "portals", "lights"):
        assert (
            page.locator(
                f'#inventory .group[data-group="{category}"] > header #signoff-{category}'
            ).count()
            == 1
        )
    expect(page.locator("#export")).to_be_disabled()
    page.click("#signoff-walls")
    page.click("#signoff-portals")
    expect(page.locator("#export")).to_be_disabled()
    page.click("#signoff-lights")
    expect(page.locator("#export")).to_be_enabled()
    page.click("#signoff-lights")
    expect(page.locator("#export")).to_be_disabled()


SNAP_RING = [255, 238, 0]
RUBBER_BAND = [255, 160, 255]


def count_color(page: Page, color) -> int:
    return page.evaluate(COUNT_COLOR, color)


def drawn_walls(page: Page):
    return saved_walls(page)["structural"]


def test_a_new_point_snaps_to_a_wall_point_and_the_target_is_highlighted(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.keyboard.press("w")
    x, y = at(7, 1)
    page.mouse.move(x + 4, y + 3)
    expect(canvas).to_have_attribute("data-snap", "point")
    assert count_color(page, SNAP_RING) > 0
    page.mouse.click(x + 4, y + 3)
    page.mouse.dblclick(*at(5, 3))
    assert drawn_walls(page)[-1] == [(7, 1), (5, 3)]

    page.keyboard.press("w")
    page.mouse.move(*at(2, 6))
    expect(canvas).to_have_attribute("data-snap", "")


def test_a_new_point_snaps_onto_a_section_when_no_point_is_in_range(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.keyboard.press("w")
    x, y = at(4, 1)
    page.mouse.move(x, y + 5)
    expect(canvas).to_have_attribute("data-snap", "section")
    page.mouse.click(x, y + 5)
    page.mouse.dblclick(*at(4, 3))
    assert drawn_walls(page)[-1] == [(4, 1), (4, 3)]
    # a point wins over a section where both are in range
    page.keyboard.press("w")
    page.mouse.move(*at(7, 1.1))
    expect(canvas).to_have_attribute("data-snap", "point")


def test_alt_and_the_toolbar_toggle_bypass_snapping(page: Page, server_url: str, tmp_path):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    expect(page.locator("#snap-toggle")).to_be_checked()
    page.keyboard.press("w")
    x, y = at(7, 1)
    page.mouse.move(x + 4, y + 3)
    expect(canvas).to_have_attribute("data-snap", "point")
    page.keyboard.down("Alt")
    expect(canvas).to_have_attribute("data-snap", "")
    assert count_color(page, SNAP_RING) == 0
    page.mouse.click(x + 4, y + 3)
    page.keyboard.up("Alt")
    expect(canvas).to_have_attribute("data-snap", "point")
    page.keyboard.press("Escape")

    page.uncheck("#snap-toggle")
    expect(canvas).to_have_attribute("data-snap", "")
    page.keyboard.press("w")
    page.mouse.click(x + 4, y + 3)
    page.mouse.dblclick(*at(5, 3))
    first_points = [wall[0] for wall in drawn_walls(page)[-2:]]
    assert all(point != (7, 1) for point in first_points)


def test_a_dragged_point_snaps_to_other_walls_but_never_onto_its_own_line(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    canvas = page.locator("#canvas")
    page.mouse.click(*at(4, 1))
    page.mouse.click(*at(7, 7))
    x, y = at(7, 7)
    page.mouse.move(x, y)
    page.mouse.down()
    sx, sy = at(7, 3.5)
    page.mouse.move(sx + 4, sy, steps=4)
    expect(canvas).to_have_attribute("data-snap", "")
    ox, oy = at(4, 4)
    page.mouse.move(ox + 4, oy + 3, steps=4)
    expect(canvas).to_have_attribute("data-snap", "point")
    page.mouse.up()
    assert drawn_walls(page)[0][-1] == (4, 4)
    expect(canvas).to_have_attribute("data-snap", "")


def test_the_draw_tool_shows_a_rubber_band_to_the_cursor_and_a_hint_per_step(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    hint = page.locator("#tool-hint")
    expect(hint).to_contain_text("Click a feature to select it")
    page.keyboard.press("w")
    expect(hint).to_contain_text("Click to start a wall")
    page.mouse.move(*at(2, 5))
    assert count_color(page, RUBBER_BAND) == 0
    page.mouse.click(*at(2, 6))
    expect(hint).to_have_text("Click next point, double-click to finish, Backspace to undo point")
    page.mouse.move(*at(5, 6))
    page.wait_for_function(f"({COUNT_COLOR})({RUBBER_BAND}) > 0")
    page.keyboard.press("Backspace")
    expect(hint).to_contain_text("Click to start a wall")
    page.keyboard.press("p")
    expect(hint).to_contain_text("first end of the portal")
    page.keyboard.press("l")
    expect(hint).to_contain_text("place a light")
    page.keyboard.press("v")
    page.mouse.click(*at(4, 1))
    expect(hint).to_contain_text("Drag a point to move it")


U_SHAPE = [[1, 1], [1, 6], [7, 6], [7, 1]]


def test_a_portal_across_the_open_ends_of_a_wall_is_freestanding_and_cuts_nothing(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(
        page, server_url, tmp_path, structural=[{"points": U_SHAPE, "source": "detector"}]
    )
    place_portal(page, at(1, 1), at(7, 1))
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    parsed = download_uvtt(page)
    assert walls_of(parsed) == [[(1, 1), (1, 6), (7, 6), (7, 1)]]
    assert parsed["portals"][0]["freestanding"] is True


def test_a_portal_across_a_corner_is_freestanding_and_cuts_nothing(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(5, 1), at(7, 3))
    expect(page.locator("#portal-host")).to_have_text("freestanding")
    assert walls_of(download_uvtt(page)) == WHOLE


def test_splitting_a_wall_inside_a_portal_is_refused_and_leaves_the_portal_on_its_wall(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 1), at(5, 1))
    page.keyboard.press("Escape")
    page.mouse.click(*at(6, 1))
    page.click("#tool-split")
    page.mouse.click(*at(4, 1))
    parsed = download_uvtt(page)
    assert walls_of(parsed) == [[(1, 1), (3, 1)], [(5, 1), (7, 1), (7, 7)]]
    assert parsed["portals"][0]["freestanding"] is False


def test_dragging_a_wall_point_carries_the_portals_on_the_wall_with_it(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 1), at(5, 1))
    page.keyboard.press("Escape")
    sign_off_all(page)
    drag(page, at(1, 1), at(1, 2))
    assert signed(page) == ["lights"]
    parsed = download_uvtt(page)
    assert parsed["portals"][0]["freestanding"] is False
    for end in parsed["portals"][0]["bounds"]:
        assert end["y"] == pytest.approx(2 - (end["x"] - 1) / 6, abs=0.02)


def test_drawing_a_wall_through_a_freestanding_portal_withdraws_the_portals_sign_off(
    page: Page, server_url: str, tmp_path
):
    at = open_walls_step(page, server_url, tmp_path)
    place_portal(page, at(3, 3), at(5, 3), alt_first=True)
    page.keyboard.press("Escape")
    sign_off_all(page)
    page.keyboard.press("w")
    page.mouse.click(*at(2, 3))
    page.mouse.dblclick(*at(6, 3))
    assert signed(page) == ["lights"]
    assert download_uvtt(page)["portals"][0]["freestanding"] is False
