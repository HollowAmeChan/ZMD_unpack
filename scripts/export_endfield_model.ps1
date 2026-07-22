[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,

    [string[]]$AdditionalBundlePath,

    [Parameter(Mandatory = $true)]
    [string]$OutputPath,

    [Parameter(Mandatory = $true)]
    [string]$RootName,

    [long]$PathId,

    [string]$ReportPath,

    [switch]$ListOnly,

    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldModelExporter\EndfieldModelExporter.csproj'
$packagedTool = Join-Path $repoRoot 'runtime\tools\EndfieldModelExporter\EndfieldModelExporter.exe'
$sourceRoot = Join-Path $repoRoot 'work\upstream\AnimeStudio-EIHR\AnimeStudio-1fbe5a570976d1f05db514993b4e1697e43cfa5d'
$animeProject = Join-Path $sourceRoot 'AnimeStudio\AnimeStudio.csproj'
$nativeFbx = Join-Path $sourceRoot 'AnimeStudio.Libraries\runtimes\win-x64\native\AnimeStudio.FBXNative.dll'

foreach ($required in @($animeProject, $nativeFbx)) {
    if (Test-Path -LiteralPath $packagedTool) { break }
    if (-not (Test-Path -LiteralPath $required)) {
        throw "Missing locked AnimeStudio dependency: $required. Run scripts\prepare_animestudio_endfield.ps1 first."
    }
}

$resolvedBundlePath = (Resolve-Path -LiteralPath $BundlePath).Path
if (-not $ReportPath) {
    $ReportPath = Join-Path $OutputPath 'model_export_report.json'
}

if (-not (Test-Path -LiteralPath $packagedTool) -and -not $NoBuild) {
    dotnet build $project -c Release
    if ($LASTEXITCODE -ne 0) { throw "EndfieldModelExporter build failed with exit code $LASTEXITCODE" }
}

$tool = Join-Path $repoRoot 'tools\EndfieldModelExporter\bin\Release\net10.0\EndfieldModelExporter.dll'
if (-not (Test-Path -LiteralPath $tool)) {
    throw "EndfieldModelExporter was not produced: $tool"
}

$arguments = @(
    $tool,
    '--input', $resolvedBundlePath,
    '--output', [System.IO.Path]::GetFullPath($OutputPath),
    '--root-name', $RootName,
    '--report', [System.IO.Path]::GetFullPath($ReportPath),
    '--list-only', $ListOnly.IsPresent.ToString().ToLowerInvariant()
)
if ($AdditionalBundlePath) {
    $additional = @($AdditionalBundlePath | ForEach-Object { (Resolve-Path -LiteralPath $_).Path }) -join ';'
    $arguments += @('--additional-input', $additional)
}
if ($PSBoundParameters.ContainsKey('PathId')) {
    $arguments += @('--path-id', $PathId.ToString([System.Globalization.CultureInfo]::InvariantCulture))
}

if (Test-Path -LiteralPath $packagedTool) { & $packagedTool @($arguments | Select-Object -Skip 1) } else { dotnet @arguments }
if ($LASTEXITCODE -ne 0) { throw "Endfield model export failed with exit code $LASTEXITCODE" }
