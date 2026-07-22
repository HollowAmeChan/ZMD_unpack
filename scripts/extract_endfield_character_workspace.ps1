[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$ProfilePath,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath,
    [string]$GameRoot = 'E:\Arknights Endfield bilibili\games\Endfield Game',
    [string]$BlenderPath = 'D:\Blender\blender-5.1.0-windows-x64\blender.exe',
    [string]$PythonPath,
    [string]$AnimationName,
    [switch]$PlanOnly,
    [switch]$Resume,
    [switch]$NoBuild,
    [switch]$SkipRuntimeAudits,
    [switch]$AuditBlenderCompatibility
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$profileFile = (Resolve-Path -LiteralPath $ProfilePath).Path
$profile = Get-Content -LiteralPath $profileFile -Raw -Encoding UTF8 | ConvertFrom-Json
if ($profile.schema -ne 'endfield-character-profile-v1' -or
    -not $profile.character_id -or
    -not $profile.character_token -or
    -not $profile.model.root_name -or
    -not $profile.model.bundle_seeds) {
    throw "Invalid Endfield character profile: $profileFile"
}
$clipExcludeRegex = if ($profile.runtime.clip_exclude_regex) {
    [string]$profile.runtime.clip_exclude_regex
} else { '' }
$requiresHumanoidAvatar = [bool]$profile.model.require_humanoid_avatar

$output = if ([IO.Path]::IsPathRooted($OutputPath)) {
    [IO.Path]::GetFullPath($OutputPath)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $OutputPath))
}
if (Test-Path -LiteralPath $output) {
    $existing = Get-ChildItem -LiteralPath $output -Force | Select-Object -First 1
    if ($existing -and -not $Resume) {
        throw "OutputPath must be absent or empty unless -Resume is used: $output"
    }
}

if ($PlanOnly) {
    $plannedGame = if ([IO.Path]::IsPathRooted($GameRoot)) {
        [IO.Path]::GetFullPath($GameRoot)
    } else {
        [IO.Path]::GetFullPath((Join-Path (Get-Location) $GameRoot))
    }
    $plannedVfs = Join-Path $plannedGame 'Endfield_Data\StreamingAssets\VFS'
    $plan = [ordered]@{
        schema = 'endfield-character-extraction-plan-v1'
        character_id = [string]$profile.character_id
        display_name = [string]$profile.display_name
        character_token = [string]$profile.character_token
        build_id = [string]$profile.build_id
        game_root = $plannedGame
        vfs = $plannedVfs
        profile_source = $profileFile
        profile_snapshot = 'source/character_profile.json'
        model = [ordered]@{
            root_name = [string]$profile.model.root_name
            path_id = [long]$profile.model.path_id
            bundle_seeds = @($profile.model.bundle_seeds)
            require_humanoid_avatar = $requiresHumanoidAvatar
        }
        animation_selection = [ordered]@{
            include_regex = [string]$profile.runtime.clip_regex
            exclude_regex = $clipExcludeRegex
            effect_animation_policy = 'audit-and-exclude-from-character-actions'
        }
        stages = @(
            'fingerprint-install',
            'extract-manifest',
            'scan-character-token',
            'extract-animation-hierarchy-bundles',
            'extract-model-manifest-closure',
            'materialize-model-and-textures',
            'materialize-profile-attachment-targets',
            'export-character-animation-clips',
            'exclude-effect-animation-clips-from-character-actions',
            'audit-animation-paths',
            'export-root-motion-and-base-runtime-graph',
            'extract-character-runtime-reference-closure',
            'audit-closed-runtime-graph',
            'materialize-one-animation-only-when-requested'
        )
        batch_action_blends = $false
        requested_animation = if ($AnimationName) { $AnimationName } else { $null }
        known_limitations = @($profile.known_limitations)
    }
    New-Item -ItemType Directory -Force -Path $output | Out-Null
    $planPath = Join-Path $output 'extraction_plan.json'
    [IO.File]::WriteAllText(
        $planPath,
        ($plan | ConvertTo-Json -Depth 8),
        [Text.UTF8Encoding]::new($false)
    )
    Write-Host "Planned Endfield character workspace; character=$($profile.character_id) plan=$planPath"
    return
}

$game = (Resolve-Path -LiteralPath $GameRoot).Path
$vfs = Join-Path $game 'Endfield_Data\StreamingAssets\VFS'
if (-not (Test-Path -LiteralPath $vfs -PathType Container)) {
    throw "Endfield VFS root not found: $vfs"
}

foreach ($directory in @(
    $output,
    (Join-Path $output 'source\manifest'),
    (Join-Path $output 'source\bundles\animation_hierarchy'),
    (Join-Path $output 'source\bundles\model_closure'),
    (Join-Path $output 'source\bundles\runtime_character_closure'),
    (Join-Path $output 'assets\model'),
    (Join-Path $output 'assets\animations'),
    (Join-Path $output 'assets\root_motion'),
    (Join-Path $output 'blender\actions'),
    (Join-Path $output 'reports'),
    (Join-Path $output 'work')
)) {
    New-Item -ItemType Directory -Force -Path $directory | Out-Null
}
$workspaceProfile = Join-Path $output 'source\character_profile.json'
Copy-Item -LiteralPath $profileFile -Destination $workspaceProfile -Force

