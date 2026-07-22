[CmdletBinding()]
param(
    [string]$GameRoot = 'E:\Arknights Endfield bilibili\games\Endfield Game',
    [string]$OutputPath
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $GameRoot).Path
$gameAssembly = Join-Path $root 'GameAssembly.dll'
$unityPlayer = Join-Path $root 'UnityPlayer.dll'
$metadata = Join-Path $root 'Endfield_Data\il2cpp_data\Metadata\global-metadata.dat'
$vfsRoot = Join-Path $root 'Endfield_Data\StreamingAssets\VFS'

foreach ($path in @($gameAssembly, $unityPlayer, $metadata, $vfsRoot)) {
    if (-not (Test-Path -LiteralPath $path)) { throw "Missing Endfield build input: $path" }
}

$assemblyHash = (Get-FileHash -LiteralPath $gameAssembly -Algorithm SHA256).Hash
$metadataHash = (Get-FileHash -LiteralPath $metadata -Algorithm SHA256).Hash
$assemblyItem = Get-Item -LiteralPath $gameAssembly
$unityItem = Get-Item -LiteralPath $unityPlayer
$buildId = '{0}_{1}' -f $assemblyItem.LastWriteTime.ToString('yyyyMMdd'), $assemblyHash.Substring(0, 8).ToLowerInvariant()
$groups = foreach ($directory in Get-ChildItem -LiteralPath $vfsRoot -Directory | Sort-Object Name) {
    $blc = Get-ChildItem -LiteralPath $directory.FullName -Filter '*.blc' -File -ErrorAction SilentlyContinue | Select-Object -First 1
    $chunks = Get-ChildItem -LiteralPath $directory.FullName -Filter '*.chk' -File -ErrorAction SilentlyContinue
    [ordered]@{
        group = $directory.Name
        blc_size = if ($blc) { $blc.Length } else { 0 }
        blc_sha256 = if ($blc) { (Get-FileHash -LiteralPath $blc.FullName -Algorithm SHA256).Hash } else { $null }
        chunk_count = @($chunks).Count
        chunk_bytes = [long](@($chunks | Measure-Object -Property Length -Sum).Sum)
    }
}

$payload = [ordered]@{
    build_id = $buildId
    captured_at = (Get-Date).ToString('o')
    game_root = $root
    unity_version = $unityItem.VersionInfo.ProductVersion
    game_assembly = [ordered]@{
        size = $assemblyItem.Length
        modified = $assemblyItem.LastWriteTime.ToString('o')
        sha256 = $assemblyHash
    }
    global_metadata = [ordered]@{
        size = (Get-Item -LiteralPath $metadata).Length
        sha256 = $metadataHash
    }
    vfs_groups = @($groups)
}

if (-not $OutputPath) {
    $OutputPath = Join-Path $PSScriptRoot "..\output\endfield\builds\$buildId\install_fingerprint.json"
}
$parent = Split-Path -Parent $OutputPath
New-Item -ItemType Directory -Force -Path $parent | Out-Null
$payload | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $OutputPath -Encoding utf8
Write-Output "build_id=$buildId"
Write-Output "fingerprint=$OutputPath"
