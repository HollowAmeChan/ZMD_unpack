[CmdletBinding()]
param(
    [string]$RuriRoot,
    [string]$TypeTreeRoot,
    [string]$PythonPath = 'C:\Users\hhh12\AppData\Local\Programs\Python\Python313\python.exe'
)

$ErrorActionPreference = 'Stop'
if (-not $RuriRoot) { $RuriRoot = Join-Path $PSScriptRoot '..\work\upstream\Ruri.RipperHook' }
if (-not $TypeTreeRoot) { $TypeTreeRoot = Join-Path $PSScriptRoot '..\work\upstream\TypeTree' }
$ruri = (Resolve-Path -LiteralPath $RuriRoot).Path
$typeTree = (Resolve-Path -LiteralPath $TypeTreeRoot).Path
$converter = Join-Path $typeTree 'RazTreeConverter.py'
$output = Join-Path $typeTree 'output'
$dumperProject = Join-Path $ruri 'Source\Ruri.AssemblyDumper\Ruri.AssemblyDumper.csproj'
$dumperExe = Join-Path $ruri 'AssetRipper\Source\0Bins\Ruri.AssemblyDumper\Release\Ruri.AssemblyDumper.exe'
$dumperDir = Split-Path -Parent $dumperExe

if (-not (Test-Path -LiteralPath $converter)) {
    throw "TypeTree converter not found: $converter"
}
if (-not (Test-Path -LiteralPath $PythonPath)) {
    throw "Python 3.13 not found: $PythonPath"
}

Push-Location $typeTree
try {
    & $PythonPath $converter
    if ($LASTEXITCODE -ne 0) { throw "RazTreeConverter.py failed with exit code $LASTEXITCODE" }
}
finally {
    Pop-Location
}

Push-Location $ruri
try {
    dotnet build $dumperProject -c Release
    if ($LASTEXITCODE -ne 0) { throw "Ruri.AssemblyDumper build failed with exit code $LASTEXITCODE" }

    $required = @('consolidated.json', 'native_enums.json', 'engine_assets.tpk', 'assemblies.json')
    foreach ($name in $required) {
        $path = Join-Path $dumperDir $name
        if (-not (Test-Path -LiteralPath $path)) {
            throw "Missing AssemblyDumper prerequisite: $path"
        }
    }

    $generated = Join-Path $dumperDir 'Ruri.SourceGenerated.dll'
    $started = Get-Date
    & $dumperExe $output
    $dumperExit = $LASTEXITCODE
    if (-not (Test-Path -LiteralPath $generated)) {
        throw "Ruri.AssemblyDumper did not produce: $generated"
    }
    $generatedItem = Get-Item -LiteralPath $generated
    if ($generatedItem.LastWriteTime -lt $started) {
        throw "Ruri.AssemblyDumper left a stale generated assembly: $generated"
    }
    if ($dumperExit -ne 0) {
        Write-Warning "Ruri post-processing failed with exit code $dumperExit, but Pass998 produced a fresh assembly."
    }

    $libraryDir = Join-Path $ruri 'Source\Ruri.RipperHook\Libraries'
    New-Item -ItemType Directory -Force -Path $libraryDir | Out-Null
    Copy-Item -LiteralPath $generated -Destination (Join-Path $libraryDir 'Ruri.SourceGenerated.dll') -Force
    Get-FileHash -Algorithm SHA256 -LiteralPath $generated
}
finally {
    Pop-Location
}