if (-not $PythonPath) {
    $bundledPython = Join-Path $repoRoot 'runtime\python\python.exe'
    if (Test-Path -LiteralPath $bundledPython) { $PythonPath = $bundledPython }
}
if (-not $PythonPath) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        $PythonPath = & $launcher.Source -3 -c 'import sys; print(sys.executable)'
    }
}
if (-not $PythonPath) {
    $PythonPath = (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $PythonPath -or -not (Test-Path -LiteralPath $PythonPath)) {
    throw 'Python 3 was not found. Pass -PythonPath explicitly.'
}

function Invoke-PythonTool([string[]]$Arguments, [string]$FailureMessage) {
    & $PythonPath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$FailureMessage (exit code $LASTEXITCODE)"
    }
}

function Get-WorkspaceRelative([string]$Path) {
    if (-not $Path) { return $null }
    $baseUri = [Uri]::new(($output.TrimEnd('\') + '\'), [UriKind]::Absolute)
    $targetUri = [Uri]::new([IO.Path]::GetFullPath($Path), [UriKind]::Absolute)
    return [Uri]::UnescapeDataString($baseUri.MakeRelativeUri($targetUri).ToString()).Replace('\', '/')
}

$reports = Join-Path $output 'reports'
$work = Join-Path $output 'work'
$fingerprintPath = Join-Path $reports 'install_fingerprint.json'
if (-not ($Resume -and (Test-Path -LiteralPath $fingerprintPath))) {
    & (Join-Path $PSScriptRoot 'fingerprint_endfield_install.ps1') `
        -GameRoot $game -OutputPath $fingerprintPath | Out-Host
}
$fingerprint = Get-Content -LiteralPath $fingerprintPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($profile.build_id -and $fingerprint.build_id -ne $profile.build_id) {
    throw "Character profile build $($profile.build_id) does not match installed build $($fingerprint.build_id)"
}

$manifestNames = Join-Path $work 'manifest_names.txt'
[IO.File]::WriteAllText($manifestNames, "$($profile.manifest_vfs_name)`n", [Text.UTF8Encoding]::new($false))
$manifestOutput = Join-Path $output 'source\manifest'
$manifestExtractReport = Join-Path $manifestOutput 'extract_report.json'
$manifestOutputPath = Join-Path $manifestOutput ([string]$profile.manifest_vfs_name)
if (-not ($Resume -and (Test-Path -LiteralPath $manifestExtractReport) -and
    (Test-Path -LiteralPath $manifestOutputPath -PathType Leaf))) {
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\extract_vfs_files.py'),
        '--vfs', $vfs,
        '--all-groups',
        '--names', $manifestNames,
        '--output', $manifestOutput,
        '--preserve-paths',
        '--require-all'
    ) 'Manifest VFS extraction failed'
}
$manifestPath = Get-ChildItem -LiteralPath $manifestOutput -Recurse -File -Filter 'manifest.hgmmap' |
    Select-Object -First 1 -ExpandProperty FullName
if (-not $manifestPath) {
    throw "manifest.hgmmap was not extracted under $manifestOutput"
}

$hitReport = Join-Path $reports 'character_string_hits.json'
if (-not ($Resume -and (Test-Path -LiteralPath $hitReport))) {
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\find_vfs_bundle_strings.py'),
        '--vfs', $vfs,
        '--group', ([string]$profile.discovery.vfs_group),
        '--pattern', ([string]$profile.character_token),
        '--output', $hitReport
    ) 'Character VFS string scan failed'
}

$bundleMapReport = Join-Path $reports 'character_bundle_map.json'
$discoveredBundleList = Join-Path $work 'discovered_animation_bundles.txt'
if (-not ($Resume -and (Test-Path -LiteralPath $bundleMapReport) -and
    (Test-Path -LiteralPath $discoveredBundleList))) {
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\map_character_animation_bundles.py'),
        '--hit-report', $hitReport,
        '--character', ([string]$profile.character_token),
        '--output', $bundleMapReport,
        '--bundle-list', $discoveredBundleList
    ) 'Character Bundle mapping failed'
}
$bundleNames = @(
    @(Get-Content -LiteralPath $discoveredBundleList -Encoding UTF8)
    @($profile.discovery.bundle_overrides)
) | Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) } |
    ForEach-Object { [string]$_ } | Sort-Object -Unique
$animationBundleList = Join-Path $work 'animation_hierarchy_bundles.txt'
[IO.File]::WriteAllLines($animationBundleList, $bundleNames, [Text.UTF8Encoding]::new($false))

$animationBundles = Join-Path $output 'source\bundles\animation_hierarchy'
$animationExtractReport = Join-Path $animationBundles 'extract_report.json'
if (-not ($Resume -and (Test-Path -LiteralPath $animationExtractReport))) {
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\extract_vfs_files.py'),
        '--vfs', $vfs,
        '--all-groups',
        '--names', $animationBundleList,
        '--output', $animationBundles,
        '--require-all'
    ) 'Character animation/hierarchy Bundle extraction failed'
}

