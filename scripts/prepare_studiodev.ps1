[CmdletBinding()]
param(
    [string]$ArchivePath,
    [string]$ExtractRoot,
    [switch]$SkipHashCheck
)

$ErrorActionPreference = 'Stop'
$expectedSha256 = '41CCAD22117A9B0FC7965C2368E2922ACA28CDA037A3AE429E9BB4A4C0626471'
if (-not $ArchivePath) {
    $ArchivePath = Join-Path $PSScriptRoot '..\StudioDev-main.zip'
    if (-not (Test-Path -LiteralPath $ArchivePath)) {
        $ArchivePath = Join-Path $PSScriptRoot '..\work\upstream\StudioDev-main.zip'
    }
}
if (-not $ExtractRoot) { $ExtractRoot = Join-Path $PSScriptRoot '..\work\upstream\StudioDev' }
$archive = (Resolve-Path -LiteralPath $ArchivePath).Path

if (-not $SkipHashCheck) {
    $actual = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
    if ($actual -ne $expectedSha256) {
        throw "StudioDev archive hash mismatch. Expected $expectedSha256, got $actual"
    }
}

New-Item -ItemType Directory -Force -Path $ExtractRoot | Out-Null
Expand-Archive -LiteralPath $archive -DestinationPath $ExtractRoot -Force
$source = Join-Path $ExtractRoot 'StudioDev-main'
$project = Join-Path $source 'AssetStudio.CLI\AssetStudio.CLI.csproj'
if (-not (Test-Path -LiteralPath $project)) {
    throw "StudioDev CLI project not found after extraction: $project"
}

dotnet build $project -c Release -f net8.0-windows
if ($LASTEXITCODE -ne 0) { throw "StudioDev build failed with exit code $LASTEXITCODE" }

$cli = Join-Path $source 'AssetStudio.GUI\bin\Release\net8.0-windows\AssetStudio.CLI.exe'
if (-not (Test-Path -LiteralPath $cli)) {
    throw "StudioDev CLI was not produced: $cli"
}
Get-Item -LiteralPath $cli
