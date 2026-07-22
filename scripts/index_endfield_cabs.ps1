[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,

    [Parameter(Mandatory = $true)]
    [string]$ReportPath,

    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldCabIndex\EndfieldCabIndex.csproj'
$animeProject = Join-Path $repoRoot `
    'work\upstream\AnimeStudio-EIHR\AnimeStudio-1fbe5a570976d1f05db514993b4e1697e43cfa5d\AnimeStudio\AnimeStudio.csproj'
if (-not (Test-Path -LiteralPath $animeProject)) {
    throw "Missing locked AnimeStudio dependency: $animeProject. Run scripts\prepare_animestudio_endfield.ps1 first."
}

$resolvedBundlePath = (Resolve-Path -LiteralPath $BundlePath).Path
if (-not $NoBuild) {
    dotnet build $project -c Release
    if ($LASTEXITCODE -ne 0) { throw "EndfieldCabIndex build failed with exit code $LASTEXITCODE" }
}
$tool = Join-Path $repoRoot 'tools\EndfieldCabIndex\bin\Release\net10.0\EndfieldCabIndex.dll'
if (-not (Test-Path -LiteralPath $tool)) {
    throw "EndfieldCabIndex was not produced: $tool"
}

dotnet $tool $resolvedBundlePath ([IO.Path]::GetFullPath($ReportPath))
if ($LASTEXITCODE -ne 0) { throw "Endfield CAB indexing failed with exit code $LASTEXITCODE" }