$modelBundles = Join-Path $output 'source\bundles\model_closure'
$modelExtractReport = Join-Path $modelBundles 'extract_report.json'
if (-not ($Resume -and (Test-Path -LiteralPath $modelExtractReport))) {
    $closureArgs = @{
        VfsPath = $vfs
        ManifestPath = $manifestPath
        BundleName = @($profile.model.bundle_seeds)
        OutputPath = $modelBundles
        WorkPath = (Join-Path $work 'model_manifest_closure')
    }
    if ($NoBuild) { $closureArgs.NoBuild = $true }
    & (Join-Path $PSScriptRoot 'extract_endfield_manifest_closure.ps1') @closureArgs
}

$modelOutput = Join-Path $output 'assets\model'
$modelFlowReport = Join-Path $modelOutput 'materialized_flow_report.json'
$reuseModelFlow = $false
if ($Resume -and (Test-Path -LiteralPath $modelFlowReport)) {
    $existingModelFlow = Get-Content -LiteralPath $modelFlowReport -Raw -Encoding UTF8 | ConvertFrom-Json
    $existingModelExport = if ($existingModelFlow.export_report -and
        (Test-Path -LiteralPath $existingModelFlow.export_report)) {
        Get-Content -LiteralPath $existingModelFlow.export_report -Raw -Encoding UTF8 | ConvertFrom-Json
    } else { $null }
    $reuseModelFlow = $existingModelFlow.schema -eq 'endfield-model-materialized-flow-v3' -and
        $existingModelExport.schema -eq 'endfield-model-export-v2' -and
        (-not $requiresHumanoidAvatar -or
            ($existingModelFlow.contracts.humanoid_avatar_exported -and
             $existingModelFlow.avatar_retarget -and
             (Test-Path -LiteralPath ([string]$existingModelFlow.avatar_retarget))))
}
if (-not $reuseModelFlow) {
    $modelArgs = @{
        BundlePath = $modelBundles
        OutputPath = $modelOutput
        RootName = [string]$profile.model.root_name
        PathId = [long]$profile.model.path_id
        BlenderPath = $BlenderPath
    }
    if ($NoBuild) { $modelArgs.NoBuild = $true }
    & (Join-Path $PSScriptRoot 'extract_endfield_model_materialized.ps1') @modelArgs
}
$modelFlow = Get-Content -LiteralPath $modelFlowReport -Raw -Encoding UTF8 | ConvertFrom-Json
if ($requiresHumanoidAvatar -and (-not $modelFlow.contracts.humanoid_avatar_exported -or
    -not $modelFlow.avatar_retarget -or
    -not (Test-Path -LiteralPath ([string]$modelFlow.avatar_retarget)))) {
    throw "Character model has no usable Humanoid Avatar sidecar. See $modelFlowReport"
}

$attachmentAssets = @()
foreach ($attachment in @($profile.attachments)) {
    $attachmentId = [string]$attachment.id
    if ($attachmentId -notmatch '^[a-z0-9][a-z0-9_-]*$' -or
        -not $attachment.root_name -or -not $attachment.bundle_seeds) {
        throw "Invalid attachment entry in character profile: $attachmentId"
    }
    $attachmentBundles = Join-Path $output ("source\bundles\attachments\{0}" -f $attachmentId)
    $attachmentOutput = Join-Path $output ("assets\attachments\{0}" -f $attachmentId)
    $attachmentWork = Join-Path $work ("attachments\{0}" -f $attachmentId)
    foreach ($directory in @($attachmentBundles, $attachmentOutput, $attachmentWork)) {
        New-Item -ItemType Directory -Force -Path $directory | Out-Null
    }
    $attachmentExtractReport = Join-Path $attachmentBundles 'extract_report.json'
    if (-not ($Resume -and (Test-Path -LiteralPath $attachmentExtractReport))) {
        $attachmentClosureArgs = @{
            VfsPath = $vfs
            ManifestPath = $manifestPath
            BundleName = @($attachment.bundle_seeds)
            OutputPath = $attachmentBundles
            WorkPath = (Join-Path $attachmentWork 'manifest_closure')
        }
        if ($NoBuild) { $attachmentClosureArgs.NoBuild = $true }
        & (Join-Path $PSScriptRoot 'extract_endfield_manifest_closure.ps1') @attachmentClosureArgs
    }
    $attachmentFlowReport = Join-Path $attachmentOutput 'materialized_flow_report.json'
    if (-not ($Resume -and (Test-Path -LiteralPath $attachmentFlowReport))) {
        $attachmentModelArgs = @{
            BundlePath = $attachmentBundles
            OutputPath = $attachmentOutput
            RootName = [string]$attachment.root_name
            PathId = [long]$attachment.path_id
            BlenderPath = $BlenderPath
        }
        if ($NoBuild) { $attachmentModelArgs.NoBuild = $true }
        & (Join-Path $PSScriptRoot 'extract_endfield_model_materialized.ps1') @attachmentModelArgs
    }
    $attachmentFlow = Get-Content -LiteralPath $attachmentFlowReport -Raw -Encoding UTF8 | ConvertFrom-Json
    $attachmentAssets += [ordered]@{
        id = $attachmentId
        display_name = if ($attachment.display_name) { [string]$attachment.display_name } else { $attachmentId }
        root_name = [string]$attachment.root_name
        path_id = [long]$attachment.path_id
        animation_prefixes = @($attachment.animation_prefixes)
        bundle_directory = Get-WorkspaceRelative $attachmentBundles
        bundle_count = @(Get-ChildItem -LiteralPath $attachmentBundles -File -Filter '*.ab').Count
        extraction_report = Get-WorkspaceRelative $attachmentExtractReport
        fbx = Get-WorkspaceRelative $attachmentFlow.fbx
        blend = Get-WorkspaceRelative $attachmentFlow.blend
        material_properties = Get-WorkspaceRelative $attachmentFlow.material_properties
        report = Get-WorkspaceRelative $attachmentFlowReport
        material_count = [int]$attachmentFlow.contracts.material_count
    }
}

