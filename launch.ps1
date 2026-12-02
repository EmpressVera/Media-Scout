param([switch]$ShortcutsOnly, [switch]$Console, [switch]$LocalShortcutOnly, [string]$HomePath = $PSScriptRoot)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'runtime.ps1')

function Install-ScoutShortcuts {
    $launcher = Join-Path $PSScriptRoot '.media-scout\Media Scout.exe'
    if (!(Test-Path -LiteralPath $launcher)) {
        Add-Type -Path (Join-Path $PSScriptRoot 'launcher.cs') -ReferencedAssemblies 'System.Windows.Forms.dll' `
            -OutputAssembly $launcher -OutputType WindowsApplication
    }
    $shell = New-Object -ComObject WScript.Shell
    $destinations = @($PSScriptRoot)
    if (!$LocalShortcutOnly) { $destinations += @($shell.SpecialFolders.Item('Desktop'), $shell.SpecialFolders.Item('Programs')) }
    foreach ($folder in $destinations) {
        if (!$folder -or !(Test-Path -LiteralPath $folder)) { continue }
        try {
            $path = Join-Path $folder 'Media Scout.lnk'
            $shortcut = $shell.CreateShortcut($path)
            $description = 'Search local images and videos with Media Scout'
            if ($shortcut.TargetPath -eq $launcher -or
                ((Test-Path -LiteralPath $path) -and $shortcut.Description -ne $description)) { continue }
            $shortcut.TargetPath = $launcher
            $shortcut.WorkingDirectory = $PSScriptRoot
            $shortcut.Description = $description
            $shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,22"
            $shortcut.Save()
        } catch {
            Write-Warning "Could not create the shortcut in $folder. $($_.Exception.Message)"
        }
    }
}

try {
    New-Item -ItemType Directory -Path (Join-Path $HomePath '.media-scout') -Force | Out-Null
    if ($PSScriptRoot -eq $HomePath) {
        try { Install-ScoutShortcuts } catch { Write-Warning $_.Exception.Message }
    }
    if ($ShortcutsOnly) { return }
    $release = Get-ScoutRelease $HomePath
    $source = Get-ScoutVersionDirectory $HomePath $release.Version
    if ($source -ne $PSScriptRoot) {
        & (Join-Path $source 'launch.ps1') -HomePath $HomePath -Console:$Console
        exit $LASTEXITCODE
    }
    $environment = Get-ScoutEnvironment $HomePath $release
    Invoke-ScoutSetup $HomePath $source $environment -ShowProgress:(!$Console)
    Start-Scout $HomePath $source $environment | Out-Null
} catch {
    if ($Console) {
        Write-Host $_.Exception.Message
    } else {
        Add-Type -AssemblyName System.Windows.Forms
        [Windows.Forms.MessageBox]::Show($_.Exception.Message, 'Media Scout', 'OK', 'Error') | Out-Null
    }
    exit 1
}
