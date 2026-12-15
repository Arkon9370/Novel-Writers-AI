#!/usr/bin/env python3
"""Smoke-test, archive, and checksum native builds for a GitHub release."""
from argparse import ArgumentParser
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

from build import DIST, NAME, ROOT, release_version


ASSET_LIMIT = 1_900 * 1024**2
BUFFER_SIZE = 8 * 1024**2


def split_archive(archive: Path, limit: int) -> list[Path]:
    parts = []
    remaining = archive.stat().st_size
    with archive.open("rb") as source:
        while remaining:
            part = archive.with_name(f"{archive.name}.part-{len(parts) + 1:04}")
            size = min(remaining, limit)
            with part.open("wb") as destination:
                pending = size
                while pending:
                    chunk = source.read(min(BUFFER_SIZE, pending))
                    if not chunk:
                        raise OSError("Archive ended before the final part was written.")
                    destination.write(chunk)
                    pending -= len(chunk)
            parts.append(part)
            remaining -= size
    archive.unlink()
    return parts


def hash_file(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def reassembly_notes(name: str, windows: bool) -> str:
    if windows:
        return f"""### Reassemble `{name}` on Windows

Verify the parts first, then run the following in PowerShell.

```powershell
$archive = '{name}'
$output = [IO.File]::Create((Join-Path (Get-Location) $archive))
try {{
    Get-ChildItem -File "$archive.part-*" | Sort-Object Name | ForEach-Object {{
        $inputStream = $_.OpenRead()
        try {{ $inputStream.CopyTo($output) }} finally {{ $inputStream.Dispose() }}
    }}
}} finally {{ $output.Dispose() }}
Expand-Archive -LiteralPath $archive
```
"""
    return f"""### Reassemble `{name}` on Linux

Verify the parts first, then run the following in Bash.

```bash
LC_ALL=C cat {name}.part-* > {name}
tar -xzf {name}
```
"""


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Release tag embedded during the build")
    parser.add_argument("--split", action="store_true", help="Split oversized archives for GitHub Releases")
    args = parser.parse_args()
    version = release_version(args.tag)
    windows = os.name == "nt"
    platform_name = "windows" if windows else "linux"
    artifact = f"{NAME}-v{version}-{platform_name}-x64-cpu"
    folder = DIST / NAME
    executable = folder / (f"{NAME}.exe" if windows else NAME)
    reported = subprocess.check_output([executable, "--version"], text=True, timeout=30).strip()
    if reported != version:
        raise SystemExit(f"Expected executable version {version}, got {reported!r}.")
    print(f"Built version {reported}", flush=True)
    subprocess.run([executable, "--selftest", "--device", "cpu"], check=True, timeout=180)

    output = ROOT / "dist" / "release" / artifact
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    archive = Path(shutil.make_archive(str(output / artifact), "zip" if windows else "gztar", DIST, NAME))
    size = archive.stat().st_size
    print(f"{archive.name}: {size:,} bytes ({size / 1024**2:.1f} MiB)")
    if size > ASSET_LIMIT:
        if not args.split:
            raise SystemExit("Archive exceeds the 1,900 MiB asset threshold. Rerun with --split.")
        assets = split_archive(archive, ASSET_LIMIT)
        (output / f"{artifact}.notes.md").write_text(reassembly_notes(archive.name, windows), encoding="utf-8")
    else:
        assets = [archive]
    (output / f"{artifact}.sha256").write_text(
        "".join(f"{hash_file(asset)}  {asset.name}\n" for asset in assets), encoding="ascii", newline="\n",
    )
    if github_output := os.environ.get("GITHUB_OUTPUT"):
        with Path(github_output).open("a", encoding="utf-8") as handle:
            handle.write(f"artifact={artifact}\n")


if __name__ == "__main__":
    main()
