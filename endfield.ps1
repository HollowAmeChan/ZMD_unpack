[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('configure', 'doctor', 'setup', 'extract', 'addon', 'open', 'ui')]
    [string]$Command = 'doctor',
    [string]$Character = 'yvonne',
    [string]$GameRoot,
    [string]$BlenderPath,
    [string]$PythonPath,
    [string]$WorkspaceRoot,
    [string]$Workspace,
    [string]$ConfigPath,
    [switch]$PlanOnly,
    [switch]$OpenAfter
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath $PSScriptRoot).Path
if (-not $ConfigPath) {
    $ConfigPath = Join-Path $repoRoot 'work\endfield-user-config.json'
} elseif (-not [IO.Path]::IsPathRooted($ConfigPath)) {
    $ConfigPath = Join-Path $repoRoot $ConfigPath
}
$ConfigPath = [IO.Path]::GetFullPath($ConfigPath)

function Read-UserConfig {
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) { return $null }
    $document = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($document.schema -ne 'endfield-user-config-v1') {
        throw "Unsupported user config: $ConfigPath"
    }
    return $document
}

function Select-Value([string]$Explicit, $Config, [string]$Property, [string]$EnvironmentName) {
    if (-not [string]::IsNullOrWhiteSpace($Explicit)) { return $Explicit }
    if ($Config -and -not [string]::IsNullOrWhiteSpace([string]$Config.$Property)) {
        return [string]$Config.$Property
    }
    if ($EnvironmentName) {
        $environmentValue = [Environment]::GetEnvironmentVariable($EnvironmentName)
        if (-not [string]::IsNullOrWhiteSpace($environmentValue)) { return $environmentValue }
    }
    return $null
}

function Resolve-OptionalFile([string]$Value) {
    if ([string]::IsNullOrWhiteSpace($Value)) { return $null }
    if (-not (Test-Path -LiteralPath $Value -PathType Leaf)) { return $null }
    return (Resolve-Path -LiteralPath $Value).Path
}

function Resolve-OptionalDirectory([string]$Value) {
    if ([string]::IsNullOrWhiteSpace($Value)) { return $null }
    if (-not (Test-Path -LiteralPath $Value -PathType Container)) { return $null }
    return (Resolve-Path -LiteralPath $Value).Path
}

function Find-Python([string]$Requested) {
    $resolved = Resolve-OptionalFile $Requested
    if ($resolved) { return $resolved }
    $bundled = Resolve-OptionalFile (Join-Path $repoRoot 'runtime\python\python.exe')
    if ($bundled) { return $bundled }
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) {
        $candidate = (& $launcher.Source -3 -c 'import sys; print(sys.executable)' 2>$null | Select-Object -First 1)
        $resolved = Resolve-OptionalFile $candidate
        if ($resolved) { return $resolved }
    }
    $command = Get-Command python -ErrorAction SilentlyContinue
    if ($command) { return Resolve-OptionalFile $command.Source }
    return $null
}

function Find-Blender([string]$Requested) {
    $resolved = Resolve-OptionalFile $Requested
    if ($resolved) { return $resolved }
    $command = Get-Command blender -ErrorAction SilentlyContinue
    if ($command) { return Resolve-OptionalFile $command.Source }
    $standardRoot = if ($env:ProgramFiles) {
        Join-Path $env:ProgramFiles 'Blender Foundation'
    } else { $null }
    if ($standardRoot -and (Test-Path -LiteralPath $standardRoot)) {
        $candidate = Get-ChildItem -LiteralPath $standardRoot -Filter blender.exe -File -Recurse |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($candidate) { return $candidate.FullName }
    }
    return $null
}

function Get-CharacterProfile([string]$Id) {
    $matches = @(Get-ChildItem -LiteralPath (Join-Path $repoRoot 'profiles\endfield\characters') -File -Filter '*.json' |
        ForEach-Object {
            $document = Get-Content -LiteralPath $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
            if ([string]$document.character_id -ieq $Id) {
                [pscustomobject]@{ Path = $_.FullName; Document = $document }
            }
        })
    if ($matches.Count -ne 1) {
        $available = @(Get-ChildItem -LiteralPath (Join-Path $repoRoot 'profiles\endfield\characters') -File -Filter '*.json' |
            ForEach-Object { (Get-Content -LiteralPath $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json).character_id })
        throw "Character profile '$Id' was not found or is ambiguous. Available: $($available -join ', ')"
    }
    return $matches[0]
}

