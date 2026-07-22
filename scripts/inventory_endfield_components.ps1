[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,
    [Parameter(Mandatory = $true)]
    [string]$ReportPath,
    [string]$HostRegex = '(?i)(?:^MC_|Magica Capsule Collider)'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldComponentInventory\EndfieldComponentInventory.csproj'
$packagedTool = Join-Path $repoRoot 'runtime\tools\EndfieldComponentInventory\EndfieldComponentInventory.exe'
$nugetConfig = Join-Path $repoRoot 'tools\EndfieldComponentInventory\NuGet.Config'
$assets = Join-Path $repoRoot 'tools\EndfieldComponentInventory\obj\project.assets.json'
$dotnetAppData = Join-Path $repoRoot 'work\dotnet-appdata'
New-Item -ItemType Directory -Force -Path $dotnetAppData | Out-Null
$env:APPDATA = $dotnetAppData
$input = (Resolve-Path -LiteralPath $BundlePath).Path
$report = if ([IO.Path]::IsPathRooted($ReportPath)) {
    [IO.Path]::GetFullPath($ReportPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
}
if (-not (Test-Path -LiteralPath $packagedTool) -and -not (Test-Path -LiteralPath $assets)) {
    dotnet restore $project --configfile $nugetConfig
    if ($LASTEXITCODE -ne 0) { throw "Component inventory restore failed with exit code $LASTEXITCODE" }
}

if (Test-Path -LiteralPath $packagedTool) {
    & $packagedTool --input $input --report $report --host-regex $HostRegex
} else {
    dotnet run --project $project -c Release --no-restore -- --input $input --report $report --host-regex $HostRegex
}
if ($LASTEXITCODE -ne 0) { throw "Component inventory failed with exit code $LASTEXITCODE" }
