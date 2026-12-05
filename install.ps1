#Requires -Version 5.1
[CmdletBinding()]
param([string]$Spec = "git+https://github.com/Validity012/FreeHand@windows-native")

$ErrorActionPreference = "Stop"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv (https://docs.astral.sh/uv/)..."
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    $env:Path = "$HOME\.local\bin;$env:Path"
}
uv tool install --upgrade --python 3.12 $Spec
if ($LASTEXITCODE -ne 0) { throw "uv tool install failed with exit code $LASTEXITCODE" }
$bin = (uv tool dir --bin)
if ($env:Path -notlike "*$bin*") {
    Write-Host "Add this to PATH for new terminals: $bin"
}
Write-Host "Next: freehand login   # or: freehand login openai | anthropic"
