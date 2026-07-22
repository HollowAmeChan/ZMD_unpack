[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$FbxPath,
    [Parameter(Mandatory = $true)]
    [string]$AnimationPath,
    [string]$AnimationExportReportPath,
    [string]$MaterialsReportPath,
    [string]$BlenderPath = 'D:\Blender\blender-5.1.0-windows-x64\blender.exe',
    [string]$ImporterRoot = 'work\upstream\RuriRipperImporter',
    [string]$ReportPath = 'output\endfield\validation\blender51-animation-compatibility.json'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath $BlenderPath)) {
    throw "Blender executable not found: $BlenderPath"
}
$validator = Join-Path $repoRoot 'validation\BlenderAnimationValidator\audit_endfield_animation_compatibility.py'
$importer = (Resolve-Path -LiteralPath $ImporterRoot).Path
$fbx = (Resolve-Path -LiteralPath $FbxPath).Path
$animations = (Resolve-Path -LiteralPath $AnimationPath).Path
$report = if ([IO.Path]::IsPathRooted($ReportPath)) {
    [IO.Path]::GetFullPath($ReportPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
}
$stdoutLog = [IO.Path]::ChangeExtension($report, '.blender.log')
$stderrLog = [IO.Path]::ChangeExtension($report, '.blender.stderr.log')
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($report)) | Out-Null
if (Test-Path -LiteralPath $report) {
    Remove-Item -LiteralPath $report -Force
}
$arguments = @(
    '--background',
    '--factory-startup',
    '--disable-autoexec',
    '--python', ('"' + $validator + '"'),
    '--',
    '--importer-root', ('"' + $importer + '"'),
    '--fbx', ('"' + $fbx + '"'),
    '--animation-root', ('"' + $animations + '"'),
    '--report', ('"' + $report + '"')
)
if ($AnimationExportReportPath) {
    $exportReport = (Resolve-Path -LiteralPath $AnimationExportReportPath).Path
    $arguments += @('--export-report', ('"' + $exportReport + '"'))
}
if ($MaterialsReportPath) {
    $materialsReport = (Resolve-Path -LiteralPath $MaterialsReportPath).Path
    $arguments += @('--materials-report', ('"' + $materialsReport + '"'))
}
$process = Start-Process -FilePath $BlenderPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru `
    -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $report)) {
    throw "Blender animation compatibility audit failed with exit code $($process.ExitCode). See $stdoutLog and $stderrLog"
}
$result = Get-Content -LiteralPath $report -Raw -Encoding UTF8 | ConvertFrom-Json
if ($result.requested_clip_count -ne $result.audited_clip_count -or
    $result.failed_clip_count -ne 0 -or
    $result.unknown_path_count -ne 0 -or
    $result.nonfinite_value_count -ne 0 -or
    $result.name_mismatch_count -ne 0) {
    throw "Animation compatibility audit did not cover the complete clean input set. See $report"
}
if ($MaterialsReportPath -and
    ($result.material_slot_count -le 0 -or
     $result.unassigned_material_slot_count -ne 0 -or
     $result.material_integration.missing_file_count -ne 0 -or
     $result.material_integration.configured_material_count -ne $result.material_slot_count)) {
    throw "Animation compatibility audit did not preserve the materialized model contract. See $report"
}
Write-Host "Audited $($result.audited_clip_count) animations against $($result.armature_bone_count)-bone materialized model; report=$report"
