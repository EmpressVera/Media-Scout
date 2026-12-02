[CmdletBinding()]
param(
    [string]$PythonExecutable,
    [string]$TorchIndex = 'https://download.pytorch.org/whl/cpu',
    [switch]$IfNeeded
)

$ErrorActionPreference = 'Stop'
$venv = Join-Path $PSScriptRoot '.venv'
$venvPython = Join-Path $venv 'Scripts\python.exe'
$indexRecord = Join-Path $venv 'torch-index.txt'
$setupRecord = Join-Path $venv 'setup-stamp.txt'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$previousIndex = if (Test-Path -LiteralPath $indexRecord) { (Get-Content -LiteralPath $indexRecord -Raw).Trim() }
if ($IfNeeded -and $previousIndex -and !$PSBoundParameters.ContainsKey('TorchIndex')) {
    $TorchIndex = $previousIndex
}
$setupHash = (Get-FileHash -LiteralPath $PSCommandPath).Hash
$requirementsHash = (Get-FileHash -LiteralPath $requirements).Hash
$setupStamp = "$setupHash $requirementsHash $TorchIndex"
if ($IfNeeded -and (Test-Path -LiteralPath $venvPython) -and (Test-Path -LiteralPath $setupRecord) -and
    (Get-Content -LiteralPath $setupRecord -Raw).Trim() -eq $setupStamp) {
    return
}
$pythonCheck = 'import sys, tkinter; assert (3, 12) <= sys.version_info[:2] <= (3, 13) and sys.maxsize > 2**32'

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable failed (exit code $LASTEXITCODE)."
    }
}

function Test-Python {
    param([string]$Executable, [string[]]$LauncherArguments = @())
    # A missing version can write to stderr and exit nonzero in Windows PowerShell 5.1.
    $ErrorActionPreference = 'SilentlyContinue'
    try {
        & $Executable @LauncherArguments -c $pythonCheck *> $null
        return ($? -and $LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

if (!(Test-Path -LiteralPath $venvPython)) {
    $launcherArguments = @()
    if ($PythonExecutable) {
        if (!(Test-Python $PythonExecutable)) {
            Write-Host '-PythonExecutable must point to a 64-bit Python 3.12 or 3.13 installation with Tkinter.'
            exit 1
        }
    } elseif (Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue) {
        foreach ($version in '-3.13', '-3.12') {
            if (Test-Python 'py.exe' @($version)) {
                $PythonExecutable = 'py.exe'
                $launcherArguments = @($version)
                break
            }
        }
    }
    if (!$PythonExecutable) {
        Write-Host 'Setup needs 64-bit Python 3.13 or 3.12 with Tkinter.'
        Write-Host 'Run "py install 3.13" with the Python Install Manager, then run Setup.cmd again.'
        Write-Host 'You can also install Python from python.org or pass -PythonExecutable with an existing runtime.'
        exit 1
    }
    Invoke-Checked $PythonExecutable ($launcherArguments + @('-m', 'venv', $venv))
}

$torchArguments = @('-m', 'pip', 'install', 'torch>=2.7,<3', 'torchvision', '--index-url', $TorchIndex)
if ($previousIndex -and $previousIndex -ne $TorchIndex) {
    $torchArguments += '--force-reinstall'
}
Invoke-Checked $venvPython $torchArguments
Set-Content -LiteralPath $indexRecord -Value $TorchIndex
Invoke-Checked $venvPython @('-m', 'pip', 'install', '-r', $requirements)
Invoke-Checked $venvPython @('-m', 'pip', 'check')
Invoke-Checked $venvPython @('-c', "import tkinter, torch, torchvision, transformers, cv2; print('CUDA available:', torch.cuda.is_available())")
Set-Content -LiteralPath $setupRecord -Value $setupStamp -Encoding UTF8
Write-Host 'Setup complete. Double-click Launch.cmd to open Media Scout.'
