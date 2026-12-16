param([string]$Version = '0.2.1')

$ErrorActionPreference = 'Stop'
if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw 'Use a version in MAJOR.MINOR.PATCH format.' }
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$studioRoot = (Get-Location).Path
$scratch = New-Item -ItemType Directory -Force -Path (Join-Path $studioRoot '.cache\installer')
$outputDirectory = New-Item -ItemType Directory -Force -Path (Join-Path $studioRoot 'artifacts')
$nsis = Join-Path $scratch.FullName 'nsis-3.12\makensis.exe'
if (-not (Test-Path -LiteralPath $nsis)) {
  $nsisZip = Join-Path $scratch.FullName 'nsis-3.12.zip'
  & curl.exe -fsSL --retry 3 'https://distfiles.macports.org/nsis/nsis-3.12.zip' -o $nsisZip
  if ($LASTEXITCODE -ne 0) { throw 'Could not download the NSIS compiler.' }
  $digest = (Get-FileHash -LiteralPath $nsisZip -Algorithm SHA256).Hash
  if ($digest -ne '56581F90DB321581C5381193D796FFFCF2D24B2F8FED2160A6C6A3BAA67F2C4F') {
    throw 'The NSIS compiler checksum did not match.'
  }
  Expand-Archive -LiteralPath $nsisZip -DestinationPath $scratch.FullName -Force
}
$node = Join-Path $studioRoot '.runtime\node-v22.22.0-win-x64'
$env:PATH = "$node;$env:PATH"
Push-Location (Join-Path $studioRoot 'frontend')
try {
  & npm.cmd run build
  if ($LASTEXITCODE -ne 0) { throw 'The frontend build failed.' }
} finally { Pop-Location }

$stage = New-Item -ItemType Directory -Path (Join-Path $scratch.FullName ('stage-' + [guid]::NewGuid().ToString('N')))
$staged = [Collections.Generic.List[string]]::new()
function Add-StudioPayload {
  param([string]$Relative)
  $target = Join-Path $stage.FullName $Relative
  $targetFolder = Split-Path -Parent $target
  New-Item -ItemType Directory -Force -Path $targetFolder | Out-Null
  Copy-Item -LiteralPath (Join-Path $studioRoot $Relative) -Destination $target
  $staged.Add($Relative)
}
foreach ($name in 'Start.cmd','Install.cmd','Update.cmd','Stop.cmd','Diagnostics.cmd','README.md','PROGRESS.md','LICENSE','THIRD_PARTY_NOTICES.md','SECURITY.md','requirements.lock','kokoro.lock','scripts\Windows.ps1','scripts\espeak_it.py','.runtime\uv.zip') {
  Add-StudioPayload $name
}
foreach ($folder in 'backend','docs','frontend\dist') {
  Get-ChildItem -LiteralPath (Join-Path $studioRoot $folder) -File -Recurse |
    Where-Object { ($_.Name -eq 'LICENSE' -or $_.Extension -in '.py','.txt','.md','.json','.yaml','.html','.js','.css','.woff2','.svg','.png') -and $_.FullName -notlike '*\__pycache__\*' } |
    ForEach-Object { Add-StudioPayload $_.FullName.Substring($studioRoot.Length+1) }
}
New-Item -ItemType File -Path (Join-Path $stage.FullName '.packaged') | Out-Null
$staged.Add('.packaged')
$removeList = Join-Path $scratch.FullName 'remove-payload.nsh'
$remove = foreach ($name in $staged) { 'Delete "$INSTDIR\' + $name + '"' }
$dirs = Get-ChildItem -LiteralPath $stage.FullName -Directory -Recurse | Sort-Object { $_.FullName.Length } -Descending
$remove += foreach ($dir in $dirs) { 'RMDir "$INSTDIR\' + $dir.FullName.Substring($stage.FullName.Length+1) + '"' }
Set-Content -LiteralPath $removeList -Encoding UTF8 -Value $remove

$setup = Join-Path $outputDirectory.FullName "LocalVoice-Studio-$Version-Setup-x64.exe"
& $nsis '/V2' "/DVERSION=$Version" "/DOUTPUT=$setup" "/DSTAGE=$($stage.FullName)" "/DREMOVE_LIST=$removeList" 'installer\LocalVoice.nsi'
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $setup)) { throw 'The installer build failed.' }
$hash = Get-FileHash -LiteralPath $setup -Algorithm SHA256
Set-Content -LiteralPath "$setup.sha256" -Encoding ASCII -Value ($hash.Hash.ToLowerInvariant() + '  ' + (Split-Path -Leaf $setup))
$hash | Format-List
