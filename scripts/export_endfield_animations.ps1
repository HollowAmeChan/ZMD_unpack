[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$InputPath,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath,
    [string]$CliPath,
    [switch]$AllowUnknownPaths
)

$ErrorActionPreference = 'Stop'
$animeCommit = '1fbe5a570976d1f05db514993b4e1697e43cfa5d'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $CliPath) {
    $CliPath = Join-Path $repoRoot "work\upstream\AnimeStudio-EIHR\AnimeStudio-$animeCommit\AnimeStudio.CLI\bin\Release\net10.0\win-x64\AnimeStudio.CLI.exe"
}

$input = (Resolve-Path -LiteralPath $InputPath).Path
if (-not (Test-Path -LiteralPath $CliPath)) {
    throw "AnimeStudio CLI not found. Run scripts\prepare_animestudio_endfield.ps1 first: $CliPath"
}

New-Item -ItemType Directory -Force -Path $OutputPath | Out-Null
& $CliPath $input $OutputPath `
    --game ArknightsEndfield `
    --types AnimationClip `
    --export_type Convert `
    --group_assets ByType
if ($LASTEXITCODE -ne 0) { throw "AnimeStudio export failed with exit code $LASTEXITCODE" }

$animations = @(Get-ChildItem -LiteralPath $OutputPath -Recurse -File -Filter '*.anim')
if ($animations.Count -eq 0) {
    throw "No AnimationClip was exported from $input"
}

$audit = foreach ($animation in $animations) {
    $yaml = Get-Content -LiteralPath $animation.FullName -Raw
    $curveCount = [regex]::Matches($yaml, '(?m)^  - curve:').Count
    $pathCount = [regex]::Matches($yaml, '(?m)^    path:').Count
    $keyCount = [regex]::Matches($yaml, '(?m)^        time:').Count
    $valueCount = [regex]::Matches($yaml, '(?m)^        value:').Count
    $unknownPathCount = [regex]::Matches($yaml, '(?m)^    path: path_[0-9]+$').Count
    $nonFiniteCount = [regex]::Matches($yaml, '(?i):\s*(?:NaN|[-+]?Infinity)(?=\s|,|})').Count

    if ($curveCount -eq 0 -or $keyCount -eq 0 -or $valueCount -ne $keyCount) {
        throw "Invalid or empty animation YAML: $($animation.FullName)"
    }
    if (($keyCount % $curveCount) -ne 0) {
        throw "Animation key count is not divisible by curve count: $($animation.FullName)"
    }
    if ($nonFiniteCount -ne 0) {
        throw "Animation contains NaN/Infinity: $($animation.FullName)"
    }
    if (-not $AllowUnknownPaths -and $unknownPathCount -ne 0) {
        throw "Animation contains $unknownPathCount unresolved path hashes: $($animation.FullName)"
    }

    [pscustomobject]@{
        Name = $animation.Name
        Bytes = $animation.Length
        Curves = $curveCount
        Paths = $pathCount
        FramesPerCurve = $keyCount / $curveCount
        Keys = $keyCount
        UnknownPaths = $unknownPathCount
    }
}

$audit | Sort-Object Name
