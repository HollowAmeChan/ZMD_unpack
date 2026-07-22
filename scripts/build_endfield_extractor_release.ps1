[CmdletBinding()]
param(
    [string]$OutputDirectory = 'dist\endfield-extractor',
    [string]$PythonRuntimeRoot,
    [switch]$SkipPublish
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$output = [IO.Path]::GetFullPath((Join-Path $repoRoot $OutputDirectory))
$stage = Join-Path $repoRoot 'work\release-stage\endfield-extractor'
if (-not $stage.StartsWith((Join-Path $repoRoot 'work'), [StringComparison]::OrdinalIgnoreCase)) { throw "Unsafe staging path: $stage" }
if (Test-Path -LiteralPath $stage) { [IO.Directory]::Delete($stage, $true) }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

function Copy-Required([string]$RelativePath) {
    $source = Join-Path $repoRoot $RelativePath
    if (-not (Test-Path -LiteralPath $source)) { throw "Release input is missing: $RelativePath" }
    $destination = Join-Path $stage $RelativePath
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $destination) | Out-Null
    Copy-Item -LiteralPath $source -Destination $destination -Recurse -Force
}

Copy-Required 'endfield.ps1'
Copy-Required 'open_endfield_workspace.bat'
Copy-Required 'README.md'
Copy-Required 'docs'
Copy-Required 'profiles'
Copy-Required 'patches'
$scripts = @(
    'audit_endfield_animation_graph.ps1','audit_endfield_blender_animation_compatibility.ps1','audit_endfield_root_motion.ps1',
    'endfield_manifest.py','endfield_vfs.py','export_endfield_character.ps1','export_endfield_model.ps1',
    'extract_endfield_character_workspace.ps1','extract_endfield_manifest_closure.ps1','extract_vfs_files.py',
    'fingerprint_endfield_install.ps1','find_vfs_bundle_strings.py','index_endfield_cabs.ps1',
    'inventory_endfield_components.ps1','map_character_animation_bundles.py','open_endfield_workspace.py',
    'query_endfield_manifest.py','select_endfield_runtime_owner_bundles.py','validate_endfield_blender_model.ps1',
    'validate_endfield_blender_retarget.ps1','validate_endfield_workspace_addon.ps1'
)
foreach ($script in $scripts) { Copy-Required (Join-Path 'scripts' $script) }

$runtimeTools = @('EndfieldAnimationExporter','EndfieldAnimationGraph','EndfieldCabIndex','EndfieldComponentInventory','EndfieldModelExporter','EndfieldRootMotionAudit','ManifestProbe','EndfieldWorkspaceUI')
if (-not $SkipPublish) {
    foreach ($tool in $runtimeTools) {
        $project = Join-Path $repoRoot ("tools\{0}\{0}.csproj" -f $tool)
        if (-not (Test-Path -LiteralPath $project)) { throw "Missing project: $project" }
        $toolOutput = Join-Path $stage ("runtime\tools\{0}" -f $tool)
        New-Item -ItemType Directory -Force -Path $toolOutput | Out-Null
        dotnet publish $project -c Release -r win-x64 --self-contained true --output $toolOutput
        if ($LASTEXITCODE -ne 0) { throw "dotnet publish failed: $tool" }
    }
}

if (-not $PythonRuntimeRoot) { $PythonRuntimeRoot = Join-Path $repoRoot 'runtime\python' }
if (Test-Path -LiteralPath $PythonRuntimeRoot -PathType Container) {
    $pythonStage = Join-Path $stage 'runtime\python'
    New-Item -ItemType Directory -Force -Path $pythonStage | Out-Null
    foreach ($file in @('python.exe','python3.dll','python313.dll','vcruntime140.dll','vcruntime140_1.dll')) {
        $source = Join-Path $PythonRuntimeRoot $file
        if (Test-Path -LiteralPath $source) { Copy-Item -LiteralPath $source -Destination $pythonStage -Force }
    }
    foreach ($directory in @('DLLs','Lib')) {
        $source = Join-Path $PythonRuntimeRoot $directory
        if (Test-Path -LiteralPath $source -PathType Container) { Copy-Item -LiteralPath $source -Destination $pythonStage -Recurse -Force }
    }
} else {
    Write-Warning "No bundled Python runtime supplied; pass -PythonRuntimeRoot for a dependency-complete release."
}

$manifest = [ordered]@{ schema = 'endfield-extractor-release-v1'; package = 'extractor-editor'; generated_utc = [DateTime]::UtcNow.ToString('o'); runtime_tools = $runtimeTools; bundled_python = (Test-Path -LiteralPath (Join-Path $stage 'runtime\python\python.exe')) }
$manifest | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $stage 'RELEASE-MANIFEST.json') -Encoding UTF8
if (Test-Path -LiteralPath $output) { [IO.Directory]::Delete($output, $true) }
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $output) | Out-Null
Compress-Archive -Path (Join-Path $stage '*') -DestinationPath (Join-Path (Split-Path -Parent $output) 'endfield-extractor-editor.zip') -Force
Write-Host "Created extractor package: $(Join-Path (Split-Path -Parent $output) 'endfield-extractor-editor.zip')"