$animationOutput = Join-Path $output 'assets\animations'
$animationExportReport = Join-Path $reports 'animation_export.json'
if (-not ($Resume -and (Test-Path -LiteralPath $animationExportReport))) {
    & (Join-Path $PSScriptRoot 'export_endfield_character.ps1') `
        -BundlePath $animationBundles `
        -AdditionalBundlePath $modelBundles `
        -OutputPath $animationOutput `
        -CharacterToken ([string]$profile.character_token) `
        -ClipExcludeRegex $clipExcludeRegex `
        -ReportPath $animationExportReport
}
$animationExport = Get-Content -LiteralPath $animationExportReport -Raw -Encoding UTF8 | ConvertFrom-Json
if ($animationExport.failed_clip_count -ne 0 -or
    $animationExport.exported_clip_count -ne $animationExport.selected_clip_count) {
    throw "Character animation export is incomplete. See $animationExportReport"
}

$pathAuditReport = Join-Path $reports 'animation_path_audit.json'
$reusePathAudit = $false
if ($Resume -and (Test-Path -LiteralPath $pathAuditReport)) {
    $existingPathAudit = Get-Content -LiteralPath $pathAuditReport -Raw -Encoding UTF8 | ConvertFrom-Json
    $reusePathAudit = $existingPathAudit.schema -eq 'endfield-animation-path-audit-v2'
}
if (-not $reusePathAudit) {
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\audit_animation_paths.py'),
        $animationOutput,
        '--output', $pathAuditReport
    ) 'Animation path audit failed'
}

