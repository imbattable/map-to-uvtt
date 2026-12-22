$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..
uv run python -m scripts.benchmark @args
exit $LASTEXITCODE
