[CmdletBinding()]
param(
    [string]$ImporterRoot,
    [string]$OutputPath
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $ImporterRoot) {
    $ImporterRoot = Join-Path $repoRoot 'work\upstream\RuriRipperImporter'
}
$importer = (Resolve-Path -LiteralPath $ImporterRoot).Path
if (-not (Test-Path -LiteralPath (Join-Path $importer '.git')) -or
    -not (Test-Path -LiteralPath (Join-Path $importer '__init__.py'))) {
    throw 'The locked RuriRipperImporter checkout is missing. Run .\endfield.ps1 setup.'
}
if (-not $OutputPath) {
    $OutputPath = Join-Path $repoRoot 'dist\endfield-character-workspace.zip'
} elseif (-not [IO.Path]::IsPathRooted($OutputPath)) {
    $OutputPath = Join-Path $repoRoot $OutputPath
}
$output = [IO.Path]::GetFullPath($OutputPath)
$stagingRoot = Join-Path $repoRoot 'work\addon-package'
$packageRoot = Join-Path $stagingRoot 'endfield_character_workspace'
$vendorRoot = Join-Path $packageRoot '_vendor\RuriRipperImporter'
$importerArchive = Join-Path $stagingRoot 'importer.zip'

if (Test-Path -LiteralPath $stagingRoot) {
    $resolvedStaging = [IO.Path]::GetFullPath($stagingRoot)
    $resolvedWork = [IO.Path]::GetFullPath((Join-Path $repoRoot 'work'))
    if (-not $resolvedStaging.StartsWith($resolvedWork + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "Unsafe package staging path: $resolvedStaging"
    }
    [IO.Directory]::Delete($resolvedStaging, $true)
}
New-Item -ItemType Directory -Force -Path $packageRoot, $vendorRoot | Out-Null
Copy-Item -LiteralPath (Join-Path $repoRoot 'blender_addons\endfield_character_workspace\__init__.py') -Destination $packageRoot
Copy-Item -LiteralPath (Join-Path $repoRoot 'blender_addons\endfield_character_workspace\workspace.py') -Destination $packageRoot
Copy-Item -LiteralPath (Join-Path $repoRoot 'blender_addons\endfield_character_workspace\README.md') -Destination $packageRoot

git -C $importer archive --format=zip --output=$importerArchive HEAD
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $importerArchive)) {
    throw 'Could not archive RuriRipperImporter.'
}
Expand-Archive -LiteralPath $importerArchive -DestinationPath $vendorRoot
Remove-Item -LiteralPath $importerArchive -Force

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $output) | Out-Null
if (Test-Path -LiteralPath $output) { Remove-Item -LiteralPath $output -Force }
Compress-Archive -LiteralPath $packageRoot -DestinationPath $output -CompressionLevel Optimal
$hash = (Get-FileHash -LiteralPath $output -Algorithm SHA256).Hash
$archive = [IO.Compression.ZipFile]::OpenRead($output)
try { $entryCount = $archive.Entries.Count }
finally { $archive.Dispose() }
Write-Host "Blender add-on: $output" -ForegroundColor Green
Write-Host "Entries: $entryCount"
Write-Host "SHA256: $hash"
