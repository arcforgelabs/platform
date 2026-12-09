param(
    [string]$GitBash = 'C:\Program Files\Git\bin\bash.exe'
)

$ErrorActionPreference = 'Stop'
$checkout = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$tempParent = [IO.Path]::GetFullPath([IO.Path]::GetTempPath())
$fixture = Join-Path $tempParent ('Platform Windows proof ' + [guid]::NewGuid())
$canonical = Join-Path $fixture 'Trusted checkout'
$linked = Join-Path $fixture 'Candidate checkout'
$archive = Join-Path $fixture 'source.tar'

function Invoke-FixtureGit {
    & git @args
    if ($LASTEXITCODE -ne 0) { throw "Fixture Git failed with exit $LASTEXITCODE" }
}

New-Item -ItemType Directory -Path $canonical | Out-Null
try {
    Invoke-FixtureGit -C $checkout archive --format=tar "--output=$archive" HEAD
    & tar.exe -xf $archive -C $canonical
    if ($LASTEXITCODE -ne 0) { throw 'Could not extract fixture source' }
    Copy-Item -LiteralPath (Join-Path $checkout 'scripts/pr') -Destination (Join-Path $canonical 'scripts/pr')
    Invoke-FixtureGit -C $canonical init -b main | Out-Null
    $hooks = Join-Path $fixture 'Empty hooks'
    New-Item -ItemType Directory -Path $hooks | Out-Null
    Invoke-FixtureGit -C $canonical config core.hooksPath $hooks
    Invoke-FixtureGit -C $canonical add --all
    Invoke-FixtureGit -C $canonical -c user.name=Fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false commit -qm 'Trusted wrapper'
    Invoke-FixtureGit -C $canonical update-ref refs/remotes/origin/main HEAD
    Invoke-FixtureGit -C $canonical worktree add -qb candidate $linked
    [IO.File]::AppendAllText((Join-Path $linked 'scripts/pr'), "`n# Candidate wrapper differs`n")
    Invoke-FixtureGit -C $linked -c user.name=Fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false commit -qam 'Candidate wrapper'

    Push-Location -LiteralPath $linked
    try {
        # An invalid checkout-local file detects accidental lookup outside PATH.
        [IO.File]::WriteAllText((Join-Path $linked 'git.exe'), 'Not a Windows executable')
        $workspaceOutput = & $GitBash -c 'git() { return 77; }; export -f git; scripts/pr workspace 2125'
        if ($LASTEXITCODE -ne 0) { throw 'Trusted wrapper handoff failed' }
        $workspace = $workspaceOutput | ConvertFrom-Json
        if ([IO.Path]::GetFullPath($workspace.canonicalRoot) -ne $canonical -or
            $workspace.worktree -ne [IO.Path]::GetFullPath((Join-Path $canonical '.worktrees/pr-2125'))) {
            throw 'Trusted wrapper returned an unexpected workspace'
        }

        $mergeOutput = & $GitBash scripts/pr merge-run 2125 2>&1
        if ($LASTEXITCODE -ne 1 -or ($mergeOutput -join "`n") -notmatch 'requires a POSIX process group') {
            throw 'Native Windows did not fail closed before landing'
        }
        if (Invoke-FixtureGit -C $canonical for-each-ref refs/openclaw) {
            throw 'Native Windows created operation state'
        }
    } finally {
        Pop-Location
    }
    Write-Output 'Windows trusted wrapper handoff and fail-closed landing checks passed.'
} finally {
    $fixtureItem = Get-Item -LiteralPath $fixture
    if ($fixtureItem.Parent.FullName -eq $tempParent.TrimEnd([IO.Path]::DirectorySeparatorChar) -and
        -not ($fixtureItem.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Remove-Item -LiteralPath $fixtureItem.FullName -Recurse -Force
    }
}
