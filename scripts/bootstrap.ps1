<#
.SYNOPSIS
Prepare the development environment on Windows x64 with the pinned tools.

.DESCRIPTION
Uses the uv in PATH if it is the version pinned in pyproject.toml. Otherwise it installs
that version in .tools/uv, after checking its SHA-256. It never changes PATH or any other
global setting. Then it installs the pinned Python and the locked dependencies in .venv.

.PARAMETER SkipChecks
Do not run lint, format and type checks at the end.
#>
[CmdletBinding()]
param([switch]$SkipChecks)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path -Parent $PSScriptRoot

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program $($Arguments -join ' ') failed ($LASTEXITCODE)" }
}

function Test-UvVersion([string]$Program, [string]$Version) {
    # Run outside the repository: another version refuses to start in it.
    Push-Location ([IO.Path]::GetTempPath())
    try { return ((& $Program --version) -split ' ')[1] -eq $Version } finally { Pop-Location }
}

$project = Get-Content (Join-Path $root 'pyproject.toml') -Raw
if ($project -notmatch '(?m)^required-version = "==([0-9.]+)"') { throw 'uv is not pinned' }
$version = $Matches[1]

$installed = Get-Command uv -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1
$local = Join-Path $root '.tools/uv/uv.exe'
if ($installed -and (Test-UvVersion $installed.Source $version)) {
    $uv = $installed.Source
}
elseif ((Test-Path $local) -and (Test-UvVersion $local $version)) {
    $uv = $local
}
else {
    $asset = 'uv-x86_64-pc-windows-msvc.zip'
    $pin = Select-String -Path (Join-Path $root 'tools/uv/SHA256SUMS') -SimpleMatch $asset
    if (-not $pin) { throw "tools/uv/SHA256SUMS has no entry for $asset" }
    $hash = ($pin.Line -split '\s+')[0]
    $folder = Join-Path $root '.tools/uv'
    New-Item -ItemType Directory -Force $folder | Out-Null
    $archive = Join-Path $folder $asset
    Write-Host "Installing uv $version in .tools/uv"
    Invoke-WebRequest -UseBasicParsing -OutFile $archive `
        "https://github.com/astral-sh/uv/releases/download/$version/$asset"
    if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne $hash) {
        Remove-Item $archive
        throw 'The SHA-256 of uv does not match tools/uv/SHA256SUMS'
    }
    Expand-Archive $archive $folder -Force
    Remove-Item $archive
    if (-not (Test-UvVersion $local $version)) { throw 'Unexpected uv version in .tools/uv' }
    $uv = $local
}

Push-Location $root
try {
    Invoke-Checked $uv @('python', 'install')
    Invoke-Checked $uv @('sync', '--locked')
    if (-not $SkipChecks) {
        Invoke-Checked $uv @('run', '--locked', 'ruff', 'check', '.')
        Invoke-Checked $uv @('run', '--locked', 'ruff', 'format', '--check', '.')
        Invoke-Checked $uv @('run', '--locked', 'mypy')
    }
}
finally { Pop-Location }

Write-Host "Environment ready: uv $version, Python $((Get-Content (Join-Path $root '.python-version')).Trim())"
foreach ($tool in 'ffmpeg', 'ffprobe') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Warning "$tool is not in PATH: the media integration tests will be skipped"
    }
}
if ($uv -eq $local) {
    Write-Host 'VS Code terminals find this uv. In other terminals, run first:'
    Write-Host "  `$env:Path = `"`$PWD\.tools\uv;`$env:Path`""
}
