$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..
uv run python scripts/check.py @args
exit $LASTEXITCODE
