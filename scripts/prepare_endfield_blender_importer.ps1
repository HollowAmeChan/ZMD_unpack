[CmdletBinding()]
param(
    [string]$OutputPath
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$commit = 'ef73b65f048a80a54659a17c3215b7579390509e'
$repository = 'https://github.com/ShiyumeMeguri/RuriRipperImporter.git'
$output = if ($OutputPath) {
    [IO.Path]::GetFullPath($OutputPath)
} else {
    Join-Path $repoRoot 'work\upstream\RuriRipperImporter'
}

if (-not (Test-Path -LiteralPath (Join-Path $output '.git'))) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $output) | Out-Null
    git clone --filter=blob:none --no-checkout $repository $output
    if ($LASTEXITCODE -ne 0) { throw "RuriRipperImporter clone failed with exit code $LASTEXITCODE" }
    git -C $output checkout $commit
    if ($LASTEXITCODE -ne 0) { throw "RuriRipperImporter checkout failed with exit code $LASTEXITCODE" }
}

$actual = (git -C $output rev-parse HEAD).Trim()
if ($actual -ne $commit) {
    throw "RuriRipperImporter commit mismatch. Expected $commit, got $actual"
}
if (-not (Test-Path -LiteralPath (Join-Path $output '__init__.py'))) {
    throw "RuriRipperImporter package is incomplete: $output"
}

Write-Host "Prepared RuriRipperImporter $actual at $output" -ForegroundColor Green