function Get-DefaultWorkspace($Profile, [string]$ConfiguredRoot) {
    $base = if ([string]::IsNullOrWhiteSpace($ConfiguredRoot)) {
        Join-Path $repoRoot 'output\endfield\builds'
    } elseif ([IO.Path]::IsPathRooted($ConfiguredRoot)) {
        [IO.Path]::GetFullPath($ConfiguredRoot)
    } else {
        [IO.Path]::GetFullPath((Join-Path $repoRoot $ConfiguredRoot))
    }
    return Join-Path $base ("{0}\character_workspaces\{1}" -f
        $Profile.Document.build_id, $Profile.Document.character_id)
}

function Resolve-WorkspaceJson([string]$Value, $Profile, [string]$ConfiguredRoot) {
    $candidate = if ([string]::IsNullOrWhiteSpace($Value)) {
        Get-DefaultWorkspace $Profile $ConfiguredRoot
    } elseif ([IO.Path]::IsPathRooted($Value)) {
        [IO.Path]::GetFullPath($Value)
    } else {
        [IO.Path]::GetFullPath((Join-Path (Get-Location) $Value))
    }
    if (Test-Path -LiteralPath $candidate -PathType Container) {
        $candidate = Join-Path $candidate 'workspace.json'
    }
    if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
        throw "Workspace was not found: $candidate`nRun: .\endfield.ps1 extract -Character $($Profile.Document.character_id)"
    }
    return (Resolve-Path -LiteralPath $candidate).Path
}

function Test-Tooling($Config, [switch]$Print) {
    $requestedPython = Select-Value $PythonPath $Config 'python_path' 'ENDFIELD_PYTHON'
    $requestedBlender = Select-Value $BlenderPath $Config 'blender_path' 'BLENDER_PATH'
    $requestedGame = Select-Value $GameRoot $Config 'game_root' 'ENDFIELD_GAME_ROOT'
    $python = Find-Python $requestedPython
    $blender = Find-Blender $requestedBlender
    $game = Resolve-OptionalDirectory $requestedGame
    $git = Get-Command git -ErrorAction SilentlyContinue
    $dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
    $animeCli = Join-Path $repoRoot 'work\upstream\AnimeStudio-EIHR\AnimeStudio-1fbe5a570976d1f05db514993b4e1697e43cfa5d\AnimeStudio.CLI\bin\Release\net10.0\win-x64\AnimeStudio.CLI.exe'
    $runtimeTool = Join-Path $repoRoot 'runtime\tools\EndfieldAnimationExporter\EndfieldAnimationExporter.exe'
    $releaseMode = Test-Path -LiteralPath $runtimeTool
    $importer = Join-Path $repoRoot 'work\upstream\RuriRipperImporter\__init__.py'
    $checks = @(
        [pscustomobject]@{ Name = 'Git'; Ready = ([bool]$git -or $releaseMode); Value = if ($git) { $git.Source } elseif ($releaseMode) { 'not required in packaged mode' } else { 'not found' } },
        [pscustomobject]@{ Name = '.NET SDK'; Ready = ([bool]$dotnet -or $releaseMode); Value = if ($dotnet) { (& $dotnet.Source --version) } elseif ($releaseMode) { 'not required in packaged mode' } else { 'not found' } },
        [pscustomobject]@{ Name = 'Python 3'; Ready = [bool]$python; Value = if ($python) { $python } else { 'not found' } },
        [pscustomobject]@{ Name = 'Blender'; Ready = [bool]$blender; Value = if ($blender) { $blender } else { 'not configured' } },
        [pscustomobject]@{ Name = 'Endfield game'; Ready = [bool]$game; Value = if ($game) { $game } else { 'not configured' } },
        [pscustomobject]@{ Name = 'Extractor runtime'; Ready = ((Test-Path -LiteralPath $runtimeTool) -or (Test-Path -LiteralPath $animeCli)); Value = if (Test-Path -LiteralPath $runtimeTool) { $runtimeTool } else { $animeCli } },
        [pscustomobject]@{ Name = 'Blender importer'; Ready = (Test-Path -LiteralPath $importer); Value = (Split-Path -Parent $importer) }
    )
    if ($Print) {
        Write-Host 'Endfield workspace doctor'
        foreach ($check in $checks) {
            $tag = if ($check.Ready) { '[OK]' } else { '[MISSING]' }
            $color = if ($check.Ready) { 'Green' } else { 'Yellow' }
            Write-Host ("{0,-9} {1,-20} {2}" -f $tag, $check.Name, $check.Value) -ForegroundColor $color
        }
        Write-Host "Profiles: $((Get-ChildItem -LiteralPath (Join-Path $repoRoot 'profiles\endfield\characters') -File -Filter '*.json').Count)"
        Write-Host "Config:   $ConfigPath"
    }
    return [pscustomobject]@{
        Checks = $checks
        Ready = @($checks | Where-Object { -not $_.Ready -and $_.Name -ne 'Blender importer' }).Count -eq 0
        Python = $python
        Blender = $blender
        Game = $game
        ImporterRoot = if (Test-Path -LiteralPath $importer) { Split-Path -Parent $importer } else { Join-Path $repoRoot 'blender_addons\endfield_character_workspace\_vendor\RuriRipperImporter' }
    }
}

