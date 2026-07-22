[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,
    [Parameter(Mandatory = $true)]
    [string]$ReportPath,
    [string[]]$AdditionalBundlePath,
    [string]$ClipRegex = '(?i)yvonne',
    [string]$ClipExcludeRegex
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldAnimationGraph\EndfieldAnimationGraph.csproj'
$packagedTool = Join-Path $repoRoot 'runtime\tools\EndfieldAnimationGraph\EndfieldAnimationGraph.exe'
$nugetConfig = Join-Path $repoRoot 'tools\EndfieldAnimationGraph\NuGet.Config'
$assets = Join-Path $repoRoot 'tools\EndfieldAnimationGraph\obj\project.assets.json'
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
    if ($LASTEXITCODE -ne 0) { throw "Animation graph restore failed with exit code $LASTEXITCODE" }
}

$arguments = @('--input', $input, '--report', $report, '--clip-regex', $ClipRegex)
if ($AdditionalBundlePath) {
    $additional = @($AdditionalBundlePath | ForEach-Object { (Resolve-Path -LiteralPath $_).Path }) -join ';'
    $arguments += @('--additional-input', $additional)
}
if ($ClipExcludeRegex) {
    $arguments += @('--clip-exclude-regex', $ClipExcludeRegex)
}
if (Test-Path -LiteralPath $packagedTool) { & $packagedTool @arguments } else { dotnet run --project $project -c Release --no-restore -- @arguments }
if ($LASTEXITCODE -ne 0) { throw "Animation graph audit failed with exit code $LASTEXITCODE" }
