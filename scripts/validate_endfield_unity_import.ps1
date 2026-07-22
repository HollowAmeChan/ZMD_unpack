[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string[]]$AnimationPath,
    [string]$UnityPath = 'D:\Unity\2022.3.40f1\Editor\Unity.exe',
    [string]$ReportPath = 'output\endfield\validation\unity2021-animation-import.json'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$projectRoot = Join-Path $repoRoot 'validation\EndfieldAnimationValidator'
$sampleRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'Assets\Samples'))
$expectedSampleRoot = [IO.Path]::GetFullPath((Join-Path $projectRoot 'Assets')) + [IO.Path]::DirectorySeparatorChar
if (-not $sampleRoot.StartsWith($expectedSampleRoot, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to recreate sample directory outside validator Assets: $sampleRoot"
}
if (-not (Test-Path -LiteralPath $UnityPath)) {
    throw "Unity executable not found: $UnityPath"
}
if (Test-Path -LiteralPath $sampleRoot) {
    Remove-Item -LiteralPath $sampleRoot -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $sampleRoot | Out-Null
foreach ($path in $AnimationPath) {
    $source = (Resolve-Path -LiteralPath $path).Path
    Copy-Item -LiteralPath $source -Destination (Join-Path $sampleRoot ([IO.Path]::GetFileName($source))) -Force
}

$report = [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($report)) | Out-Null
if (Test-Path -LiteralPath $report) {
    Remove-Item -LiteralPath $report -Force
}
$log = Join-Path $projectRoot 'unity-validation.log'
$arguments = @(
    '-batchmode',
    '-nographics',
    '-projectPath', ('"' + $projectRoot + '"'),
    '-executeMethod', 'EndfieldAnimationValidator.Run',
    '-validationReport', ('"' + $report + '"'),
    '-logFile', ('"' + $log + '"')
)
$process = Start-Process -FilePath $UnityPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
$unityExitCode = $process.ExitCode
if (-not (Test-Path -LiteralPath $report)) {
    throw "Unity did not produce a validation report (exit code $unityExitCode). See $log"
}
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
if ($result.failedClipCount -ne 0 -or $result.unknownPathCount -ne 0 -or $result.nonFiniteValueCount -ne 0) {
    throw "Unity imported invalid animations. See $report and $log"
}
if ($unityExitCode -ne 0) {
    Write-Warning "Unity returned $unityExitCode after producing a passing validation report. See cleanup details in $log"
}
Write-Host "Validated $($AnimationPath.Count) animation files; report=$report"
