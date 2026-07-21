param(
    [Parameter(Mandatory = $true)]
    [string]$GameRoot,

    [Parameter(Mandatory = $true)]
    [string]$WorkRoot
)

$source = (Resolve-Path -LiteralPath $GameRoot).Path
$destination = [System.IO.Path]::GetFullPath($WorkRoot)
if ([string]::Equals($source, $destination, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "WorkRoot must not equal the original game root."
}

New-Item -ItemType Directory -Path $destination -Force | Out-Null
Get-ChildItem -LiteralPath $source -File | Copy-Item -Destination $destination -Force
Get-ChildItem -LiteralPath $source -Directory |
    Where-Object Name -ne 'Endfield_Data' |
    Copy-Item -Destination $destination -Recurse -Force

$dataLink = Join-Path $destination 'Endfield_Data'
if (Test-Path -LiteralPath $dataLink) {
    throw "Destination already contains Endfield_Data: $dataLink"
}
New-Item -ItemType Junction -Path $dataLink -Target (Join-Path $source 'Endfield_Data') |
    Select-Object FullName, LinkType, Target

Write-Output "Prepared isolated runtime copy: $destination"
Write-Output "Original source was read only: $source"
