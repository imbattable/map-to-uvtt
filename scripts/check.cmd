@echo off
rem Runs scripts\check.ps1 whatever the PowerShell execution policy.
pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0check.ps1" %*
