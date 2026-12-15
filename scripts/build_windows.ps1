$ErrorActionPreference = 'Stop'
$Script = Join-Path $PSScriptRoot 'build.py'
if ($env:NOVEL_BUILD_PYTHON) {
    & $env:NOVEL_BUILD_PYTHON $Script @args
} else {
    & py -3.12 $Script @args
}
exit $LASTEXITCODE
