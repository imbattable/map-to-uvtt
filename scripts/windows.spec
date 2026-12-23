from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

app = Analysis(
    ["../src/map_to_uvtt/cli.py"],
    datas=collect_data_files("map_to_uvtt") + copy_metadata("map-to-uvtt"),
    hiddenimports=collect_submodules("uvicorn"),
)
app.binaries = [
    entry for entry in app.binaries if not Path(entry[0]).match("opencv_videoio_ffmpeg*.dll")
]
modules = PYZ(app.pure)
desktop = EXE(modules, app.scripts, exclude_binaries=True, name="map-to-uvtt", console=False)
cli = EXE(modules, app.scripts, exclude_binaries=True, name="map-to-uvtt-cli", console=True)
COLLECT(desktop, cli, app.binaries, app.datas, name="map-to-uvtt")
