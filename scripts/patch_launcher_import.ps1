param(
    [Parameter(Mandatory = $true)]
    [string]$Source,

    [Parameter(Mandatory = $true)]
    [string]$Destination,

    [string]$OldName = 'EndfieldBase.dll',
    [string]$NewName = 'EndfieldB.dll'
)

$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$destinationPath = [System.IO.Path]::GetFullPath($Destination)
if ([System.String]::Equals($sourcePath, $destinationPath, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Destination must be a separate work-copy file.'
}
$oldBytes = [System.Text.Encoding]::ASCII.GetBytes($OldName)
$newBytes = [System.Text.Encoding]::ASCII.GetBytes($NewName)
if ($newBytes.Length -gt $oldBytes.Length) {
    throw 'New import name is longer than the existing PE string.'
}

$bytes = [System.IO.File]::ReadAllBytes($sourcePath)
$matches = @()
for ($index = 0; $index -le $bytes.Length - $oldBytes.Length; $index++) {
    $equal = $true
    for ($offset = 0; $offset -lt $oldBytes.Length; $offset++) {
        if ($bytes[$index + $offset] -ne $oldBytes[$offset]) {
            $equal = $false
            break
        }
    }
    if ($equal) { $matches += $index }
}
if ($matches.Count -ne 1) {
    throw "Expected exactly one import string, found $($matches.Count)."
}

[System.IO.File]::Copy($sourcePath, $destinationPath, $true)
$patched = [System.IO.File]::ReadAllBytes($destinationPath)
for ($offset = 0; $offset -lt $oldBytes.Length; $offset++) { $patched[$matches[0] + $offset] = 0 }
[Array]::Copy($newBytes, 0, $patched, $matches[0], $newBytes.Length)
[System.IO.File]::WriteAllBytes($destinationPath, $patched)
Write-Output "Patched $OldName -> $NewName at raw offset 0x$('{0:x}' -f $matches[0])"
