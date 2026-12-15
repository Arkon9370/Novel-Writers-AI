#!/usr/bin/env python3
"""Build a native one-directory release using the locked application dependencies."""
from argparse import ArgumentParser
import hashlib
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tomllib
from urllib.request import urlretrieve
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / "packaging" / "pyinstaller"
FRONTEND = ROOT / "apps" / "frontend"
BUILD = ROOT / "build" / "pyinstaller"
DIST = ROOT / "dist" / "pyinstaller"
NAME = "novel-writers-ai"
FONT_URL = "https://github.com/dejavu-fonts/dejavu-fonts/releases/download/version_2_37/dejavu-fonts-ttf-2.37.zip"
FONT_SHA256 = "7576310b219e04159d35ff61dd4a4ec4cdba4f35c00e002a136f00e96a908b0a"
VERSION_PATTERN = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-(?:alpha|beta|rc)[0-9A-Za-z.-]*)?")


def release_version(tag: str | None = None) -> str:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if tag and not tag.startswith("v"):
        raise ValueError("A release tag must start with v.")
    version = tag[1:] if tag else project["version"]
    match = VERSION_PATTERN.fullmatch(version)
    if not match or any(int(part) > 65535 for part in match.groups()[:3]):
        raise ValueError("Use vMAJOR.MINOR.PATCH with an optional -alpha, -beta or -rc suffix (each version component <= 65535).")
    return version


def run(args, **kwargs) -> None:
    print("+", *(str(arg) for arg in args), flush=True)
    subprocess.run(args, check=True, cwd=ROOT, **kwargs)


def stage_font() -> None:
    # Redistribute only the font and its license from the pinned upstream archive.
    fonts = BUILD / "fonts"
    fonts.mkdir()
    archive = BUILD / "dejavu.zip"
    if existing := os.environ.get("NOVEL_FONT_ARCHIVE"):
        archive = Path(existing).expanduser().resolve()
    else:
        print("Downloading DejaVu Sans 2.37 for PDF export", flush=True)
        urlretrieve(FONT_URL, archive)
    with archive.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != FONT_SHA256:
            raise ValueError("DejaVu font archive checksum mismatch.")
    with ZipFile(archive) as bundle:
        for name in ("ttf/DejaVuSans.ttf", "LICENSE"):
            (fonts / Path(name).name).write_bytes(bundle.read(f"dejavu-fonts-ttf-2.37/{name}"))


def stage_version(version: str) -> None:
    (BUILD / "release-version.txt").write_text(version + "\n", encoding="utf-8")
    if os.name == "nt":
        numbers = tuple(map(int, version.partition("-")[0].split("."))) + (0,)
        (BUILD / "windows-version.txt").write_text(f'''VSVersionInfo(
    ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0,
                      OS=0x40004, fileType=1, subtype=0, date=(0, 0)),
    kids=[StringFileInfo([StringTable('040904B0', [
        StringStruct('FileDescription', 'Novel Writers AI'),
        StringStruct('FileVersion', {version!r}),
        StringStruct('OriginalFilename', '{NAME}.exe'),
        StringStruct('ProductName', 'Novel Writers AI'),
        StringStruct('ProductVersion', {version!r}),
    ])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])],
)
''', encoding="utf-8")


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=["cpu"], default="cpu", help="CPU workspace with optional external Ollama")
    parser.add_argument("--tag", help="Release tag to embed in the build")
    parser.add_argument("--skip-frontend-install", action="store_true", help="Reuse an existing npm ci installation")
    parser.add_argument("--windowed", action="store_true", help="Windows only. Hide the console and log to the workspace")
    parser.add_argument("--log-level", default="INFO", help="PyInstaller log level")
    args = parser.parse_args()
    if sys.platform not in {"linux", "win32"} or platform.machine().lower() not in {"amd64", "x86_64"}:
        parser.error("Executable builds require a native Windows or Linux x64 environment.")
    if args.windowed and os.name != "nt":
        parser.error("--windowed is only supported on Windows.")
    if sys.version_info[:2] != (3, 12):
        parser.error("Start the build script with Python 3.12.")
    try:
        version = release_version(args.tag)
    except ValueError as exc:
        parser.error(str(exc))
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    uv = shutil.which("uv")
    if not npm or not uv:
        parser.error("This build requires Node.js with npm and uv on PATH.")

    for directory in (BUILD, DIST):
        if directory.exists():
            shutil.rmtree(directory)
    BUILD.mkdir(parents=True)
    stage_version(version)
    stage_font()
    env = {**os.environ, "NOVEL_STATIC_EXPORT": "1", "NEXT_TELEMETRY_DISABLED": "1",
           "UV_PROJECT_ENVIRONMENT": str(BUILD / "venv"), "NOVEL_WINDOWED_BUILD": str(int(args.windowed))}
    if not args.skip_frontend_install:
        run([npm, "--prefix", FRONTEND, "ci"], env=env)
    # Clear the prior export so a normal Next.js build can never supply stale assets.
    existing_export = FRONTEND / "out"
    if existing_export.exists():
        shutil.rmtree(existing_export)
    run([npm, "--prefix", FRONTEND, "run", "build"], env=env)
    run([uv, "sync", "--locked", "--no-dev", "--no-install-project", "--python", sys.executable], env=env)
    python = BUILD / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run([uv, "pip", "install", "--python", python, "--no-deps", "-r", PACKAGING / "requirements.txt"], env=env)
    run([uv, "pip", "check", "--python", python], env=env)
    # Next may export dotfiles from public/. Only explicit, public assets are shipped.
    if not (existing_export / "index.html").is_file():
        raise FileNotFoundError("The Next.js static export is missing index.html.")
    if any(path.name.startswith(".") or path.is_symlink() for path in existing_export.rglob("*")):
        raise ValueError("The frontend export contains a hidden file or symlink.")
    run([python, "-m", "PyInstaller", "--noconfirm", "--log-level", args.log_level, "--distpath", DIST,
         "--workpath", BUILD / "analysis", PACKAGING / f"{NAME}.spec"], env=env)
    executable = DIST / NAME / (f"{NAME}.exe" if os.name == "nt" else NAME)
    if not os.access(executable, os.X_OK):
        raise FileNotFoundError(f"PyInstaller did not produce an executable at {executable}")
    print(executable)


if __name__ == "__main__":
    main()
