[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath,
    [Parameter(Mandatory = $true)]
    [string]$ReportPath,
    [string]$ClipRegex = '(?i)yvonne'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldRootMotionAudit\EndfieldRootMotionAudit.csproj'
$nugetConfig = Join-Path $repoRoot 'tools\EndfieldRootMotionAudit\NuGet.Config'
$assets = Join-Path $repoRoot 'tools\EndfieldRootMotionAudit\obj\project.assets.json'
$dotnetAppData = Join-Path $repoRoot 'work\dotnet-appdata'
New-Item -ItemType Directory -Force -Path $dotnetAppData | Out-Null
$env:APPDATA = $dotnetAppData
$input = (Resolve-Path -LiteralPath $BundlePath).Path
$output = [IO.Path]::GetFullPath((Join-Path (Get-Location) $OutputPath))
$report = [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
if (-not (Test-Path -LiteralPath $assets)) {
    dotnet restore $project --configfile $nugetConfig
    if ($LASTEXITCODE -ne 0) { throw "Root motion audit restore failed with exit code $LASTEXITCODE" }
}

dotnet run --project $project -c Release --no-restore -- `
    --input $input `
    --output $output `
    --report $report `
    --clip-regex $ClipRegex
if ($LASTEXITCODE -ne 0) { throw "Root motion audit failed with exit code $LASTEXITCODE" }
