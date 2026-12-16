param(
  [ValidateSet('Install','Update','Start','Stop','Diagnostics')][string]$Action,
  [switch]$NoWindow,
  [switch]$Kokoro,
  [switch]$Offline,
  [switch]$Packaged
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$studioRoot = (Get-Location).Path
if (Test-Path -LiteralPath '.packaged') { $Packaged = $true }
$runtime = Join-Path $studioRoot '.runtime'
$python = Join-Path $studioRoot '.venv\Scripts\python.exe'
$uv = Join-Path $runtime 'uv.exe'
$node = Join-Path $runtime 'node-v22.22.0-win-x64'
$url = 'http://127.0.0.1:8765'
$pidFile = Join-Path $runtime 'studio.pid'
$env:UV_CACHE_DIR = if ($env:LVS_INSTALL_CACHE) { $env:LVS_INSTALL_CACHE } else { Join-Path $studioRoot '.cache\uv' }
$env:UV_PYTHON_INSTALL_DIR = if ($env:LVS_PYTHON_STORE) { $env:LVS_PYTHON_STORE } else { Join-Path $runtime 'python' }
$env:UV_LINK_MODE = 'copy'
$env:npm_config_cache = Join-Path $studioRoot '.cache\npm'

function Invoke-StudioCommand {
  param([string]$Executable, [string[]]$Arguments)
  & $Executable @Arguments
  if ($LASTEXITCODE -ne 0) { throw "$Executable exited with code $LASTEXITCODE" }
}

function Get-StudioHealth {
  try {
    $result = Invoke-RestMethod "$url/api/health" -TimeoutSec 2
    if ($result.app -eq 'LocalVoice Studio') { return $result }
  } catch {}
}

function Show-StudioDiagnostics {
  param([switch]$NativeOnly)
  Write-Host "System $([Environment]::OSVersion.Version), x64 $([Environment]::Is64BitOperatingSystem)"
  Write-Host "CPU $env:PROCESSOR_IDENTIFIER"
  $disk = Get-PSDrive -Name ((Get-Item -LiteralPath $studioRoot).PSDrive.Name)
  Write-Host ("Free space on the project volume {0:N1} GiB" -f ($disk.Free / 1GB))
  if (Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue) {
    Invoke-StudioCommand 'nvidia-smi.exe' @('--query-gpu=name,driver_version,compute_cap,memory.total,memory.used','--format=csv')
  } else { Write-Warning 'nvidia-smi was not found. CUDA requires a working NVIDIA driver.' }
  if (-not $NativeOnly -and (Test-Path -LiteralPath $python)) {
    & $python -m backend.diagnostics
  }
}

function Install-Studio {
  if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 is required.' }
  if ((Test-Path -LiteralPath $pidFile) -and (Get-StudioHealth)) { throw 'Close this installation with Stop.cmd before updating.' }
  Show-StudioDiagnostics -NativeOnly
  $disk = Get-PSDrive -Name ((Get-Item -LiteralPath $studioRoot).PSDrive.Name)
  if ($disk.Free -lt 12GB -and -not (Test-Path -LiteralPath $python)) { throw 'Free 12 GiB for the runtime and cache.' }
  New-Item -ItemType Directory -Force -Path $runtime | Out-Null
  if (-not (Test-Path -LiteralPath $uv)) {
    $zip = Join-Path $runtime 'uv.zip'
    if (-not (Test-Path -LiteralPath $zip)) {
      if ($Offline) { throw 'The uv runtime is missing. Run Install.cmd with an internet connection first.' }
      Invoke-StudioCommand 'curl.exe' @('-fSL','--retry','3','https://github.com/astral-sh/uv/releases/download/0.9.26/uv-x86_64-pc-windows-msvc.zip','-o',$zip)
    }
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne 'EB02FD95D8E0EED462B4A67ECDD320D865B38C560BFFCDA9A0B87EC944BDF036') {
      throw 'The uv runtime checksum did not match.'
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $runtime -Force
  }
  if (-not $Packaged -and -not (Test-Path -LiteralPath (Join-Path $node 'node.exe'))) {
    if ($Offline) { throw 'Local Node.js is missing. Run Install.cmd with an internet connection first.' }
    $zip = Join-Path $runtime 'node.zip'
    Invoke-StudioCommand 'curl.exe' @('-fSL','--retry','3','https://nodejs.org/dist/v22.22.0/node-v22.22.0-win-x64.zip','-o',$zip)
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne 'C97FA376D2BECDC8863FCD3CA2DD9A83A9F3468EE7CCF7A6D076EC66A645C77A') {
      throw 'The Node.js runtime checksum did not match.'
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $runtime -Force
  }
  if ($Offline) { $env:UV_OFFLINE = '1' }
  if (-not (Test-Path -LiteralPath $python)) { Invoke-StudioCommand $uv @('venv','--python','3.11.14','.venv') }
  Invoke-StudioCommand $uv @('pip','install','--python',$python,'--no-deps','--index','https://download.pytorch.org/whl/cu128','--index-strategy','unsafe-best-match','-r','requirements.lock')
  if ($Kokoro -or (Test-Path -LiteralPath (Join-Path $runtime 'kokoro\Scripts\python.exe'))) {
    $kPython = Join-Path $runtime 'kokoro\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $kPython)) {
      Invoke-StudioCommand $uv @('venv','--python','3.11.14',(Join-Path $runtime 'kokoro'))
    }
    Invoke-StudioCommand $uv @('pip','install','--python',$kPython,'--no-deps','-r','kokoro.lock')
  }
  if ($Packaged) {
    if (-not (Test-Path -LiteralPath 'frontend\dist\index.html')) { throw 'The compiled frontend is missing.' }
  } else {
    $env:PATH = "$node;$env:PATH"
    Push-Location (Join-Path $studioRoot 'frontend')
    try {
      $npmArgs = @('ci','--no-fund','--no-audit')
      if ($Offline) { $npmArgs += '--offline' }
      Invoke-StudioCommand 'npm.cmd' $npmArgs
      Invoke-StudioCommand 'npm.cmd' @('run','build')
    } finally { Pop-Location }
  }
  Show-StudioDiagnostics
  Write-Host 'Installation complete. Run Start.cmd and choose optional downloads in AI Models.'
}

