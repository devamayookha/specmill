#requires -Version 5.1
[CmdletBinding()]
param(
    [string]$ClickPath = (Join-Path $env:USERPROFILE "click-factory-input"),
    [string]$OutputPath = (Join-Path $env:USERPROFILE "specmill-factory-output"),
    [int]$TargetCount = 5,
    [int]$CandidateCount = 15,
    [int]$TimeoutSeconds = 1800,
    [int]$HarborTimeoutSeconds = 1800
)

$ErrorActionPreference = "Stop"
$BaseCommit = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
$ExpectedRemote = "https://github.com/pallets/click.git"
$RepositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ClickPath = [System.IO.Path]::GetFullPath($ClickPath)
$OutputPath = [System.IO.Path]::GetFullPath($OutputPath)

if ($TargetCount -lt 1 -or $CandidateCount -lt 1) {
    throw "TargetCount and CandidateCount must both be positive integers."
}
if ($TimeoutSeconds -lt 1 -or $HarborTimeoutSeconds -lt 1) {
    throw "Timeout values must both be positive integers."
}

function Invoke-Git {
    param([string[]]$GitArguments, [string]$WorkingDirectory)
    $result = & git -C $WorkingDirectory @GitArguments
    if ($LASTEXITCODE -ne 0) {
        throw ('Git command failed in ' + $WorkingDirectory + ': ' + ($GitArguments -join ' '))
    }
    return ($result -join "`n").Trim()
}

function Test-PathInside {
    param([string]$Child, [string]$Parent)
    $parentPath = [System.IO.Path]::GetFullPath($Parent).TrimEnd([System.IO.Path]::DirectorySeparatorChar) + [System.IO.Path]::DirectorySeparatorChar
    $childPath = [System.IO.Path]::GetFullPath($Child)
    return $childPath.StartsWith($parentPath, [System.StringComparison]::OrdinalIgnoreCase)
}

Write-Host "SpecMill factory demo" -ForegroundColor Cyan
Write-Host "Repository: $RepositoryRoot"
Write-Host "Click input: $ClickPath"
Write-Host "Output: $OutputPath"
Write-Host "Pinned Click commit: $BaseCommit"

if (
    $OutputPath -eq $RepositoryRoot -or
    (Test-PathInside -Child $OutputPath -Parent $RepositoryRoot) -or
    (Test-PathInside -Child $RepositoryRoot -Parent $OutputPath)
) {
    throw "OutputPath must be completely separate from the SpecMill repository."
}
if (
    $OutputPath -eq $ClickPath -or
    (Test-PathInside -Child $OutputPath -Parent $ClickPath) -or
    (Test-PathInside -Child $ClickPath -Parent $OutputPath)
) {
    throw "OutputPath must be completely separate from the Click checkout."
}
if (
    $ClickPath -eq $RepositoryRoot -or
    (Test-PathInside -Child $ClickPath -Parent $RepositoryRoot) -or
    (Test-PathInside -Child $RepositoryRoot -Parent $ClickPath)
) {
    throw "Use a separate Click checkout with no parent/child overlap with the SpecMill repository."
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "Git is not installed or not on PATH."
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI is not installed or not on PATH."
}

$pythonVenv = Join-Path $RepositoryRoot ".venv\Scripts\python.exe"
if (Test-Path $pythonVenv) {
    $Python = $pythonVenv
} else {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) { throw "Python is not installed or not on PATH." }
    $Python = $pythonCommand.Source
}

$specmillExe = Join-Path $RepositoryRoot ".venv\Scripts\specmill.exe"
if (Test-Path $specmillExe) {
    $SpecMillCommand = $specmillExe
    $SpecMillIsPythonModule = $false
} else {
    $SpecMillCommand = $Python
    $SpecMillIsPythonModule = $true
}

$provider = if ($env:SPECMILL_PROVIDER) { $env:SPECMILL_PROVIDER.Trim().ToLowerInvariant() } else { "openai-compatible" }
if ($provider -in @("openai-compatible", "openai")) {
    if ([string]::IsNullOrWhiteSpace($env:SPECMILL_API_BASE_URL)) {
        throw "SPECMILL_API_BASE_URL is required for the OpenAI-compatible provider."
    }
    if ([string]::IsNullOrWhiteSpace($env:SPECMILL_MODEL)) {
        throw "SPECMILL_MODEL is required for the OpenAI-compatible provider."
    }
    $providerName = if ($env:SPECMILL_PROVIDER_NAME) { $env:SPECMILL_PROVIDER_NAME.Trim().ToLowerInvariant() } else { "" }
    if ($providerName -eq "google-gemini-api" -and [string]::IsNullOrWhiteSpace($env:SPECMILL_API_KEY)) {
        throw "SPECMILL_API_KEY must be set for the configured Google Gemini API provider."
    }
} elseif ($provider -in @("claude-code", "claude")) {
    if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
        throw "Claude Code CLI was selected but 'claude' is not on PATH."
    }
} else {
    throw ("Unsupported SPECMILL_PROVIDER '" + $provider + "'.")
}

$importCheck = & $Python -c "import specmill, pytest; print('SpecMill and pytest imports passed')"
if ($LASTEXITCODE -ne 0) {
    throw 'SpecMill or pytest is not installed in the selected Python environment. Install with: python -m pip install -e ".[dev]"'
}
Write-Host $importCheck

