param([Parameter(Position=0)][ValidateSet('install','run','rollback','check')][string]$Action='install',
      [string]$Archive, [string]$Root)
$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT' -or [Environment]::OSVersion.Version.Major -lt 10 -or -not [Environment]::Is64BitOperatingSystem) { throw 'Windows 10/11 x64 required.' }
if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64') { throw 'Native ARM64 is not validated.' }
$base = Join-Path $env:LOCALAPPDATA 'SSB Speech Lab\runtimes'
$runtime = Join-Path $base 'python-3.11.18-x64'
$private = Join-Path $runtime 'python\python.exe'
function Test-Python([string]$Exe) {
    if (-not (Test-Path -LiteralPath $Exe -PathType Leaf)) { return $false }
    try {
        & $Exe -c 'import sys,ssl,venv,ensurepip; assert (3,10) <= sys.version_info[:2] < (3,14); assert sys.maxsize > 2**32' 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}
$python = $null
if (Test-Python $private) { $python = $private }
if (-not $python -and $env:SSB_FORCE_PRIVATE_PYTHON -ne '1') {
    foreach ($name in @('python3.12.exe','python3.11.exe','python3.13.exe','python3.10.exe','python.exe')) {
        $cmd = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd -and $cmd.Source -notlike '*\WindowsApps\*' -and (Test-Python $cmd.Source)) { $python = $cmd.Source; break }
    }
}
if (-not $python) {
    if (Test-Path $runtime) { throw "Private Python is unusable; move $runtime aside and retry." }
    New-Item -ItemType Directory -Force -Path $base | Out-Null
    $tmp = Join-Path $base ([Guid]::NewGuid().ToString())
    New-Item -ItemType Directory -Path $tmp | Out-Null
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $asset = 'cpython-3.11.18+20261215-x86_64-pc-windows-msvc-install_only.tar.gz'
        $release = Invoke-RestMethod 'https://api.github.com/repos/astral-sh/python-build-standalone/releases/tags/20261215'
        $entry = @($release.assets | Where-Object { $_.name -eq $asset })
        if ($entry.Count -ne 1 -or $entry[0].digest -notmatch '^sha256:[a-f0-9]{64}$') { throw 'Missing upstream SHA-256 metadata.' }
        $file = Join-Path $tmp 'runtime.tar.gz'
        Write-Host 'Downloading private Python 3.11.18 ...'
        Invoke-WebRequest -UseBasicParsing -Uri $entry[0].browser_download_url -OutFile $file
        if ((Get-FileHash -Algorithm SHA256 $file).Hash.ToLowerInvariant() -ne $entry[0].digest.Substring(7)) { throw 'Runtime SHA-256 mismatch.' }
        Write-Host 'Runtime SHA-256 verified.'
        & tar.exe -xzf $file -C $tmp
        if ($LASTEXITCODE -ne 0) { throw 'Runtime extraction failed.' }
        if (-not (Test-Python (Join-Path $tmp 'python\python.exe'))) { throw 'Downloaded Python cannot run.' }
        New-Item -ItemType Directory -Path $runtime | Out-Null
        Move-Item -LiteralPath (Join-Path $tmp 'python') -Destination $runtime
        if (-not (Test-Python $private)) { throw 'Private runtime validation failed.' }
        $python = $private
    } finally { Remove-Item -LiteralPath $tmp -Recurse -Force }
}
$arguments = @((Join-Path $PSScriptRoot 'windows_manager.py'), $Action)
if ($Archive) { $arguments += @('--archive', $Archive) }
if ($Root) { $arguments += @('--root', $Root) }
& $python @arguments
exit $LASTEXITCODE
