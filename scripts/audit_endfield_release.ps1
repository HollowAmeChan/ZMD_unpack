[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$ArchivePath)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $ArchivePath).Path)
try {
    $forbiddenNames = @('.git','output','work','validation','samples','captures')
    $forbiddenExt = @('.ab','.blc','.chk','.bundle','.unity3d','.assets','.resource','.ress','.fbx','.blend','.anim','.png','.jpg','.jpeg','.webp','.mp4','.wav','.ogg')
    foreach ($entry in $archive.Entries) {
        $parts = $entry.FullName.Replace('\','/').Split('/')
        if ($parts | Where-Object { $_ -in $forbiddenNames }) { throw "Forbidden release path: $($entry.FullName)" }
        $extension = [IO.Path]::GetExtension($entry.FullName).ToLowerInvariant()
        if ($extension -in $forbiddenExt) { throw "Forbidden game/generated artifact: $($entry.FullName)" }
    }
    Write-Host "Release audit passed: $($archive.Entries.Count) entries" -ForegroundColor Green
} finally { $archive.Dispose() }
