[CmdletBinding()]
param(
    [string]$ArchivePath,
    [switch]$SkipHashCheck,
    [switch]$NoRestore
)

$ErrorActionPreference = 'Stop'
$animeCommit = '1fbe5a570976d1f05db514993b4e1697e43cfa5d'
$animeArchiveSha256 = '32A8EAD9E62A6F91936D84D41F4933C825C400909BA408AAFE135A632D9C4711'
$animeArchiveUrl = "https://codeload.github.com/EIHRTeam/AnimeStudio/zip/$animeCommit"
$ruriCommit = '3c7b4292dba07fe98b965cb02577e3b06c97bfeb'
$ruriUrl = 'https://github.com/FractalTools/Ruri.RipperHook.git'

$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$upstreamRoot = Join-Path $repoRoot 'work\upstream'
$extractRoot = Join-Path $upstreamRoot 'AnimeStudio-EIHR'
$sourceRoot = Join-Path $extractRoot "AnimeStudio-$animeCommit"
$ruriRoot = Join-Path $upstreamRoot 'Ruri.RipperHook'
$aclPatchPath = Join-Path $repoRoot 'patches\animestudio-endfield-acl.patch'
$pathsPatchPath = Join-Path $repoRoot 'patches\animestudio-endfield-paths.patch'
$shaderPatchPath = Join-Path $repoRoot 'patches\animestudio-endfield-shader-metadata.patch'

New-Item -ItemType Directory -Force -Path $upstreamRoot | Out-Null
if (-not $ArchivePath) {
    $ArchivePath = Join-Path $upstreamRoot 'AnimeStudio-EIHR.zip'
}
if (-not (Test-Path -LiteralPath $ArchivePath)) {
    Invoke-WebRequest -Uri $animeArchiveUrl -OutFile $ArchivePath
}

if (-not $SkipHashCheck) {
    $actualHash = (Get-FileHash -LiteralPath $ArchivePath -Algorithm SHA256).Hash
    if ($actualHash -ne $animeArchiveSha256) {
        throw "AnimeStudio archive hash mismatch. Expected $animeArchiveSha256, got $actualHash"
    }
}

if (-not (Test-Path -LiteralPath $sourceRoot)) {
    New-Item -ItemType Directory -Force -Path $extractRoot | Out-Null
    Expand-Archive -LiteralPath $ArchivePath -DestinationPath $extractRoot
}

if (-not (Test-Path -LiteralPath (Join-Path $ruriRoot 'Source\Ruri.ACL\Ruri.ACL.csproj'))) {
    git clone --filter=blob:none --no-checkout $ruriUrl $ruriRoot
    if ($LASTEXITCODE -ne 0) { throw "Ruri clone failed with exit code $LASTEXITCODE" }
    git -C $ruriRoot checkout $ruriCommit
    if ($LASTEXITCODE -ne 0) { throw "Ruri checkout failed with exit code $LASTEXITCODE" }
}

$actualRuriCommit = (git -C $ruriRoot rev-parse HEAD).Trim()
if ($actualRuriCommit -ne $ruriCommit) {
    throw "Ruri commit mismatch. Expected $ruriCommit, got $actualRuriCommit"
}

$converter = Join-Path $sourceRoot 'AnimeStudio.Utility\YAML\AnimationClipConverter.cs'
$alreadyPatched = Select-String -LiteralPath $converter -SimpleMatch 'DecodeEndfieldAclBuffer' -Quiet
if (-not $alreadyPatched) {
    # Windows PowerShell 5 lacks System.IO.Path.GetRelativePath; the layout is pinned below work/upstream.
    $relativeSource = "work/upstream/AnimeStudio-EIHR/AnimeStudio-$animeCommit"
    git -C $repoRoot apply --check --ignore-space-change --ignore-whitespace --directory=$relativeSource $aclPatchPath
    if ($LASTEXITCODE -ne 0) { throw 'AnimeStudio Endfield patch preflight failed.' }
    git -C $repoRoot apply --ignore-space-change --ignore-whitespace --directory=$relativeSource $aclPatchPath
    if ($LASTEXITCODE -ne 0) { throw 'AnimeStudio Endfield patch failed.' }
}

$extensions = Join-Path $sourceRoot 'AnimeStudio.Utility\YAML\AnimationClipExtensions.cs'
$pathsAlreadyPatched = Select-String -LiteralPath $extensions -SimpleMatch 'GlobalTosCache' -Quiet
if (-not $pathsAlreadyPatched) {
    $relativeSource = "work/upstream/AnimeStudio-EIHR/AnimeStudio-$animeCommit"
    git -C $repoRoot apply --check --ignore-space-change --ignore-whitespace --directory=$relativeSource $pathsPatchPath
    if ($LASTEXITCODE -ne 0) { throw 'AnimeStudio Endfield path patch preflight failed.' }
    git -C $repoRoot apply --ignore-space-change --ignore-whitespace --directory=$relativeSource $pathsPatchPath
    if ($LASTEXITCODE -ne 0) { throw 'AnimeStudio Endfield path patch failed.' }
}

$shader = Join-Path $sourceRoot 'AnimeStudio\Classes\Shader.cs'
$shaderAlreadyPatched = Select-String -LiteralPath $shader -SimpleMatch 'm_MetadataOnly' -Quiet
if (-not $shaderAlreadyPatched) {
    $relativeSource = "work/upstream/AnimeStudio-EIHR/AnimeStudio-$animeCommit"
    git -C $repoRoot apply --check --ignore-space-change --ignore-whitespace --directory=$relativeSource $shaderPatchPath
    if ($LASTEXITCODE -ne 0) { throw 'AnimeStudio Endfield Shader patch preflight failed.' }
    git -C $repoRoot apply --ignore-space-change --ignore-whitespace --directory=$relativeSource $shaderPatchPath
    if ($LASTEXITCODE -ne 0) { throw 'AnimeStudio Endfield Shader patch failed.' }
}

$project = Join-Path $sourceRoot 'AnimeStudio.CLI\AnimeStudio.CLI.csproj'
$buildArgs = @('build', $project, '-c', 'Release', '-r', 'win-x64')
if ($NoRestore) { $buildArgs += '--no-restore' }
dotnet @buildArgs
if ($LASTEXITCODE -ne 0) { throw "AnimeStudio build failed with exit code $LASTEXITCODE" }

$cli = Join-Path $sourceRoot 'AnimeStudio.CLI\bin\Release\net10.0\win-x64\AnimeStudio.CLI.exe'
if (-not (Test-Path -LiteralPath $cli)) {
    throw "AnimeStudio CLI was not produced: $cli"
}

Get-Item -LiteralPath $cli
