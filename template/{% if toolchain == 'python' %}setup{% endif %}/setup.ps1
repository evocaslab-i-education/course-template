# Set up this course on Windows: uv, just (with PowerShell completion), `uv sync`, the VS Code extensions.
#
# Usage: powershell -ExecutionPolicy Bypass -File setup\setup.ps1 [-Apply] [-Yes] [-Doctor]
#   (no flag)  dry run: print every change that -Apply would make, change nothing
#   -Apply     make the changes; asks before it runs the uv installer (git must already be installed)
#   -Yes       with -Apply: do not ask, run the uv installer
#   -Doctor    print each tool with its version or the exact fix line (and the paste-able report); changes nothing;
#              exit code 1 when git, uv or just is missing
param(
    [switch]$Apply,
    [switch]$Yes,
    [switch]$Doctor
)

$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')

$Extensions = @(
    'ms-python.python',
    'ms-python.debugpy',
    'charliermarsh.ruff',
    'detachhead.basedpyright',
    'davidanson.vscode-markdownlint',
    'eamodio.gitlens'
)
$UvInstaller = 'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
$Fix = @{
    git  = 'winget install --id Git.Git'
    uv   = $UvInstaller
    just = 'uv tool install rust-just'
    code = 'winget install --id Microsoft.VisualStudioCode (tick "Add to PATH")'
    node = 'winget install --id OpenJS.NodeJS.LTS (only for the Markdown check)'
}

function Test-Tool([string]$Name) {
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

# uv puts its tools (and just) in this folder; a fresh install is not on PATH until the terminal restarts.
$UvBin = Join-Path $env:USERPROFILE '.local\bin'
if ((Test-Path $UvBin) -and (($env:PATH -split ';') -notcontains $UvBin)) {
    $env:PATH = "$UvBin;$env:PATH"
}

if ($Doctor) {
    Write-Output '== doctor =='
    Write-Output ("os: " + [System.Environment]::OSVersion.VersionString)
    $red = $false
    foreach ($tool in 'git', 'uv', 'just', 'code', 'node') {
        if (Test-Tool $tool) {
            $version = (& $tool --version 2>&1 | Select-Object -First 1)
            Write-Output ("ok      ${tool}: " + (Get-Command $tool).Source + " ($version)")
        } else {
            $level = 'optional'
            if ($tool -in 'git', 'uv', 'just') { $level = 'MISSING'; $red = $true }
            Write-Output "$level ${tool}: not found. Fix: $($Fix[$tool])"
        }
    }
    if (Test-Path '.venv\Scripts\python.exe') {
        Write-Output ('venv python: ' + (& .venv\Scripts\python.exe --version 2>&1))
    } else {
        Write-Output 'venv python: no .venv yet. Fix: uv sync --locked'
    }
    if (Test-Tool 'code') {
        Write-Output 'installed extensions:'
        code --list-extensions | Where-Object { $Extensions -contains $_ }
    }
    if ($red) { Write-Output 'doctor: a required tool is missing'; exit 1 }
    Write-Output 'doctor: all required tools found'
    exit 0
}

function Invoke-Step([string]$Command, [string[]]$Arguments) {
    $line = "$Command $($Arguments -join ' ')"
    if ($Apply) {
        Write-Output "+ $line"
        & $Command @Arguments
        if ($LASTEXITCODE -ne 0) { throw "failed: $line" }
    } else {
        Write-Output "would run: $line"
    }
}

if (Test-Tool 'git') {
    Write-Output 'ok: git found'
} else {
    Write-Output "MISSING: git. Fix: $($Fix['git'])"
    if ($Apply) {
        Write-Error 'Install git, then run this script again.'
        exit 1
    }
}

if (Test-Tool 'uv') {
    Write-Output 'ok: uv found'
} else {
    Write-Output "MISSING: uv. It installs Python and the packages. Official installer: $UvInstaller"
    Write-Output '      The installer puts uv in %USERPROFILE%\.local\bin and adds that folder to your user PATH.'
    if ($Apply) {
        $answer = 'n'
        if ($Yes) { $answer = 'y' } else { $answer = Read-Host 'Run this installer now? [y/N]' }
        if ($answer -notin 'y', 'Y', 'yes') {
            Write-Error 'Not installed. Run the line above yourself (or pass -Yes), then run this script again.'
            exit 1
        }
        Invoke-Expression $UvInstaller
        if ((Test-Path $UvBin) -and (($env:PATH -split ';') -notcontains $UvBin)) { $env:PATH = "$UvBin;$env:PATH" }
        if (-not (Test-Tool 'uv')) {
            Write-Error 'uv was installed but is not on PATH: open a new terminal and run this script again.'
            exit 1
        }
    } else {
        Write-Output "would run (after asking): $UvInstaller"
    }
}

if (Test-Tool 'just') {
    Write-Output 'ok: just found'
} elseif (Test-Tool 'uv') {
    Invoke-Step 'uv' @('tool', 'install', '--upgrade', 'rust-just')
} else {
    Write-Output 'would run: uv tool install --upgrade rust-just'
}

# The just completion for PowerShell: one line in the profile, added once.
$marker = '# just completion (added by setup\setup.ps1)'
$profileText = ''
if (Test-Path $PROFILE) { $profileText = Get-Content $PROFILE -Raw }
if ($profileText -like "*$marker*") {
    Write-Output "ok: completion already in $PROFILE"
} elseif ($Apply) {
    New-Item -ItemType File -Force -Path $PROFILE | Out-Null
    Add-Content -Path $PROFILE -Value "`n$marker`nif (Get-Command just -ErrorAction SilentlyContinue) { just --completions powershell | Out-String | Invoke-Expression }"
    Write-Output "Completion added to $PROFILE (open a new terminal)."
} else {
    Write-Output "would add the just completion to $PROFILE"
}

Write-Output 'uv sync creates .venv here with the course packages, and downloads Python 3.14 if the machine has none.'
if (Test-Tool 'uv') {
    Invoke-Step 'uv' @('sync', '--locked')
} else {
    Write-Output 'would run: uv sync --locked'
}

if (Test-Tool 'code') {
    foreach ($ext in $Extensions) {
        Invoke-Step 'code' @('--install-extension', $ext)
    }
} else {
    Write-Output "MISSING: the 'code' command; reinstall VS Code with 'Add to PATH' ticked, or install the"
    Write-Output 'extensions from the Extensions panel (the workspace recommends them).'
    foreach ($ext in $Extensions) {
        Write-Output "not installed by this run: $ext"
    }
}
Write-Output 'note: the Python extension also installs Pylance (ms-python.vscode-pylance) and Python Environments'
Write-Output "      (ms-python.vscode-python-envs) by itself; the course settings keep Pylance's language server off."

if ($Apply) {
    Write-Output 'Done. Check the result: powershell -ExecutionPolicy Bypass -File setup\setup.ps1 -Doctor'
} else {
    Write-Output 'Dry run: nothing was changed. Run the script again with -Apply to make these changes.'
}