if (-not (Test-Path $ClickPath)) {
    $parent = Split-Path -Parent $ClickPath
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    Write-Host "Cloning the approved Click repository..."
    & git clone $ExpectedRemote $ClickPath
    if ($LASTEXITCODE -ne 0) { throw "Click clone failed." }
}

if (-not (Test-Path (Join-Path $ClickPath ".git"))) {
    throw "ClickPath exists but is not a Git checkout."
}

$origin = Invoke-Git -WorkingDirectory $ClickPath -GitArguments @("remote", "get-url", "origin")
if ($origin -ne $ExpectedRemote) {
    throw ("Click origin mismatch. Expected " + $ExpectedRemote + "; received " + $origin)
}

$workingTree = Invoke-Git -WorkingDirectory $ClickPath -GitArguments @("status", "--porcelain")
if (-not [string]::IsNullOrWhiteSpace($workingTree)) {
    throw ("Click checkout is not clean. Refusing to overwrite local changes:`n" + $workingTree)
}

Write-Host "Fetching the pinned Click commit..."
Invoke-Git -WorkingDirectory $ClickPath -GitArguments @("fetch", "--depth", "1", "origin", $BaseCommit) | Out-Null
Invoke-Git -WorkingDirectory $ClickPath -GitArguments @("checkout", "--detach", $BaseCommit) | Out-Null
$actualCommit = Invoke-Git -WorkingDirectory $ClickPath -GitArguments @("rev-parse", "HEAD")
if ($actualCommit -ne $BaseCommit) {
    throw ("Click baseline mismatch: expected " + $BaseCommit + ", found " + $actualCommit)
}
$workingTree = Invoke-Git -WorkingDirectory $ClickPath -GitArguments @("status", "--porcelain")
if (-not [string]::IsNullOrWhiteSpace($workingTree)) {
    throw "Click checkout is not clean after pinning."
}
Write-Host ("Verified Click baseline: " + $actualCommit) -ForegroundColor Green

Write-Host "Checking Docker..."
$dockerInfo = & docker info --format "{{.ServerVersion}}" 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Docker is not ready. Start Docker Desktop / Docker Engine before running the factory."
}
Write-Host ("Docker server: " + $dockerInfo)

$harborExe = Join-Path $RepositoryRoot ".venv\Scripts\harbor.exe"
if (Test-Path $harborExe) {
    $harborPath = $harborExe
} else {
    $harborCommand = Get-Command harbor -ErrorAction SilentlyContinue
    if (-not $harborCommand) {
        throw "Harbor CLI is not installed or not on PATH. Install Harbor 0.25.x in the selected environment."
    }
    $harborPath = $harborCommand.Source
}

$harborVersion = & $harborPath --version 2>&1
if ($LASTEXITCODE -ne 0 -or ($harborVersion -join " ") -notmatch "0\.25\.") {
    throw ("Harbor 0.25.x is required. Reported version: " + ($harborVersion -join " "))
}
Write-Host ("Harbor: " + ($harborVersion -join " ")) -ForegroundColor Green

if (Test-Path $OutputPath) {
    $existing = @(Get-ChildItem -LiteralPath $OutputPath -Force)
    if ($existing.Count -gt 0) {
        throw ("Output directory must be new or empty: " + $OutputPath)
    }
} else {
    New-Item -ItemType Directory -Path $OutputPath -Force | Out-Null
}

$arguments = @(
    "factory",
    "--repo", $ClickPath,
    "--base-commit", $BaseCommit,
    "--expected-remote", $ExpectedRemote,
    "--output", $OutputPath,
    "--target-count", $TargetCount,
    "--candidate-count", $CandidateCount,
    "--timeout-seconds", $TimeoutSeconds,
    "--harbor-timeout-seconds", $HarborTimeoutSeconds
)

Write-Host ""
Write-Host "Starting factory run..." -ForegroundColor Cyan
if ($SpecMillIsPythonModule) {
    & $SpecMillCommand -m specmill.cli @arguments
} else {
    & $SpecMillCommand @arguments
}
$factoryExitCode = $LASTEXITCODE

$summaryPath = Join-Path $OutputPath "pipeline-summary.json"
if (-not (Test-Path $summaryPath)) {
    throw ("Factory did not create pipeline-summary.json. Exit code: " + $factoryExitCode + ". Inspect console output and provider configuration.")
}

$summary = Get-Content -LiteralPath $summaryPath -Raw | ConvertFrom-Json
Write-Host ""
Write-Host "FACTORY SUMMARY" -ForegroundColor Cyan
Write-Host ("Status: " + $summary.status)
Write-Host ("Provider: " + $summary.model_provider)
Write-Host ("Model: " + $summary.model)
Write-Host ("Proposals generated: " + $summary.proposal_count_generated)
Write-Host ("Structurally valid: " + $summary.structurally_valid_count)
Write-Host ("Absence verified: " + $summary.absence_verified_count)
Write-Host ("Qualified tasks: " + $summary.qualified_task_count + "/" + $summary.target_task_count)
Write-Host ("Target met: " + $summary.target_met)
Write-Host ("Summary: " + $summaryPath)

if (-not $summary.target_met -or $summary.qualified_task_count -lt $TargetCount) {
    Write-Warning "The factory run did not meet the requested target. Keep the summary and rejection evidence; do not report it as a completed run."
    exit 2
}
if ($factoryExitCode -ne 0) {
    Write-Warning ("Factory process returned exit code " + $factoryExitCode + " despite a target-met summary. Review logs before accepting.")
    exit $factoryExitCode
}

Write-Host "The requested qualified-task target was reached and recorded." -ForegroundColor Green