try {
  switch ($Action) {
    'Install' { Install-Studio }
    'Update' { Install-Studio }
    'Diagnostics' { Show-StudioDiagnostics }
    'Start' {
      if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath 'frontend\dist\index.html')) {
        throw 'Run Install.cmd to set up the runtime first.'
      }
      $health = Get-StudioHealth
      if ($health -and (-not (Test-Path -LiteralPath $pidFile) -or $health.pid -ne (Get-Content -Raw -LiteralPath $pidFile | ConvertFrom-Json).pid)) {
        throw 'Port 8765 is already used by another installation. Stop that instance before starting this one.'
      }
      if (-not $health) {
        New-Item -ItemType Directory -Force -Path $runtime | Out-Null
        $proc = Start-Process -FilePath $python -ArgumentList '-m','backend.launch' -WorkingDirectory $studioRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime 'studio.out.log') -RedirectStandardError (Join-Path $runtime 'studio.err.log')
        for ($i=0; $i -lt 60 -and -not $proc.HasExited; $i++) {
          Start-Sleep -Milliseconds 400
          if (Get-StudioHealth) { break }
        }
        if (-not (Get-StudioHealth)) { throw 'The server did not start. Check .runtime\studio.err.log and port 8765.' }
      }
      if (-not $NoWindow) {
        $edge = Join-Path ([Environment]::GetEnvironmentVariable('ProgramFiles(x86)')) 'Microsoft\Edge\Application\msedge.exe'
        if (-not (Test-Path -LiteralPath $edge)) { $edge = Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe' }
        if (-not (Test-Path -LiteralPath $edge)) { throw "Microsoft Edge was not found. Open $url in your browser." }
        $profile = Join-Path $runtime 'edge'
        Start-Process -FilePath $edge -ArgumentList @("--app=$url","--user-data-dir=""$profile""",'--no-first-run','--disable-background-networking','--disable-sync','--disable-component-update','--disable-extensions','--proxy-server=http://127.0.0.1:1','"--proxy-bypass-list=127.0.0.1;localhost"') -WindowStyle Normal
      }
      Write-Host "LocalVoice Studio is listening at $url"
    }
    'Stop' {
      if (-not (Test-Path -LiteralPath $pidFile)) { Write-Host 'LocalVoice Studio is already stopped.'; exit }
      $state = Get-Content -Raw -LiteralPath $pidFile | ConvertFrom-Json
      $health = Get-StudioHealth
      if (-not $health -or $health.pid -ne $state.pid) { throw 'The server process could not be identified. Check the logs.' }
      Invoke-RestMethod "$url/api/internal/stop" -Method Post -Headers @{'X-Studio-Stop'=$state.token} -TimeoutSec 5 | Out-Null
      for ($i=0; $i -lt 60 -and (Test-Path -LiteralPath $pidFile); $i++) { Start-Sleep -Milliseconds 300 }
      if (Test-Path -LiteralPath $pidFile) { throw 'Shutdown is still in progress. Check the logs.' }
      Write-Host 'LocalVoice Studio stopped.'
    }
  }
} catch {
  Write-Host $_.Exception.Message -ForegroundColor Red
  exit 1
}
