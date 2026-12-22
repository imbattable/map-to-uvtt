from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

app = Analysis(
    ["../src/enrich_uvtt/cli.py"],
    datas=collect_data_files("enrich_uvtt") + copy_metadata("enrich-uvtt"),
    hiddenimports=collect_submodules("uvicorn"),
)
modules = PYZ(app.pure)
desktop = EXE(modules, app.scripts, exclude_binaries=True, name="enrich-uvtt", console=False)
cli = EXE(modules, app.scripts, exclude_binaries=True, name="enrich-uvtt-cli", console=True)
COLLECT(desktop, cli, app.binaries, app.datas, name="enrich-uvtt")
