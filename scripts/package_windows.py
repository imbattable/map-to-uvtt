"""Run with uv run --locked --no-dev --group package scripts/package_windows.py."""

import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import distributions
from pathlib import Path


def main():
    if not str(sysconfig.get_config_var("SOABI")).endswith("-win_amd64"):
        raise SystemExit("Build with 64-bit Python on Windows x64.")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "scripts/windows.spec",
        ],
        check=True,
    )
    folder = Path("dist/map-to-uvtt")
    notices = folder / "notices"
    notices.mkdir()
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", notices / "Python.txt")
    for dist in distributions():
        for file in dist.files or []:
            if file.name.lower().startswith(("license", "notice", "copying")):
                target = notices / f"{dist.name}-{dist.version}" / file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file.locate(), target)
    shutil.make_archive("dist/map-to-uvtt-windows-x64", "zip", folder.parent, folder.name)


if __name__ == "__main__":
    main()
