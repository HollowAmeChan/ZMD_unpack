[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BlendPath,
    [string]$GooBlenderPath = 'D:\Blender\Goo-Engine 4.4\blender.exe',
    [string]$ReportPath = 'output\endfield\reference\fluorite_gooblender_2_0\material_project_audit.json',
    [string]$TextureOutput = 'output\endfield\reference\fluorite_gooblender_2_0\textures',
    [string]$AdaptersRoot = 'C:\Users\hhh12\AppData\Roaming\Blender Foundation\Blender\4.5\scripts\addons\HoGLTF\adapters',
    [string]$IrOutput = 'output\endfield\reference\fluorite_gooblender_2_0\ir',
    [string[]]$MaterialNames = @(
        'M_actor_bounda_cloth_01',
        'M_actor_bounda_face_01',
        'M_actor_bounda_hair_01'
    )
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath $GooBlenderPath)) {
    throw "Goo Blender executable not found: $GooBlenderPath"
}
if (-not (Test-Path -LiteralPath $AdaptersRoot)) {
    throw "HoGLTF adapters root not found: $AdaptersRoot"
}
$auditor = Join-Path $repoRoot 'scripts\audit_blender_material_project.py'
$blend = (Resolve-Path -LiteralPath $BlendPath).Path
$report = [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))
$textures = [IO.Path]::GetFullPath((Join-Path (Get-Location) $TextureOutput))
$ir = [IO.Path]::GetFullPath((Join-Path (Get-Location) $IrOutput))
$stdoutLog = [IO.Path]::ChangeExtension($report, '.blender.log')
$stderrLog = [IO.Path]::ChangeExtension($report, '.blender.stderr.log')
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($report)) | Out-Null
New-Item -ItemType Directory -Force -Path $textures | Out-Null
New-Item -ItemType Directory -Force -Path $ir | Out-Null
if (Test-Path -LiteralPath $report) {
    Remove-Item -LiteralPath $report -Force
}
$arguments = @(
    '--background',
    '--factory-startup',
    '--disable-autoexec',
    '--python', ('"' + $auditor + '"'),
    '--',
    '--blend', ('"' + $blend + '"'),
    '--report', ('"' + $report + '"'),
    '--texture-output', ('"' + $textures + '"'),
    '--adapters-root', ('"' + ([IO.Path]::GetFullPath($AdaptersRoot)) + '"'),
    '--ir-output', ('"' + $ir + '"')
)
foreach ($materialName in $MaterialNames) {
    $arguments += @('--material', ('"' + $materialName + '"'))
}
$process = Start-Process -FilePath $GooBlenderPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru `
    -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
if ($process.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $report)) {
    throw "Goo Blender material audit failed with exit code $($process.ExitCode). See $stdoutLog and $stderrLog"
}
$result = Get-Content -LiteralPath $report -Raw -Encoding UTF8 | ConvertFrom-Json
if ($result.schema -ne 'blender-material-project-audit-v1' -or
    $result.counts.materials -le 0 -or $result.counts.images -le 0 -or
    $result.counts.packed_images -le 0 -or $result.counts.texture_usages -le 0 -or
    $result.ir_manifest.schema -ne 'endfield-blender-reference-ir-v1' -or
    $result.ir_manifest.geometry_nodes_exported -ne $false -or
    @($result.ir_manifest.materials | Where-Object { $_.error }).Count -ne 0) {
    throw "Goo Blender material audit is incomplete. See $report"
}
$objectIr = Get-Content -LiteralPath $result.ir_manifest.object_scene[0] -Raw -Encoding UTF8 | ConvertFrom-Json
$compositorIr = Get-Content -LiteralPath $result.ir_manifest.compositor[0] -Raw -Encoding UTF8 | ConvertFrom-Json
if ($objectIr.schema -ne 'hotools.object_scene_ir.v1' -or
    $compositorIr.schema -ne 'hotools.compositor_node_ir.v1') {
    throw "HoGLTF scene IR schema validation failed. See $($result.ir_manifest.manifest)"
}
foreach ($materialRecord in $result.ir_manifest.materials) {
    $materialIr = Get-Content -LiteralPath $materialRecord.paths[0] -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($materialIr.schema -ne 'hotools.material_node_ir.v1' -or
        $materialIr.material.name -ne $materialRecord.name) {
        throw "HoGLTF material IR validation failed for $($materialRecord.name)"
    }
}
Write-Host "Audited Goo Blender project; materials=$($result.counts.materials) images=$($result.counts.images) packed=$($result.counts.packed_images) usages=$($result.counts.texture_usages) ir_materials=$(@($result.ir_manifest.materials).Count) report=$report"
