$ErrorActionPreference = 'Stop'

try {
    if (!(Get-Command git.exe -CommandType Application -ErrorAction SilentlyContinue)) {
        throw 'Install Git for Windows, then run Update.cmd again.'
    }
    if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot '.git'))) {
        throw 'This is an extracted ZIP. Follow the GitHub checkout instructions in README.md to enable updates.'
    }
    $changes = git -C $PSScriptRoot status --porcelain --untracked-files=no
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not check the Media Scout checkout.'
    }
    if ($changes) {
        throw 'Media Scout has local source edits. Save them before updating.'
    }

    Write-Host 'Checking GitHub for updates...'
    git -C $PSScriptRoot pull --ff-only
    if ($LASTEXITCODE -ne 0) {
        throw 'Git could not update this copy. Check the message above for sign-in, connection, or branch errors.'
    }

    & (Join-Path $PSScriptRoot 'setup.ps1') -IfNeeded
    if ($LASTEXITCODE -ne 0) {
        throw 'Dependency setup did not finish. Run Update.cmd again to retry.'
    }
    Write-Host 'Media Scout is up to date.'
} catch {
    Write-Host $_.Exception.Message
    exit 1
}
