[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath,
    [Parameter(Mandatory = $true)]
    [string]$ReportPath,
    [string[]]$AdditionalBundlePath,
    [string]$ClipRegex = '(?i)yvonne',
    [string]$ClipExcludeRegex
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldRootMotionAudit\EndfieldRootMotionAudit.csproj'
$packagedTool = Join-Path $repoRoot 'runtime\tools\EndfieldRootMotionAudit\EndfieldRootMotionAudit.exe'
$nugetConfig = Join-Path $repoRoot 'tools\EndfieldRootMotionAudit\NuGet.Config'
$assets = Join-Path $repoRoot 'tools\EndfieldRootMotionAudit\obj\project.assets.json'
$dotnetAppData = Join-Path $repoRoot 'work\dotnet-appdata'
New-Item -ItemType Directory -Force -Path $dotnetAppData | Out-Null
$env:APPDATA = $dotnetAppData
$input = (Resolve-Path -LiteralPath $BundlePath).Path
$output = if ([IO.Path]::IsPathRooted($OutputPath)) {
    [IO.Path]::GetFullPath($OutputPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $OutputPath))
}
$report = if ([IO.Path]::IsPathRooted($ReportPath)) {
    [IO.Path]::GetFullPath($ReportPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
}
if (-not (Test-Path -LiteralPath $packagedTool) -and -not (Test-Path -LiteralPath $assets)) {
    dotnet restore $project --configfile $nugetConfig
    if ($LASTEXITCODE -ne 0) { throw "Root motion audit restore failed with exit code $LASTEXITCODE" }
}

$arguments = @('--input', $input, '--output', $output, '--report', $report, '--clip-regex', $ClipRegex)
if ($AdditionalBundlePath) {
    $additional = @($AdditionalBundlePath | ForEach-Object { (Resolve-Path -LiteralPath $_).Path }) -join ';'
    $arguments += @('--additional-input', $additional)
}
if ($ClipExcludeRegex) {
    $arguments += @('--clip-exclude-regex', $ClipExcludeRegex)
}
if (Test-Path -LiteralPath $packagedTool) { & $packagedTool @arguments } else { dotnet run --project $project -c Release --no-restore -- @arguments }
if ($LASTEXITCODE -ne 0) { throw "Root motion audit failed with exit code $LASTEXITCODE" }
