# Remove __pycache__ trees under the repo root.
#   powershell -ExecutionPolicy Bypass -File .\tools\clear_pycache.ps1

$root = Split-Path -Parent $PSScriptRoot
Get-ChildItem -Path $root -Recurse -Directory -Filter __pycache__ |
    Remove-Item -Recurse -Force
Write-Host "Cleared __pycache__ under $root"
