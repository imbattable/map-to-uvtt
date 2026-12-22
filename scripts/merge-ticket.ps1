<#
.SYNOPSIS
Merges a ticket branch into the branch checked out here, then runs the check on the result.

.DESCRIPTION
Fast-forwards when it can, otherwise makes a merge commit. Either way scripts\check.ps1
runs on the merged tip, because a fast-forward never triggers the git hooks.

Exit codes:
  0  merged, check passes
  1  check failed (the merge is rolled back) or the working tree was not clean
  2  conflicts: the merge is left in progress for a person or a merger agent to resolve

.EXAMPLE
scripts\merge-ticket.ps1 ticket/07
#>
param([Parameter(Mandatory)][string]$Branch)

Set-Location (git rev-parse --show-toplevel)
if (git status --porcelain --untracked-files=no) {
    Write-Host "Working tree has uncommitted changes; commit or stash them first."
    exit 1
}
$before = git rev-parse HEAD

git merge --ff-only --quiet $Branch 2>$null
if ($LASTEXITCODE) {
    # The check below covers the merge commit, so the pre-merge-commit hook would only repeat it.
    git merge --no-edit --no-verify --quiet $Branch
    if ($LASTEXITCODE) {
        if (git diff --name-only --diff-filter=U) {
            Write-Host "Conflicts in:"
            git diff --name-only --diff-filter=U
            exit 2
        }
        exit 1
    }
}

pwsh -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\check.ps1"
if ($LASTEXITCODE) {
    git reset --hard --quiet $before
    Write-Host "Check failed; rolled back to $before."
    exit 1
}
Write-Host "Merged $Branch; tip is $(git rev-parse --short HEAD)."
