param([switch]$FromApp)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'runtime.ps1')
$homePath = if ($env:MEDIA_SCOUT_HOME) { $env:MEDIA_SCOUT_HOME } else { $PSScriptRoot }
$statePath = Join-Path $homePath '.media-scout'
$lock = $null
$package = $null
$candidateProcess = $null

function Invoke-ScoutGit {
    $ErrorActionPreference = 'Continue'
    git.exe -C $homePath @args
    if ($LASTEXITCODE -ne 0) {
        throw 'Git could not fetch or verify the update. A private repo requires signing in through Git for Windows.'
    }
}

try {
    if ($PSScriptRoot -eq $homePath) {
        $activeSource = Get-ScoutVersionDirectory $homePath (Get-ScoutRelease $homePath).Version
        if ($activeSource -ne $PSScriptRoot) {
            $env:MEDIA_SCOUT_HOME = $homePath
            & (Join-Path $activeSource 'update.ps1') -FromApp:$FromApp
            exit $LASTEXITCODE
        }
    }
    if (!(Get-Command git.exe -CommandType Application -ErrorAction SilentlyContinue)) {
        throw 'Install Git for Windows, then retry the update.'
    }
    if (!(Test-Path -LiteralPath (Join-Path $homePath '.git'))) {
        throw 'This copy came from a ZIP. Clone the GitHub repository to turn on in-app updates.'
    }
    New-Item -ItemType Directory -Path $statePath -Force | Out-Null
    try {
        $lock = [IO.File]::Open((Join-Path $statePath 'update.lock'), 'OpenOrCreate', 'Write', 'None')
    } catch [IO.IOException] {
        throw 'An update is already running.'
    }
    $release = Get-ScoutRelease $homePath
    $current = if ($release.Version -eq 'root') { Invoke-ScoutGit rev-parse HEAD } else { $release.Version }
    $upstream = Invoke-ScoutGit rev-parse --symbolic-full-name '@{upstream}'
    $branch = Invoke-ScoutGit branch --show-current
    $remote = Invoke-ScoutGit config --get "branch.$branch.remote"
    $env:GIT_TERMINAL_PROMPT = '0'
    Invoke-ScoutGit fetch --quiet $remote
    $candidate = Invoke-ScoutGit rev-parse $upstream
    if ($candidate -eq $current) {
        Write-Output 'MEDIA_SCOUT_CURRENT'
        if (!$FromApp) { Write-Host 'Media Scout is up to date.' }
        return
    }
    Invoke-ScoutGit merge-base --is-ancestor $current $candidate

    $source = Get-ScoutVersionDirectory $homePath $candidate
    $package = Join-Path $statePath "update-$PID.zip"
    Invoke-ScoutGit archive --format=zip "--output=$package" $candidate
    Expand-Archive -LiteralPath $package -DestinationPath $source -Force
    $previousSource = Get-ScoutVersionDirectory $homePath $release.Version
    $previousEnvironment = Get-ScoutEnvironment $homePath $release
    $indexRecord = Join-Path $previousEnvironment 'torch-index.txt'
    $torchIndex = if (Test-Path -LiteralPath $indexRecord) { (Get-Content -LiteralPath $indexRecord -Raw).Trim() }
    $useExistingEnvironment = (Get-ScoutSetupStamp $source $torchIndex) -eq (Get-ScoutSetupStamp $previousSource $torchIndex)
    $environmentVersion = if ($useExistingEnvironment) { $release.Environment } else { $candidate }
    $environment = Get-ScoutEnvironment $homePath @{ Environment = $environmentVersion }
    Invoke-ScoutSetup $homePath $source $environment -TorchIndex $torchIndex
    $candidateProcess = Start-Scout $homePath $source $environment
    Set-ScoutRelease $homePath $candidate $environmentVersion
    $candidateProcess = $null
    Write-Output 'MEDIA_SCOUT_UPDATED'
} catch {
    if ($candidateProcess -and !$candidateProcess.HasExited) { $candidateProcess.Kill() }
    Write-Host "Update failed. Your previous version is still available.`n$($_.Exception.Message)"
    exit 1
} finally {
    if ($package -and (Test-Path -LiteralPath $package)) { Remove-Item -LiteralPath $package -ErrorAction SilentlyContinue }
    if ($lock) { $lock.Dispose() }
}
