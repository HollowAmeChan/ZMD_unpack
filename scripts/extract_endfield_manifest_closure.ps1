[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$VfsPath,

    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,

    [Parameter(Mandatory = $true)]
    [string[]]$BundleName,

    [Parameter(Mandatory = $true)]
    [string]$OutputPath,

    [ValidateSet('dependencies', 'direct-dependencies', 'direct-reverse-dependencies')]
    [string]$Relation = 'dependencies',

    [string]$WorkPath,

    [string]$PythonPath,

    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = $PythonPath
if (-not $python) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        $python = & $launcher.Source -3 -c 'import sys; print(sys.executable)'
    }
}
if (-not $python) {
    $python = (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $python -or -not (Test-Path -LiteralPath $python)) {
    throw 'Python 3 was not found. Pass through a shell where python or py is available.'
}

$resolvedVfs = (Resolve-Path -LiteralPath $VfsPath).Path
$resolvedManifest = (Resolve-Path -LiteralPath $ManifestPath).Path
$resolvedOutput = [IO.Path]::GetFullPath($OutputPath)
if (Test-Path -LiteralPath $resolvedOutput) {
    $existingOutput = Get-ChildItem -LiteralPath $resolvedOutput -Force | Select-Object -First 1
    if ($existingOutput) {
        throw "OutputPath must be absent or empty to prevent stale Bundle contamination: $resolvedOutput"
    }
}
if (-not $WorkPath) {
    $WorkPath = Join-Path $resolvedOutput '_manifest_work'
}
$resolvedWork = [IO.Path]::GetFullPath($WorkPath)
New-Item -ItemType Directory -Force -Path $resolvedWork | Out-Null

$decompressed = Join-Path $resolvedWork 'manifest.decompressed.bin'
$queryReport = Join-Path $resolvedWork 'bundle_dependencies.json'
$pathList = Join-Path $resolvedWork 'bundle_paths.txt'
$manifestProject = Join-Path $repoRoot 'tools\ManifestProbe\ManifestProbe.csproj'
$packagedTool = Join-Path $repoRoot 'runtime\tools\ManifestProbe\ManifestProbe.exe'
if (-not (Test-Path -LiteralPath $packagedTool) -and -not $NoBuild) {
    dotnet build $manifestProject -c Release --no-restore
    if ($LASTEXITCODE -ne 0) { throw "ManifestProbe build failed with exit code $LASTEXITCODE" }
}
$manifestTool = Join-Path $repoRoot 'tools\ManifestProbe\bin\Release\net10.0\ManifestProbe.dll'
if (-not (Test-Path -LiteralPath $packagedTool) -and -not (Test-Path -LiteralPath $manifestTool)) {
    throw "ManifestProbe was not produced: $manifestTool"
}

foreach ($stale in @($decompressed, $queryReport, $pathList)) {
    if (Test-Path -LiteralPath $stale) {
        Remove-Item -LiteralPath $stale -Force
    }
}
if (Test-Path -LiteralPath $packagedTool) { & $packagedTool $resolvedManifest $decompressed } else { dotnet $manifestTool $resolvedManifest $decompressed }
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $decompressed)) {
    throw "Manifest decompression failed with exit code $LASTEXITCODE"
}

$queryArguments = @(
    (Join-Path $repoRoot 'scripts\query_endfield_manifest.py'),
    $decompressed,
    '--relation', $Relation,
    '--json-out', $queryReport,
    '--paths-out', $pathList
)
foreach ($name in $BundleName) {
    $queryArguments += @('--bundle', $name)
}
& $python @queryArguments
if ($LASTEXITCODE -ne 0) { throw "Manifest query failed with exit code $LASTEXITCODE" }

& $python (Join-Path $repoRoot 'scripts\extract_vfs_files.py') `
    --vfs $resolvedVfs `
    --all-groups `
    --names $pathList `
    --output $resolvedOutput `
    --require-all
if ($LASTEXITCODE -ne 0) { throw "Manifest closure extraction failed with exit code $LASTEXITCODE" }

$query = Get-Content -LiteralPath $queryReport -Raw | ConvertFrom-Json
$extract = Get-Content -LiteralPath (Join-Path $resolvedOutput 'extract_report.json') -Raw | ConvertFrom-Json
Write-Host "Extracted manifest closure; selected=$($query.selected_count) outputs=$($extract.unique_outputs) missing=$($extract.missing.Count) output=$resolvedOutput"
