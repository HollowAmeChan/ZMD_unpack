[CmdletBinding()]
param(
    [string]$BlenderPath = 'D:\Blender\blender-5.1.0-windows-x64\blender.exe',
    [string]$ReportPath = 'output\endfield\validation\blender51-workspace-addon.json',
    [string]$WorkspacePath,
    [string]$AnimationName
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath $BlenderPath)) {
    throw "Blender executable not found: $BlenderPath"
}
if ($WorkspacePath -and -not (Test-Path -LiteralPath $WorkspacePath)) {
    throw "Workspace not found: $WorkspacePath"
}
if ($WorkspacePath -and -not $AnimationName) {
    throw 'AnimationName is required when WorkspacePath is supplied.'
}
$validator = Join-Path $repoRoot 'validation\BlenderAnimationValidator\validate_endfield_workspace_addon.py'
$addonParent = Join-Path $repoRoot 'blender_addons'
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
    '--addon-parent', ('"' + $addonParent + '"'),
    '--report', ('"' + $report + '"')
)
if ($WorkspacePath) {
    $workspace = (Resolve-Path -LiteralPath $WorkspacePath).Path
    $arguments += @('--workspace', ('"' + $workspace + '"'), '--animation-name', ('"' + $AnimationName + '"'))
}
$process = Start-Process -FilePath $BlenderPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru `
    -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $report)) {
    throw "Blender workspace add-on validation failed with exit code $($process.ExitCode). See $stdoutLog and $stderrLog"
}
$result = Get-Content -LiteralPath $report -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $result.unregistered_scene_property -or
    @($result.registered.PSObject.Properties | Where-Object { -not $_.Value }).Count -ne 0) {
    throw "Blender workspace add-on did not register cleanly. See $report"
}
if ($WorkspacePath -and -not $result.workspace_validation.success) {
    throw "Blender workspace add-on did not load the requested animation. See $report"
}
Write-Host "Validated Endfield workspace add-on in Blender $($result.blender_version); report=$report"
