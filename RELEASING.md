# Build and release standalone executables

Use this guide to build native archives, run the release workflow, and publish a tagged version. See the [user installation guide](README.md#standalone-executables) for archive selection, runtime options, and workspace storage.

## Table of contents

1. [Build targets](#build-targets)
2. [Build locally](#build-locally)
3. [Test the release workflow](#test-the-release-workflow)
4. [Tag and release](#tag-and-release)
5. [Split archives](#split-archives)
6. [Diagnose a build failure](#diagnose-a-build-failure)
7. [Related documents](#related-documents)

## Build targets

| Native runner | Archive | Device scope |
| --- | --- | --- |
| GitHub Actions `ubuntu-22.04` | `novel-writers-ai-vX.Y.Z-linux-x64-cpu.tar.gz` | CPU workspace. A separately installed Ollama service may use a GPU. |
| GitHub Actions `windows-latest` | `novel-writers-ai-vX.Y.Z-windows-x64-cpu.zip` | CPU workspace. A separately installed Ollama service may use a GPU. |

The workflow uses Python 3.12.16, Node.js 22.22.1, uv 0.13.12, `uv.lock`, and `package-lock.json`. npm and uv caches avoid repeated package downloads. The build stages a checksum-verified DejaVu Sans font and its license for PDF export. The artifact includes no Ollama executable or model weights.

PyInstaller uses one-directory mode with UPX disabled. Keep the generated executable and `_internal` directory together when archiving or testing. A CPU-only one-file build is possible by passing the binaries and data to `EXE`, setting `exclude_binaries=False`, and removing `COLLECT` in the spec. That variant extracts its libraries at every launch and requires fresh smoke tests.

## Build locally

Build on the operating system you want to target. For a Linux binary intended to run on Ubuntu 22.04, use that distribution in WSL 2 or use the Ubuntu 22.04 build container. A build from a newer distribution may pick up shared libraries that require a newer glibc.

### Linux or WSL 2

1. Install Node.js 22.22.1, npm, uv 0.13.12, and the `binutils` build utilities. Run the following from the repository root.

   ```bash
   uv python install 3.12.16
   NOVEL_BUILD_PYTHON="$(uv python find 3.12.16 --managed-python)" \
     ./scripts/build_linux.sh --variant cpu
   dist/pyinstaller/novel-writers-ai/novel-writers-ai --version
   dist/pyinstaller/novel-writers-ai/novel-writers-ai --selftest --device cpu
   uv run --no-project --managed-python --python 3.12.16 python scripts/package_release.py --split
   ```

2. To build from a different Linux distribution using Docker, build the Ubuntu 22.04 builder and mount the checkout and package caches. The published workflow builds natively on its Ubuntu runner.

   ```bash
   docker build -t novel-writers-pyinstaller-build:jammy \
     -f packaging/pyinstaller/Dockerfile.build packaging/pyinstaller
   mkdir -p "$PWD/build/docker-caches/uv" "$PWD/build/docker-caches/npm"
   docker run --rm --user "$(id -u):$(id -g)" \
     --env HOME=/tmp --env UV_CACHE_DIR=/cache/uv --env npm_config_cache=/cache/npm \
     --volume "$PWD:/src" --volume "$PWD/build/docker-caches:/cache" \
     novel-writers-pyinstaller-build:jammy
   uv run --no-project --managed-python --python 3.12.16 python scripts/package_release.py --split
   ```

### Windows

Install Node.js 22.22.1, npm, and uv 0.13.12 in Windows. Run the following from the repository root in PowerShell.

```powershell
uv python install 3.12.16
$env:NOVEL_BUILD_PYTHON = uv python find 3.12.16 --managed-python
.\scripts\build_windows.ps1 --variant cpu
.\dist\pyinstaller\novel-writers-ai\novel-writers-ai.exe --version
.\dist\pyinstaller\novel-writers-ai\novel-writers-ai.exe --selftest --device cpu
uv run --no-project --managed-python --python 3.12.16 python scripts/package_release.py --split
```

The Windows build includes the project's icon, version information, and a visible console. For a local Windows build without a console, pass `--windowed` to the build wrapper. Startup logs then go to `novel-writers.log` in the workspace directory. Validate that build in a native Windows environment before distributing it.

The wrappers call `scripts/build.py`. It recreates `build/pyinstaller/` and `dist/pyinstaller/`, runs `npm ci` and `npm run build` for the static export, and installs the Python locks in a clean build environment. `--skip-frontend-install` reuses an existing `npm ci` installation. Set `NOVEL_FONT_ARCHIVE` to a previously downloaded `dejavu-fonts-ttf-2.37.zip` to reuse it. The build still verifies its SHA-256. `scripts/package_release.py` runs the smoke test and writes the archive and checksum files under `dist/release/`.

## Test the release workflow

GitHub requires the workflow file on the repository's default branch for manual dispatch. Once it is registered there, dispatch it against a pushed branch that includes your candidate changes. Replace `Arka/development` if you are testing a different ref.

```bash
gh workflow run release.yml --ref Arka/development
gh run list --workflow release.yml --limit 5
gh run watch RUN_ID --exit-status
gh run download RUN_ID --dir release-preview
```

Replace `RUN_ID` with the run ID shown by `gh run list`. A manual dispatch uploads workflow artifacts. It does not publish a release.

## Tag and release

1. Update `project.version` in `pyproject.toml` for a new stable version. If uv reports that the lock has changed, run `uv lock` and review the diff. Commit and review the release changes.
2. Run the manual build on the commit you intend to tag. Check both smoke tests and the downloaded checksums.
3. Tag the reviewed commit and push that tag. Replace `vX.Y.Z` with the release version.

   ```bash
   git tag -a vX.Y.Z -m 'Release vX.Y.Z'
   git push origin vX.Y.Z
   ```

   Tags such as `vX.Y.Z-rc.1`, `vX.Y.Z-beta.1`, and `vX.Y.Z-alpha.1` publish pre-releases. The workflow embeds the tag version in the executables and names. A manual branch build uses the version in `pyproject.toml`.

4. Confirm the release after both matrix jobs pass.

   ```bash
   gh run list --workflow release.yml --limit 5
   gh release view vX.Y.Z
   ```

The release job verifies every asset against the combined `SHA256SUMS.txt`, enforces the asset size limit, and publishes the archives or parts with generated notes. Only the tag publication job has write access to repository contents.

## Split archives

The release workflow splits archives larger than 1,900 MiB. Verify every part against `SHA256SUMS.txt`, keep the parts in the same directory, and join them in filename order. The release notes contain commands with the actual archive names.

On Linux, verify the assets you downloaded and then reassemble, replacing the example name.

```bash
sha256sum --ignore-missing --check SHA256SUMS.txt
archive=novel-writers-ai-vX.Y.Z-linux-x64-cpu.tar.gz
LC_ALL=C cat "$archive".part-* > "$archive"
tar -xzf "$archive"
```

On Windows, compare each part's `Get-FileHash -Algorithm SHA256` with its `SHA256SUMS.txt` entry before joining the parts.

```powershell
$archive = 'novel-writers-ai-vX.Y.Z-windows-x64-cpu.zip'
$output = [IO.File]::Create((Join-Path (Get-Location) $archive))
try {
    Get-ChildItem -File "$archive.part-*" | Sort-Object Name | ForEach-Object {
        $inputStream = $_.OpenRead()
        try { $inputStream.CopyTo($output) } finally { $inputStream.Dispose() }
    }
} finally { $output.Dispose() }
Expand-Archive -LiteralPath $archive
```

## Diagnose a build failure

1. Rerun the native build with `--log-level DEBUG`. Keep the full failure output from the executable's `--selftest` as well as the build log.
2. Inspect `build/pyinstaller/analysis/novel-writers-ai/warn-novel-writers-ai.txt` for imports connected to the failure. Failed GitHub builds upload this file when present. Optional imports may appear in this report even when the application runs.
3. For a missing dynamic import or package data file, add the specific import or data path to `packaging/pyinstaller/novel-writers-ai.spec`. Rebuild and rerun the smoke test on the affected platform.
4. If the binary fails on a clean Linux system, inspect it and its bundled shared libraries with `ldd`. Build on the Ubuntu 22.04 baseline before testing newer distributions.
5. If Windows blocks the archive or executable, compare checksums and review the antivirus or SmartScreen report. Published artifacts are unsigned unless a signing step is added.

## Related documents

- [Standalone installation](README.md#standalone-executables)
- [Docker deployment](DOCKER.md)
- [Design decisions](docs/DECISIONS.md)
