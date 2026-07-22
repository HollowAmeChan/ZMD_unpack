[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundlePath,

    [Parameter(Mandatory = $true)]
    [string]$ReportPath,

    [switch]$NoBuild
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$project = Join-Path $repoRoot 'tools\EndfieldShaderProbe\EndfieldShaderProbe.csproj'
$inputPath = (Resolve-Path -LiteralPath $BundlePath).Path
$report = [IO.Path]::GetFullPath((Join-Path (Get-Location) $ReportPath))

if (-not $NoBuild) {
    dotnet build $project -c Release
    if ($LASTEXITCODE -ne 0) { throw "EndfieldShaderProbe build failed with exit code $LASTEXITCODE" }
}

$tool = Join-Path $repoRoot 'tools\EndfieldShaderProbe\bin\Release\net10.0\EndfieldShaderProbe.dll'
if (-not (Test-Path -LiteralPath $tool)) {
    throw "EndfieldShaderProbe was not produced: $tool"
}

New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($report)) | Out-Null
dotnet $tool $inputPath $report
if ($LASTEXITCODE -ne 0) { throw "EndfieldShaderProbe failed with exit code $LASTEXITCODE" }

$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
$failed = @($result.shaders | Where-Object {
    -not $_.instantiated_by_manager -or
    -not $_.replay_succeeded -or
    [string]::IsNullOrWhiteSpace($_.manager_name) -or
    $_.manager_property_count -le 0
})
if ($result.shader_object_count -le 0 -or $failed.Count -ne 0) {
    throw "Shader metadata validation failed for $($failed.Count) object(s). See $report"
}

$metadataOnly = @($result.shaders | Where-Object { $_.manager_metadata_only }).Count
Write-Host "Validated Shader metadata; shaders=$($result.shader_object_count) metadata_only=$metadataOnly report=$report"
