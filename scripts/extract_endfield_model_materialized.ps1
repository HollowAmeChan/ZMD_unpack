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
    [string]$BlenderPath = 'D:\Blender\blender-5.1.0-windows-x64\blender.exe',
    [string]$ExportReportPath,
    [string]$ValidationReportPath,
    [string]$FinalAuditReportPath,
    [string]$BlendOutput,
    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$output = if ([IO.Path]::IsPathRooted($OutputPath)) {
    [IO.Path]::GetFullPath($OutputPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $OutputPath))
}
New-Item -ItemType Directory -Force -Path $output | Out-Null

if (-not $ExportReportPath) {
    $ExportReportPath = Join-Path $output 'model_export_report.json'
}
if (-not $ValidationReportPath) {
    $ValidationReportPath = Join-Path $output 'blender51_materialized.json'
}
if (-not $BlendOutput) {
    $BlendOutput = Join-Path $output 'model_materialized.blend'
}
if (-not $FinalAuditReportPath) {
    $FinalAuditReportPath = Join-Path $output 'final_blend_material_audit.json'
}

$exportArgs = @{
    BundlePath = $BundlePath
    OutputPath = $output
    RootName = $RootName
    ReportPath = $ExportReportPath
}
if ($AdditionalBundlePath) {
    $exportArgs.AdditionalBundlePath = $AdditionalBundlePath
}
if ($PSBoundParameters.ContainsKey('PathId')) {
    $exportArgs.PathId = $PathId
}
if ($NoBuild) {
    $exportArgs.NoBuild = $true
}
& (Join-Path $PSScriptRoot 'export_endfield_model.ps1') @exportArgs

$exportReport = (Resolve-Path -LiteralPath $ExportReportPath).Path
$export = Get-Content -LiteralPath $exportReport -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not $export.fbx -or -not (Test-Path -LiteralPath $export.fbx)) {
    throw "Model export did not produce an FBX. See $exportReport"
}
if (-not $export.material_properties_report -or
    -not (Test-Path -LiteralPath $export.material_properties_report)) {
    throw "Model export did not produce material_properties.json. See $exportReport"
}
if ($export.texture_count -le 0) {
    throw "Model export did not produce any textures. See $exportReport"
}

$validationArgs = @{
    FbxPath = $export.fbx
    BlenderPath = $BlenderPath
    MaterialsReportPath = $export.material_properties_report
    ReportPath = $ValidationReportPath
    BlendOutput = $BlendOutput
}
& (Join-Path $PSScriptRoot 'validate_endfield_blender_model.ps1') @validationArgs

$validationReport = (Resolve-Path -LiteralPath $ValidationReportPath).Path
$validation = Get-Content -LiteralPath $validationReport -Raw -Encoding UTF8 | ConvertFrom-Json
if ($validation.material_integration.schema -ne 'endfield-blender-base-color-v1' -or
    $validation.material_slot_count -le 0 -or
    $validation.unassigned_material_slot_count -ne 0 -or
    $validation.material_integration.configured_material_count -ne $validation.material_count) {
    throw "Materialized Blender validation did not satisfy the material contract. See $validationReport"
}

$blendPath = (Resolve-Path -LiteralPath $BlendOutput).Path
$auditReport = [IO.Path]::GetFullPath($FinalAuditReportPath)
$auditTextures = Join-Path $output 'final_blend_audit_textures'
$auditScript = Join-Path $repoRoot 'scripts\audit_blender_material_project.py'
$auditStdout = [IO.Path]::ChangeExtension($auditReport, '.blender.log')
$auditStderr = [IO.Path]::ChangeExtension($auditReport, '.blender.stderr.log')
New-Item -ItemType Directory -Force -Path $auditTextures | Out-Null
if (Test-Path -LiteralPath $auditReport) {
    Remove-Item -LiteralPath $auditReport -Force
}
$auditArguments = @(
    '--background',
    '--factory-startup',
    '--disable-autoexec',
    '--python', ('"' + $auditScript + '"'),
    '--',
    '--blend', ('"' + $blendPath + '"'),
    '--report', ('"' + $auditReport + '"'),
    '--texture-output', ('"' + $auditTextures + '"')
)
$auditProcess = Start-Process -FilePath $BlenderPath -ArgumentList $auditArguments -WindowStyle Hidden -Wait -PassThru `
    -RedirectStandardOutput $auditStdout -RedirectStandardError $auditStderr
if ($auditProcess.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $auditReport)) {
    throw "Final Blender material audit failed with exit code $($auditProcess.ExitCode). See $auditStdout and $auditStderr"
}
$audit = Get-Content -LiteralPath $auditReport -Raw -Encoding UTF8 | ConvertFrom-Json
$nonRelativeFileImages = @($audit.images | Where-Object {
    $_.source -eq 'FILE' -and -not $_.filepath.StartsWith('//')
})
if ($audit.schema -ne 'blender-material-project-audit-v1' -or
    $audit.counts.meshes -ne $validation.mesh_object_count -or
    $audit.counts.materials -ne $validation.material_count -or
    $audit.counts.texture_usages -ne $validation.material_integration.base_color_connected -or
    $nonRelativeFileImages.Count -ne 0) {
    throw "Reopened Blender file does not preserve the materialized model contract. See $auditReport"
}

$flowReport = [IO.Path]::GetFullPath((Join-Path $output 'materialized_flow_report.json'))
$flow = [ordered]@{
    schema = 'endfield-model-materialized-flow-v3'
    root_name = $RootName
    path_id = if ($PSBoundParameters.ContainsKey('PathId')) { $PathId } else { $null }
    export_report = $exportReport
    validation_report = $validationReport
    fbx = $export.fbx
    material_properties = $export.material_properties_report
    avatar_retarget = $export.avatar_retarget
    avatar_human_bone_count = if ($export.selected_avatar) {
        [int]$export.selected_avatar.valid_human_bone_count
    } else { 0 }
    blend = $blendPath
    final_blend_audit = $auditReport
    final_blend_sha256 = $audit.blend_sha256
    contracts = [ordered]@{
        model_exported = $true
        textures_exported = ($export.texture_count -gt 0)
        humanoid_avatar_exported = [bool]$export.avatar_retarget_available
        material_schema = $validation.material_integration.schema
        configured_material_count = $validation.material_integration.configured_material_count
        material_count = $validation.material_count
        material_slot_count = $validation.material_slot_count
        unassigned_material_slot_count = $validation.unassigned_material_slot_count
        base_color_connected = $validation.material_integration.base_color_connected
        missing_texture_file_count = $validation.material_integration.missing_file_count
        ignored_non_base_texture_reference_count = $validation.material_integration.ignored_non_base_texture_reference_count
        reopened_blend = $true
        reopened_material_count = $audit.counts.materials
        reopened_texture_usage_count = $audit.counts.texture_usages
        relative_file_image_count = @($audit.images | Where-Object { $_.source -eq 'FILE' }).Count
        non_relative_file_image_count = $nonRelativeFileImages.Count
    }
}
$flow | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $flowReport -Encoding UTF8
Write-Host "Materialized Endfield model; fbx=$($export.fbx) blend=$($flow.blend) report=$flowReport"
