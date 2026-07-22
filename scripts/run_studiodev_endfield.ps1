[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InputPath,
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [string]$StudioRoot,
    [string[]]$Types = @('AnimationClip:Both')
)

$ErrorActionPreference = 'Stop'
if (-not $StudioRoot) { $StudioRoot = Join-Path $PSScriptRoot '..\work\upstream\StudioDev\StudioDev-main' }
$input = (Resolve-Path -LiteralPath $InputPath).Path
$cli = Join-Path $StudioRoot 'AssetStudio.GUI\bin\Release\net8.0-windows\AssetStudio.CLI.exe'
if (-not (Test-Path -LiteralPath $cli)) {
    throw "StudioDev CLI not found. Run scripts\prepare_studiodev.ps1 first: $cli"
}

$stream = [IO.File]::OpenRead($input)
try {
    $prefix = New-Object byte[] 7
    $read = $stream.Read($prefix, 0, $prefix.Length)
    $signature = if ($read -eq 7) { [Text.Encoding]::ASCII.GetString($prefix) } else { '' }
}
finally {
    $stream.Dispose()
}
if ($signature -ne 'UnityFS') {
    Write-Warning 'Input is not a standard UnityFS bundle. Current Endfield VFS slices need their stripped bundle header/block table restored before StudioDev can load them.'
}

New-Item -ItemType Directory -Force -Path $OutputPath | Out-Null
$arguments = @($input, $OutputPath, '--game', 'ArknightsEndfield', '--types') + $Types + @(
    '--export_type', 'Convert',
    '--logger_flags', 'Debug', 'Info', 'Warning', 'Error'
)
& $cli @arguments
if ($LASTEXITCODE -ne 0) { throw "StudioDev CLI failed with exit code $LASTEXITCODE" }
