"""Run with uv run --locked --no-dev --group package scripts/package_windows.py."""

import hashlib
import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import distributions, version
from pathlib import Path
from urllib.request import urlopen

NATIVE_NOTICES = {
    "OpenSSL.txt": (
        "https://raw.githubusercontent.com/openssl/openssl/openssl-3.5.9/LICENSE.txt",
        "7d5450cb2d142651b8afa315b5f238efc805dad827d91ba367d8516bc9d49e7a",
    ),
    "libffi.txt": (
        "https://raw.githubusercontent.com/libffi/libffi/v3.4.8/LICENSE",
        "67894089811f93fca47a76f85e017da6f8582d4ba0905963c6e0f1ad6df7a195",
    ),
}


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
    for name, (url, digest) in NATIVE_NOTICES.items():
        with urlopen(url, timeout=30) as response:
            text = response.read()
        if hashlib.sha256(text).hexdigest() != digest:
            raise SystemExit(f"Unexpected licence text from {url}")
        (notices / name).write_bytes(text)
    for dist in distributions():
        for file in dist.files or []:
            if file.name.lower().startswith(("license", "notice", "copying")):
                target = notices / f"{dist.name}-{dist.version}" / file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file.locate(), target)
    archive = folder.parent / f"map-to-uvtt-v{version('map-to-uvtt')}-windows-x64"
    shutil.make_archive(str(archive), "zip", folder.parent, folder.name)


if __name__ == "__main__":
    main()