function Open-WorkspaceInBlender([string]$WorkspaceJson, [string]$Blender, [string]$ImporterRoot) {
    $launcher = Join-Path $repoRoot 'scripts\open_endfield_workspace.py'
    $arguments = @(
        '--python', ('"' + $launcher + '"'), '--',
        '--workspace', ('"' + $WorkspaceJson + '"'),
        '--addon-parent', ('"' + (Join-Path $repoRoot 'blender_addons') + '"'),
        '--importer-root', ('"' + $ImporterRoot + '"')
    )
    Start-Process -FilePath $Blender -ArgumentList $arguments | Out-Null
    Write-Host "Opened Blender workspace: $WorkspaceJson" -ForegroundColor Green
}

$config = Read-UserConfig

switch ($Command) {
    'configure' {
        $game = Resolve-OptionalDirectory (Select-Value $GameRoot $config 'game_root' 'ENDFIELD_GAME_ROOT')
        $blender = Find-Blender (Select-Value $BlenderPath $config 'blender_path' 'BLENDER_PATH')
        $python = Find-Python (Select-Value $PythonPath $config 'python_path' 'ENDFIELD_PYTHON')
        if (-not $game) { throw 'Pass an existing -GameRoot.' }
        if (-not $blender) { throw 'Pass an existing -BlenderPath.' }
        if (-not $python) { throw 'Pass an existing -PythonPath or install Python 3.' }
        $configuredWorkspaceRoot = Select-Value $WorkspaceRoot $config 'workspace_root' $null
        if (-not $configuredWorkspaceRoot) {
            $configuredWorkspaceRoot = Join-Path $repoRoot 'output\endfield\builds'
        } elseif (-not [IO.Path]::IsPathRooted($configuredWorkspaceRoot)) {
            $configuredWorkspaceRoot = Join-Path $repoRoot $configuredWorkspaceRoot
        }
        $document = [ordered]@{
            schema = 'endfield-user-config-v1'
            game_root = $game
            blender_path = $blender
            python_path = $python
            workspace_root = [IO.Path]::GetFullPath($configuredWorkspaceRoot)
        }
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ConfigPath) | Out-Null
        [IO.File]::WriteAllText(
            $ConfigPath,
            ($document | ConvertTo-Json -Depth 4),
            [Text.UTF8Encoding]::new($false)
        )
        Write-Host "Saved local configuration: $ConfigPath" -ForegroundColor Green
        break
    }
    'doctor' {
        $tooling = Test-Tooling $config -Print
        if (-not $tooling.Ready) {
            throw 'Setup is incomplete. Run configure for local paths, then run setup for locked tools.'
        }
        break
    }
    'setup' {
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git was not found.' }
        if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) { throw '.NET SDK was not found.' }
        & (Join-Path $repoRoot 'scripts\prepare_animestudio_endfield.ps1')
        & (Join-Path $repoRoot 'scripts\prepare_endfield_blender_importer.ps1')
        & (Join-Path $repoRoot 'scripts\package_endfield_blender_addon.ps1')
        Write-Host 'Locked tools and Blender add-on are ready.' -ForegroundColor Green
        break
    }
    'addon' {
        & (Join-Path $repoRoot 'scripts\package_endfield_blender_addon.ps1')
        break
    }
    'ui' {
        $ui = Join-Path $repoRoot 'runtime\tools\EndfieldWorkspaceUI\EndfieldWorkspaceUI.exe'
        $uiProject = Join-Path $repoRoot 'tools\EndfieldWorkspaceUI\EndfieldWorkspaceUI.csproj'
        $uiArguments = @('--repo-root', $repoRoot)
        if ($Workspace) { $uiArguments += @('--workspace', ([IO.Path]::GetFullPath($Workspace))) }
        if (Test-Path -LiteralPath $ui) {
            $startArguments = @('--repo-root', ('"' + $repoRoot + '"'))
            if ($Workspace) { $startArguments += @('--workspace', ('"' + ([IO.Path]::GetFullPath($Workspace)) + '"')) }
            Start-Process -FilePath $ui -ArgumentList $startArguments -WorkingDirectory $repoRoot | Out-Null
        } else {
            if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) { throw "Workspace UI runtime is missing and .NET SDK was not found: $ui" }
            dotnet run --project $uiProject -c Release -- @uiArguments
        }
        break
    }
    'extract' {
        $profile = Get-CharacterProfile $Character
        $configuredRoot = Select-Value $WorkspaceRoot $config 'workspace_root' $null
        $workspaceDirectory = if ($Workspace) {
            if ([IO.Path]::IsPathRooted($Workspace)) { [IO.Path]::GetFullPath($Workspace) }
            else { [IO.Path]::GetFullPath((Join-Path (Get-Location) $Workspace)) }
        } else { Get-DefaultWorkspace $profile $configuredRoot }
        if ($PlanOnly) {
            $plannedGame = Select-Value $GameRoot $config 'game_root' 'ENDFIELD_GAME_ROOT'
            if (-not $plannedGame) { $plannedGame = Join-Path $repoRoot 'Endfield Game' }
            & (Join-Path $repoRoot 'scripts\extract_endfield_character_workspace.ps1') `
                -ProfilePath $profile.Path `
                -OutputPath $workspaceDirectory `
                -GameRoot $plannedGame `
                -PlanOnly
            Write-Host "Extraction plan: $(Join-Path $workspaceDirectory 'extraction_plan.json')" -ForegroundColor Green
            break
        }
        $tooling = Test-Tooling $config
        if (-not $tooling.Ready) {
            throw 'Setup is incomplete. Run .\endfield.ps1 doctor for exact missing items.'
        }
        $arguments = @{
            ProfilePath = $profile.Path
            OutputPath = $workspaceDirectory
            GameRoot = $tooling.Game
            BlenderPath = $tooling.Blender
            PythonPath = $tooling.Python
        }
        if (Test-Path -LiteralPath $workspaceDirectory) { $arguments.Resume = $true }
        & (Join-Path $repoRoot 'scripts\extract_endfield_character_workspace.ps1') @arguments
        $workspaceJson = Join-Path $workspaceDirectory 'workspace.json'
        Write-Host "Workspace ready: $workspaceJson" -ForegroundColor Green
        Write-Host "Next: .\endfield.ps1 open -Workspace `"$workspaceJson`""
        if ($OpenAfter) {
            Open-WorkspaceInBlender $workspaceJson $tooling.Blender $tooling.ImporterRoot
        }
        break
    }
    'open' {
        $profile = Get-CharacterProfile $Character
        $tooling = Test-Tooling $config
        if (-not $tooling.Blender) { throw 'Blender was not found. Run configure or pass -BlenderPath.' }
        if (-not (Test-Path -LiteralPath (Join-Path $tooling.ImporterRoot '__init__.py'))) {
            throw 'Blender importer is missing. Run .\endfield.ps1 setup.'
        }
        $configuredRoot = Select-Value $WorkspaceRoot $config 'workspace_root' $null
        $workspaceJson = Resolve-WorkspaceJson $Workspace $profile $configuredRoot
        Open-WorkspaceInBlender $workspaceJson $tooling.Blender $tooling.ImporterRoot
        break
    }
}