$rootMotionReport = $null
$animationGraphReport = $null
$animationGraphBaseReport = $null
$runtimeOwnerReport = $null
$runtimeCabIndexReport = $null
$externalBundleMapReport = $null
$runtimeExternal = Join-Path $output 'source\bundles\runtime_character_closure'
$componentReports = @()
if (-not $SkipRuntimeAudits) {
    $rootMotionReport = Join-Path $reports 'root_motion.json'
    $animationGraphBaseReport = Join-Path $reports 'animation_graph_base.json'
    $reuseBaseGraph = $false
    if ($Resume -and (Test-Path -LiteralPath $animationGraphBaseReport)) {
        $existingBaseGraph = Get-Content -LiteralPath $animationGraphBaseReport -Raw -Encoding UTF8 | ConvertFrom-Json
        $expectedBaseInputs = @([IO.Path]::GetFullPath($animationBundles), [IO.Path]::GetFullPath($modelBundles))
        $actualBaseInputs = @($existingBaseGraph.inputs | ForEach-Object { [IO.Path]::GetFullPath([string]$_) })
        $reuseBaseGraph = $existingBaseGraph.schema -eq 'endfield-animation-graph-v4' -and
            [string]$existingBaseGraph.clip_exclude_regex -eq $clipExcludeRegex -and
            $actualBaseInputs.Count -eq $expectedBaseInputs.Count -and
            @(Compare-Object $expectedBaseInputs $actualBaseInputs).Count -eq 0
    }
    if (-not $reuseBaseGraph) {
        & (Join-Path $PSScriptRoot 'audit_endfield_animation_graph.ps1') `
            -BundlePath $animationBundles `
            -AdditionalBundlePath $modelBundles `
            -ReportPath $animationGraphBaseReport `
            -ClipRegex ([string]$profile.runtime.clip_regex) `
            -ClipExcludeRegex $clipExcludeRegex
    }

    $runtimeOwnerReport = Join-Path $reports 'runtime_character_owners.json'
    $runtimeOwnerList = Join-Path $work 'runtime_character_owner_bundles.txt'
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\select_endfield_runtime_owner_bundles.py'),
        '--graph-report', $animationGraphBaseReport,
        '--output', $runtimeOwnerReport,
        '--bundle-list', $runtimeOwnerList
    ) 'Runtime external owner Bundle selection failed'
    $runtimeOwners = Get-Content -LiteralPath $runtimeOwnerReport -Raw -Encoding UTF8 | ConvertFrom-Json
    $runtimeExtractReport = Join-Path $runtimeExternal 'extract_report.json'
    $runtimeCabIndexReport = Join-Path $reports 'runtime_character_cab_index.json'
    $externalBundleMapReport = Join-Path $reports 'runtime_character_bundle_map.json'
    $externalBundleList = Join-Path $work 'runtime_character_target_bundles.txt'
    if ([int]$runtimeOwners.selected_bundle_count -gt 0) {
        $reuseRuntimeClosure = $Resume -and
            (Test-Path -LiteralPath $runtimeExtractReport) -and
            (Test-Path -LiteralPath $runtimeCabIndexReport) -and
            (Test-Path -LiteralPath $externalBundleMapReport)
        if (-not $reuseRuntimeClosure) {
            $runtimeClosureArgs = @{
                VfsPath = $vfs
                ManifestPath = $manifestPath
                BundleName = @(Get-Content -LiteralPath $runtimeOwnerList -Encoding UTF8)
                OutputPath = $runtimeExternal
                WorkPath = (Join-Path $work 'runtime_character_manifest_closure')
            }
            if ($NoBuild) { $runtimeClosureArgs.NoBuild = $true }
            & (Join-Path $PSScriptRoot 'extract_endfield_manifest_closure.ps1') @runtimeClosureArgs

            $cabIndexArgs = @{
                BundlePath = $runtimeExternal
                ReportPath = $runtimeCabIndexReport
            }
            if ($NoBuild) { $cabIndexArgs.NoBuild = $true }
            & (Join-Path $PSScriptRoot 'index_endfield_cabs.ps1') @cabIndexArgs
            Invoke-PythonTool @(
                (Join-Path $repoRoot 'scripts\map_endfield_external_bundle_refs.py'),
                '--graph-report', $animationGraphBaseReport,
                '--cab-index', $runtimeCabIndexReport,
                '--output', $externalBundleMapReport,
                '--bundle-list', $externalBundleList
            ) 'Runtime external CAB mapping failed'
        }
    }

    $animationGraphReport = Join-Path $reports 'animation_graph.json'
    $runtimeBundleCount = @(Get-ChildItem -LiteralPath $runtimeExternal -File -Filter '*.ab').Count
    if ($runtimeBundleCount -eq 0) {
        Copy-Item -LiteralPath $animationGraphBaseReport -Destination $animationGraphReport -Force
    } else {
        $reuseAnimationGraph = $false
        if ($Resume -and (Test-Path -LiteralPath $animationGraphReport)) {
            $existingAnimationGraph = Get-Content -LiteralPath $animationGraphReport -Raw -Encoding UTF8 | ConvertFrom-Json
            $expectedGraphInputs = @(
                [IO.Path]::GetFullPath($animationBundles),
                [IO.Path]::GetFullPath($modelBundles),
                [IO.Path]::GetFullPath($runtimeExternal)
            )
            $actualGraphInputs = @($existingAnimationGraph.inputs | ForEach-Object { [IO.Path]::GetFullPath([string]$_) })
            $reuseAnimationGraph = $existingAnimationGraph.schema -eq 'endfield-animation-graph-v4' -and
                [string]$existingAnimationGraph.clip_exclude_regex -eq $clipExcludeRegex -and
                $actualGraphInputs.Count -eq $expectedGraphInputs.Count -and
                @(Compare-Object $expectedGraphInputs $actualGraphInputs).Count -eq 0
        }
        if (-not $reuseAnimationGraph) {
            & (Join-Path $PSScriptRoot 'audit_endfield_animation_graph.ps1') `
                -BundlePath $animationBundles `
                -AdditionalBundlePath @($modelBundles, $runtimeExternal) `
                -ReportPath $animationGraphReport `
                -ClipRegex ([string]$profile.runtime.clip_regex) `
                -ClipExcludeRegex $clipExcludeRegex
        }
    }
    foreach ($query in @($profile.runtime.component_queries)) {
        $componentReport = Join-Path $reports ("components_{0}.json" -f $query.id)
        if (-not ($Resume -and (Test-Path -LiteralPath $componentReport))) {
            & (Join-Path $PSScriptRoot 'inventory_endfield_components.ps1') `
                -BundlePath $animationBundles `
                -ReportPath $componentReport `
                -HostRegex ([string]$query.host_regex)
        }
        $componentReports += $componentReport
    }
}

$animationInputs = @($animationBundles, $modelBundles)
if (@(Get-ChildItem -LiteralPath $runtimeExternal -File -Filter '*.ab').Count -gt 0) {
    $animationInputs += $runtimeExternal
}
$expectedAnimationInputs = @($animationInputs | ForEach-Object { [IO.Path]::GetFullPath($_) })
$actualAnimationInputs = @($animationExport.inputs |
    Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) } |
    ForEach-Object { [IO.Path]::GetFullPath([string]$_) })
$refreshAnimationExport = $animationExport.schema -ne 'endfield-animation-export-v3' -or
    [string]$animationExport.clip_exclude_regex -ne $clipExcludeRegex -or
    $actualAnimationInputs.Count -ne $expectedAnimationInputs.Count -or
    @(Compare-Object $expectedAnimationInputs $actualAnimationInputs).Count -ne 0
if ($refreshAnimationExport) {
    & (Join-Path $PSScriptRoot 'export_endfield_character.ps1') `
        -BundlePath $animationBundles `
        -AdditionalBundlePath @($animationInputs | Select-Object -Skip 1) `
        -OutputPath $animationOutput `
        -CharacterToken ([string]$profile.character_token) `
        -ClipExcludeRegex $clipExcludeRegex `
        -ReportPath $animationExportReport
    $animationExport = Get-Content -LiteralPath $animationExportReport -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($animationExport.failed_clip_count -ne 0 -or
        $animationExport.exported_clip_count -ne $animationExport.selected_clip_count) {
        throw "Character animation export is incomplete. See $animationExportReport"
    }
    Invoke-PythonTool @(
        (Join-Path $repoRoot 'scripts\audit_animation_paths.py'),
        $animationOutput,
        '--output', $pathAuditReport
    ) 'Animation path audit failed after runtime closure'
} else {
    $currentPathAudit = Get-Content -LiteralPath $pathAuditReport -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($currentPathAudit.schema -ne 'endfield-animation-path-audit-v2' -or
        [int]$currentPathAudit.animation_file_count -ne [int]$animationExport.exported_clip_count) {
        Invoke-PythonTool @(
            (Join-Path $repoRoot 'scripts\audit_animation_paths.py'),
            $animationOutput,
            '--output', $pathAuditReport
        ) 'Animation path audit did not cover the complete runtime closure export'
    }
}

if ($rootMotionReport) {
    $reuseRootMotion = $false
    if ($Resume -and (Test-Path -LiteralPath $rootMotionReport)) {
        $existingRootMotion = Get-Content -LiteralPath $rootMotionReport -Raw -Encoding UTF8 | ConvertFrom-Json
        $actualRootMotionInputs = @($existingRootMotion.inputs |
            Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) } |
            ForEach-Object { [IO.Path]::GetFullPath([string]$_) })
        $reuseRootMotion = $existingRootMotion.schema -eq 'endfield-root-motion-audit-v3' -and
            [string]$existingRootMotion.clip_exclude_regex -eq $clipExcludeRegex -and
            $actualRootMotionInputs.Count -eq $expectedAnimationInputs.Count -and
            @(Compare-Object $expectedAnimationInputs $actualRootMotionInputs).Count -eq 0
    }
    if (-not $reuseRootMotion) {
        & (Join-Path $PSScriptRoot 'audit_endfield_root_motion.ps1') `
            -BundlePath $animationBundles `
            -AdditionalBundlePath @($animationInputs | Select-Object -Skip 1) `
            -OutputPath (Join-Path $output 'assets\root_motion') `
            -ReportPath $rootMotionReport `
            -ClipRegex ([string]$profile.runtime.clip_regex) `
            -ClipExcludeRegex $clipExcludeRegex
    }
}

$compatibilityReport = $null
if ($AuditBlenderCompatibility) {
    $compatibilityReport = Join-Path $reports 'blender_animation_compatibility.json'
    if (-not ($Resume -and (Test-Path -LiteralPath $compatibilityReport))) {
        & (Join-Path $PSScriptRoot 'audit_endfield_blender_animation_compatibility.ps1') `
            -FbxPath $modelFlow.fbx `
            -AnimationPath $animationOutput `
            -AnimationExportReportPath $animationExportReport `
            -MaterialsReportPath $modelFlow.material_properties `
            -BlenderPath $BlenderPath `
            -ReportPath $compatibilityReport
    }
}

$selectedAction = $null
if ($AnimationName) {
    $matches = @($animationExport.exports | Where-Object { $_.m_Name -eq $AnimationName })
    if ($matches.Count -ne 1) {
        throw "AnimationName must match exactly one exported clip; name=$AnimationName matches=$($matches.Count)"
    }
    $safeName = [regex]::Replace($AnimationName, '[<>:"/\\|?*\x00-\x1f]', '_').TrimEnd(' ', '.')
    $actionReport = Join-Path $reports ("blender_action_{0}.json" -f $safeName)
    $actionBlend = Join-Path $output ("blender\actions\{0}.blend" -f $safeName)
    & (Join-Path $PSScriptRoot 'validate_endfield_blender_retarget.ps1') `
        -FbxPath $modelFlow.fbx `
        -AnimationPath $matches[0].output `
        -MaterialsReportPath $modelFlow.material_properties `
        -BlenderPath $BlenderPath `
        -ReportPath $actionReport `
        -BlendOutput $actionBlend
    $selectedAction = [ordered]@{
        name = $AnimationName
        source = Get-WorkspaceRelative $matches[0].output
        blend = Get-WorkspaceRelative $actionBlend
        report = Get-WorkspaceRelative $actionReport
    }
}

$pathAudit = Get-Content -LiteralPath $pathAuditReport -Raw -Encoding UTF8 | ConvertFrom-Json
$bundleMap = Get-Content -LiteralPath $bundleMapReport -Raw -Encoding UTF8 | ConvertFrom-Json
$animationGraph = if ($animationGraphReport) {
    Get-Content -LiteralPath $animationGraphReport -Raw -Encoding UTF8 | ConvertFrom-Json
} else { $null }
$componentTypeCounts = [ordered]@{}
$componentCount = 0
foreach ($componentReport in $componentReports) {
    $componentDocument = Get-Content -LiteralPath $componentReport -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($component in @($componentDocument.matched_behaviours)) {
        $componentCount++
        $typeName = if ($component.InferredType) { [string]$component.InferredType } else { 'Unknown' }
        if (-not $componentTypeCounts.Contains($typeName)) { $componentTypeCounts[$typeName] = 0 }
        $componentTypeCounts[$typeName] = [int]$componentTypeCounts[$typeName] + 1
    }
}
$rootMotion = if ($rootMotionReport) {
    Get-Content -LiteralPath $rootMotionReport -Raw -Encoding UTF8 | ConvertFrom-Json
} else { $null }
$workspace = [ordered]@{
    schema = 'endfield-character-workspace-v1'
    version = 1
    character = [ordered]@{
        id = [string]$profile.character_id
        display_name = [string]$profile.display_name
        token = [string]$profile.character_token
        build_id = [string]$fingerprint.build_id
        model_root_name = [string]$profile.model.root_name
        model_path_id = [long]$profile.model.path_id
    }
    source = [ordered]@{
        game_root = $game
        profile = Get-WorkspaceRelative $workspaceProfile
        install_fingerprint = Get-WorkspaceRelative $fingerprintPath
        manifest = Get-WorkspaceRelative $manifestPath
    }
    bundles = [ordered]@{
        animation_hierarchy = [ordered]@{
            directory = Get-WorkspaceRelative $animationBundles
            discovered_count = [int]$bundleMap.selected_bundle_count
            profile_override_count = @($profile.discovery.bundle_overrides).Count
            extracted_count = @(Get-ChildItem -LiteralPath $animationBundles -File -Filter '*.ab').Count
            map_report = Get-WorkspaceRelative $bundleMapReport
            extraction_report = Get-WorkspaceRelative $animationExtractReport
        }
        model_closure = [ordered]@{
            directory = Get-WorkspaceRelative $modelBundles
            extracted_count = @(Get-ChildItem -LiteralPath $modelBundles -File -Filter '*.ab').Count
            extraction_report = Get-WorkspaceRelative $modelExtractReport
        }
        runtime_character = if ($animationGraphReport) { [ordered]@{
            directory = Get-WorkspaceRelative $runtimeExternal
            extracted_count = @(Get-ChildItem -LiteralPath $runtimeExternal -File -Filter '*.ab').Count
            owner_report = Get-WorkspaceRelative $runtimeOwnerReport
            cab_index = if (Test-Path -LiteralPath $runtimeCabIndexReport) {
                Get-WorkspaceRelative $runtimeCabIndexReport
            } else { $null }
            bundle_map = if (Test-Path -LiteralPath $externalBundleMapReport) {
                Get-WorkspaceRelative $externalBundleMapReport
            } else { $null }
            extraction_report = if (Test-Path -LiteralPath (Join-Path $runtimeExternal 'extract_report.json')) {
                Get-WorkspaceRelative (Join-Path $runtimeExternal 'extract_report.json')
            } else { $null }
        } } else { $null }
    }
    assets = [ordered]@{
        model = [ordered]@{
            fbx = Get-WorkspaceRelative $modelFlow.fbx
            blend = Get-WorkspaceRelative $modelFlow.blend
            material_properties = Get-WorkspaceRelative $modelFlow.material_properties
            avatar_retarget = Get-WorkspaceRelative $modelFlow.avatar_retarget
            avatar_human_bone_count = [int]$modelFlow.avatar_human_bone_count
            report = Get-WorkspaceRelative $modelFlowReport
            material_count = [int]$modelFlow.contracts.material_count
            texture_count = [int](Get-Content -LiteralPath $modelFlow.export_report -Raw -Encoding UTF8 | ConvertFrom-Json).texture_count
            base_color_connected = [int]$modelFlow.contracts.base_color_connected
        }
        attachments = @($attachmentAssets)
        animations = [ordered]@{
            directory = Get-WorkspaceRelative $animationOutput
            report = Get-WorkspaceRelative $animationExportReport
            clip_count = [int]$animationExport.exported_clip_count
            excluded_effect_clip_count = [int]$animationExport.excluded_clip_count
            path_audit = Get-WorkspaceRelative $pathAuditReport
            unknown_path_file_count = [int]$pathAudit.unknown_path_file_count
            nonfinite_value_file_count = [int]$pathAudit.nonfinite_value_file_count
        }
        root_motion = if ($rootMotionReport) { [ordered]@{
            directory = Get-WorkspaceRelative (Join-Path $output 'assets\root_motion')
            report = Get-WorkspaceRelative $rootMotionReport
            clip_count = if ($rootMotion) { [int]$rootMotion.selected_clip_count } else { 0 }
            mapped_clip_count = if ($rootMotion) { [int]$rootMotion.mapped_layout_count } else { 0 }
        } } else { $null }
    }
    runtime = [ordered]@{
        animation_graph_base = Get-WorkspaceRelative $animationGraphBaseReport
        animation_graph = Get-WorkspaceRelative $animationGraphReport
        unresolved_reference_count = if ($animationGraph) { [int]$animationGraph.unresolved_reference_count } else { $null }
        character_unresolved_reference_count = if ($animationGraph) {
            [int]$animationGraph.character_unresolved_reference_count
        } else { $null }
        timeline_binding_count = if ($animationGraph) {
            @($animationGraph.matching_mono_behaviours | Where-Object {
                $_.inferred_type -eq 'UnityEngine.Timeline.AnimationPlayableAsset'
            }).Count
        } else { 0 }
        graph_behaviour_count = if ($animationGraph) {
            [int]$animationGraph.matching_mono_behaviour_count
        } else { 0 }
        component_count = $componentCount
        component_type_counts = $componentTypeCounts
        component_reports = @($componentReports | ForEach-Object { Get-WorkspaceRelative $_ })
    }
    blender = [ordered]@{
        compatibility_report = Get-WorkspaceRelative $compatibilityReport
        materialized_action = $selectedAction
        action_mode = 'on-demand'
        working_directory = 'blender'
        body_working_blend = 'blender/body.blend'
        working_blends_created_on_first_open = $true
    }
    animation_support = [ordered]@{
        state = 'partial'
        supported = @(
            'main_skeleton_transform',
            'humanoid_muscle',
            'basic_twist_helper_bones'
        )
        preserved_unresolved = @('unknown_auxiliary_bones')
        not_reconstructed = @(
            'ik_control_rig',
            'lookat_solver',
            'mc1_dynamics',
            'timeline_orchestration'
        )
    }
    contracts = [ordered]@{
        profile_build_matches = ($fingerprint.build_id -eq $profile.build_id)
        animation_export_complete = ($animationExport.failed_clip_count -eq 0 -and
            $animationExport.exported_clip_count -eq $animationExport.selected_clip_count)
        effects_excluded_from_character_actions = ([int]$animationExport.excluded_clip_count -gt 0 -and
            @($animationExport.exports | Where-Object {
                [string]$_.m_Name -match $clipExcludeRegex
            }).Count -eq 0)
        animation_paths_resolved = ($pathAudit.unknown_path_file_count -eq 0)
        animation_values_finite = ($pathAudit.nonfinite_value_file_count -eq 0)
        model_materialized = [bool]$modelFlow.contracts.reopened_blend
        humanoid_avatar_required = $requiresHumanoidAvatar
        humanoid_avatar_available = [bool]$modelFlow.contracts.humanoid_avatar_exported
        missing_texture_file_count = [int]$modelFlow.contracts.missing_texture_file_count
        attachment_target_count = $attachmentAssets.Count
        attachments_materialized = @($attachmentAssets).Count -eq @($profile.attachments).Count
        character_runtime_references_resolved = if ($animationGraph) {
            [int]$animationGraph.character_unresolved_reference_count -eq 0
        } else { $null }
        batch_action_blends_generated = $false
    }
    known_limitations = @($profile.known_limitations)
}
$workspacePath = Join-Path $output 'workspace.json'
$workspaceTemp = "$workspacePath.tmp"
[IO.File]::WriteAllText(
    $workspaceTemp,
    ($workspace | ConvertTo-Json -Depth 12),
    [Text.UTF8Encoding]::new($false)
)
Move-Item -LiteralPath $workspaceTemp -Destination $workspacePath -Force

$manifestLines = @(
    "# Endfield character workspace: $($profile.display_name)",
    '',
    "- Build: ``$($fingerprint.build_id)``",
    "- Profile: ``$(Get-WorkspaceRelative $profileFile)``",
    "- Animation/hierarchy bundles: $(@(Get-ChildItem -LiteralPath $animationBundles -File -Filter '*.ab').Count)",
    "- Model closure bundles: $(@(Get-ChildItem -LiteralPath $modelBundles -File -Filter '*.ab').Count)",
    "- Character runtime closure bundles: $(@(Get-ChildItem -LiteralPath $runtimeExternal -File -Filter '*.ab').Count)",
    "- Model materials/textures: $($modelFlow.contracts.material_count)/$((Get-Content -LiteralPath $modelFlow.export_report -Raw -Encoding UTF8 | ConvertFrom-Json).texture_count)",
    "- Humanoid Avatar bones: $($modelFlow.avatar_human_bone_count)",
    "- Materialized attachment targets: $($attachmentAssets.Count)",
    "- Exported clips: $($animationExport.exported_clip_count)",
    "- Excluded EffectAnimation clips: $($animationExport.excluded_clip_count)",
    "- Character-scoped unresolved runtime references: $(if ($animationGraph) { $animationGraph.character_unresolved_reference_count } else { 'not audited' })",
    "- Blender actions: on-demand; no batch ``.blend`` generation",
    "- Blender working copy: ``blender/body.blend`` (created on first open; preserved by Resume)",
    '',
    '## Known limitations',
    ''
)
$manifestLines += @($profile.known_limitations | ForEach-Object { "- $_" })
[IO.File]::WriteAllLines(
    (Join-Path $output 'manifest.md'),
    $manifestLines,
    [Text.UTF8Encoding]::new($false)
)

Write-Host "Created Endfield character workspace; character=$($profile.character_id) clips=$($animationExport.exported_clip_count) workspace=$workspacePath"
