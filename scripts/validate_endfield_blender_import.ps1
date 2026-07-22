[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string[]]$AnimationPath,
    [string]$BlenderPath = 'D:\Blender\blender-5.1.0-windows-x64\blender.exe',
    [string]$ImporterRoot = 'work\upstream\RuriRipperImporter',
    [string]$ReportPath = 'output\endfield\validation\blender51-animation-import.json'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath $BlenderPath)) {
    throw "Blender executable not found: $BlenderPath"
}
$validator = Join-Path $repoRoot 'validation\BlenderAnimationValidator\validate_endfield_animations.py'
$importer = (Resolve-Path -LiteralPath $ImporterRoot).Path
$report = [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($report)) | Out-Null
if (Test-Path -LiteralPath $report) {
    Remove-Item -LiteralPath $report -Force
}
$arguments = @(
    '--background',
    '--factory-startup',
    '--python', ('"' + $validator + '"'),
    '--',
    '--importer-root', ('"' + $importer + '"'),
    '--report', ('"' + $report + '"')
)
foreach ($path in $AnimationPath) {
    $arguments += '"' + (Resolve-Path -LiteralPath $path).Path + '"'
}
$process = Start-Process -FilePath $BlenderPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
if (-not (Test-Path -LiteralPath $report)) {
    throw "Blender did not produce a validation report (exit code $($process.ExitCode))."
}
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
if ($process.ExitCode -ne 0 -or $result.failed_clip_count -ne 0 -or
    $result.unknown_path_count -ne 0 -or $result.nonfinite_value_count -ne 0) {
    throw "Blender animation validation failed. See $report"
}
Write-Host "Validated $($AnimationPath.Count) animation files in Blender; report=$report"
