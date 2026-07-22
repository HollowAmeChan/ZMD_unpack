[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath,
    [Parameter(Mandatory = $true)]
    [string]$CharacterToken,
    [string[]]$AdditionalBundlePath,
    [string]$ClipExcludeRegex,
    [string]$ReportPath
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldAnimationExporter\EndfieldAnimationExporter.csproj'
$packagedTool = Join-Path $repoRoot 'runtime\tools\EndfieldAnimationExporter\EndfieldAnimationExporter.exe'
$nugetConfig = Join-Path $repoRoot 'tools\EndfieldAnimationExporter\NuGet.Config'
$assets = Join-Path $repoRoot 'tools\EndfieldAnimationExporter\obj\project.assets.json'
$dotnetAppData = Join-Path $repoRoot 'work\dotnet-appdata'
New-Item -ItemType Directory -Force -Path $dotnetAppData | Out-Null
$env:APPDATA = $dotnetAppData
$input = (Resolve-Path -LiteralPath $BundlePath).Path
$output = if ([IO.Path]::IsPathRooted($OutputPath)) {
    [IO.Path]::GetFullPath($OutputPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $OutputPath))
}
if (-not $ReportPath) {
    $ReportPath = Join-Path $output 'export_report.json'
}
if (-not (Test-Path -LiteralPath $packagedTool) -and -not (Test-Path -LiteralPath $assets)) {
    dotnet restore $project --configfile $nugetConfig
    if ($LASTEXITCODE -ne 0) { throw "Exporter restore failed with exit code $LASTEXITCODE" }
}

$arguments = @(
    '--input', $input,
    '--output', $output,
    '--name-contains', $CharacterToken,
    '--report', $ReportPath
)
if ($AdditionalBundlePath) {
    $additional = @($AdditionalBundlePath | ForEach-Object { (Resolve-Path -LiteralPath $_).Path }) -join ';'
    $arguments += @('--additional-input', $additional)
}
if ($ClipExcludeRegex) {
    $arguments += @('--clip-exclude-regex', $ClipExcludeRegex)
}
$toolArguments = if (Test-Path -LiteralPath $packagedTool) { $arguments } else { @('--project', $project, '-c', 'Release', '--no-restore', '--') + $arguments }
if (Test-Path -LiteralPath $packagedTool) {
    & $packagedTool @toolArguments
} else {
    dotnet run @toolArguments
}
if ($LASTEXITCODE -ne 0) { throw "Character animation export failed with exit code $LASTEXITCODE" }
