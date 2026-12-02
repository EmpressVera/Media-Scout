function Get-ScoutVersionDirectory {
    param([string]$HomePath, [string]$Version)
    if ($Version -eq 'root') { return $HomePath }
    if ($Version -notmatch '^[0-9a-f]{40}$') { throw 'Media Scout has an invalid version record.' }
    return (Join-Path $HomePath ".media-scout\versions\$Version")
}

function Get-ScoutRelease {
    param([string]$HomePath)
    $record = Join-Path $HomePath '.media-scout\release.json'
    if (Test-Path -LiteralPath $record) {
        return (Get-Content -LiteralPath $record -Raw | ConvertFrom-Json)
    }
    return [pscustomobject]@{ Version = 'root'; Environment = 'root' }
}

function Set-ScoutRelease {
    param([string]$HomePath, [string]$Version, [string]$Environment)
    $record = Join-Path $HomePath '.media-scout\release.json'
    $temporary = "$record.$PID.tmp"
    @{ Version = $Version; Environment = $Environment } | ConvertTo-Json |
        Set-Content -LiteralPath $temporary -Encoding UTF8
    if (Test-Path -LiteralPath $record) {
        [IO.File]::Replace($temporary, $record, [NullString]::Value)
    } else {
        [IO.File]::Move($temporary, $record)
    }
}

function Get-ScoutEnvironment {
    param([string]$HomePath, $Release)
    return (Join-Path (Get-ScoutVersionDirectory $HomePath $Release.Environment) '.venv')
}

function Get-ScoutLogMessage {
    param([string]$OutputPath, [string]$ErrorPath)
    $lines = foreach ($file in $OutputPath, $ErrorPath) {
        if (Test-Path -LiteralPath $file) { Get-Content -LiteralPath $file -Tail 6 }
    }
    return (($lines | Where-Object { $_.Trim() }) -join "`n")
}

function Start-ScoutProcess {
    param([string]$Executable, [string]$Arguments, [string]$Directory, [string]$Log)
    $process = Start-Process -FilePath $Executable -ArgumentList $Arguments -WorkingDirectory $Directory `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput "$Log.out" -RedirectStandardError "$Log.err"
    $null = $process.Handle
    return $process
}

function Get-ScoutSetupStamp {
    param([string]$Source, [string]$TorchIndex)
    $contents = foreach ($file in 'setup.ps1', 'requirements.txt') {
        [IO.File]::ReadAllText((Join-Path $Source $file)).Replace("`r`n", "`n")
    }
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        return [Convert]::ToBase64String($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes(($contents -join "`n") + "`n$TorchIndex")))
    } finally { $hash.Dispose() }
}

function Invoke-ScoutSetup {
    param([string]$HomePath, [string]$Source, [string]$Environment,
        [string]$PythonExecutable, [string]$TorchIndex, [switch]$ShowProgress)
    $setup = Join-Path $Source 'setup.ps1'
    $stamp = Join-Path $Environment 'setup-stamp.txt'
    if (!$TorchIndex) {
        $indexRecord = Join-Path $Environment 'torch-index.txt'
        $TorchIndex = if (Test-Path -LiteralPath $indexRecord) {
            (Get-Content -LiteralPath $indexRecord -Raw).Trim()
        } else { 'https://download.pytorch.org/whl/cpu' }
    }
    $expected = Get-ScoutSetupStamp $Source $TorchIndex
    if ((Test-Path -LiteralPath (Join-Path $Environment 'Scripts\python.exe')) -and
        (Test-Path -LiteralPath $stamp) -and (Get-Content -LiteralPath $stamp -Raw).Trim() -eq $expected) { return }

    $form = $null
    if ($ShowProgress) {
        Add-Type -AssemblyName System.Windows.Forms
        $form = New-Object Windows.Forms.Form
        $form.Text = 'Media Scout Setup'
        $form.StartPosition = 'CenterScreen'
        $form.FormBorderStyle = 'FixedDialog'
        $form.ControlBox = $false
        $form.ClientSize = New-Object Drawing.Size(360, 88)
        $label = New-Object Windows.Forms.Label
        $label.Text = 'Installing the Python packages Media Scout needs...'
        $label.SetBounds(16, 15, 328, 21)
        $bar = New-Object Windows.Forms.ProgressBar
        $bar.Style = 'Marquee'
        $bar.SetBounds(16, 48, 328, 15)
        $form.Controls.AddRange(@($label, $bar))
        $form.Show()
    }
    $log = Join-Path $HomePath ".media-scout\setup-$PID"
    $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$setup`" -IfNeeded -EnvironmentDirectory `"$Environment`" -TorchIndex `"$TorchIndex`""
    if ($PythonExecutable) { $arguments += " -PythonExecutable `"$PythonExecutable`"" }
    $process = $null
    try {
        $process = Start-ScoutProcess "$PSHOME\powershell.exe" $arguments $Source $log
        while (!$process.WaitForExit(150)) {
            if ($form) { [Windows.Forms.Application]::DoEvents() }
        }
        if ($process.ExitCode -ne 0 -or !(Test-Path -LiteralPath $stamp) -or
            (Get-Content -LiteralPath $stamp -Raw).Trim() -ne $expected) {
            throw "Setup needs attention. Open Media Scout again after resolving the issue.`n`n$(Get-ScoutLogMessage "$log.out" "$log.err")"
        }
    } finally {
        if ($process) { $process.Dispose() }
        if ($form) { $form.Dispose() }
    }
}

function Start-Scout {
    param([string]$HomePath, [string]$Source, [string]$Environment)
    $prefix = Join-Path $HomePath ('.media-scout\launch-' + [guid]::NewGuid().ToString('N'))
    $ready = "$prefix.ready"
    $oldHome = $env:MEDIA_SCOUT_HOME
    $oldReady = $env:MEDIA_SCOUT_READY_FILE
    $env:MEDIA_SCOUT_HOME = $HomePath
    $env:MEDIA_SCOUT_READY_FILE = $ready
    try {
        $process = Start-ScoutProcess (Join-Path $Environment 'Scripts\python.exe') '-m media_scout' $Source $prefix
    } finally {
        $env:MEDIA_SCOUT_HOME = $oldHome
        $env:MEDIA_SCOUT_READY_FILE = $oldReady
    }
    try {
        $clock = [Diagnostics.Stopwatch]::StartNew()
        while (!(Test-Path -LiteralPath $ready) -and !$process.WaitForExit(100) -and $clock.Elapsed.TotalSeconds -lt 45) {}
        if ($process.HasExited -or !(Test-Path -LiteralPath $ready)) {
            if (!$process.HasExited) { $process.Kill() }
            throw "Media Scout could not start.`n`n$(Get-ScoutLogMessage "$prefix.out" "$prefix.err")"
        }
        return $process
    } finally {
        if (Test-Path -LiteralPath $ready) { Remove-Item -LiteralPath $ready }
    }
}
