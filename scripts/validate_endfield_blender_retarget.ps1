[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$FbxPath,
    [Parameter(Mandatory = $true)]
    [string]$AnimationPath,
    [string]$BlenderPath = 'D:\Blender\blender-5.1.0-windows-x64\blender.exe',
    [string]$ImporterRoot = 'work\upstream\RuriRipperImporter',
    [string]$ReportPath = 'output\endfield\validation\blender51-retarget.json',
    [string]$BlendOutput = 'output\endfield\validation\blender51-retarget.blend',
    [string]$MaterialsReportPath
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath $BlenderPath)) {
    throw "Blender executable not found: $BlenderPath"
}
$validator = Join-Path $repoRoot 'validation\BlenderAnimationValidator\validate_endfield_retarget.py'
$importer = (Resolve-Path -LiteralPath $ImporterRoot).Path
$fbx = (Resolve-Path -LiteralPath $FbxPath).Path
$animation = (Resolve-Path -LiteralPath $AnimationPath).Path
$report = if ([IO.Path]::IsPathRooted($ReportPath)) {
    [IO.Path]::GetFullPath($ReportPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
}
$blend = if ([IO.Path]::IsPathRooted($BlendOutput)) {
    [IO.Path]::GetFullPath($BlendOutput)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $BlendOutput))
}
$stdoutLog = [IO.Path]::ChangeExtension($report, '.blender.log')
$stderrLog = [IO.Path]::ChangeExtension($report, '.blender.stderr.log')
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($report)) | Out-Null
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($blend)) | Out-Null
if (Test-Path -LiteralPath $report) {
    Remove-Item -LiteralPath $report -Force
}
$arguments = @(
    '--background',
    '--factory-startup',
    '--python', ('"' + $validator + '"'),
    '--',
    '--importer-root', ('"' + $importer + '"'),
    '--fbx', ('"' + $fbx + '"'),
    '--animation', ('"' + $animation + '"'),
    '--report', ('"' + $report + '"'),
    '--blend-output', ('"' + $blend + '"')
)
if ($MaterialsReportPath) {
    $materialsReport = (Resolve-Path -LiteralPath $MaterialsReportPath).Path
    $arguments += @('--materials-report', ('"' + $materialsReport + '"'))
}
$process = Start-Process -FilePath $BlenderPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru `
    -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $report)) {
    throw "Blender retarget validation failed with exit code $($process.ExitCode). See $stdoutLog and $stderrLog"
}
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
if ($result.transform_path_match_ratio -lt 0.90 -or $result.import_actions -ne 1 -or
    $result.changed_pose_bone_count -le 0) {
    throw "Blender produced an incomplete retarget result. See $report"
}
if ($MaterialsReportPath) {
    $materialSource = Get-Content -LiteralPath $materialsReport -Raw | ConvertFrom-Json
    if ($result.material_integration.base_color_connected -le 0) {
        throw "Blender did not connect any audited base-color textures. See $report"
    }
    if ($result.material_integration.missing_file_count -ne 0) {
        throw "Blender material integration has missing texture files. See $report"
    }
    if ($materialSource.schema -like 'endfield-material-properties-v*' -and
        $result.material_integration.source_schema -ne $materialSource.schema) {
        throw "Blender did not preserve the audited material-property schema. See $report"
    }
    if ($materialSource.schema -eq 'endfield-material-properties-v2' -and
        ($result.material_integration.shader_material_count -le 0 -or
         $result.material_integration.unique_shader_names.Count -le 0)) {
        throw "Blender did not preserve audited Shader metadata. See $report"
    }
    if ($materialSource.schema -eq 'endfield-material-properties-v2' -and
        ($result.material_integration.schema -ne 'endfield-blender-base-color-v1' -or
         $result.material_integration.file_image_count -le 0 -or
         $result.material_integration.unexpected_node_types.Count -ne 0)) {
        throw "Blender material integration is not Base Color only. See $report"
    }
}
Write-Host "Validated Blender action on existing FBX; report=$report blend=$blend"
