# Sizes that make a Windows computer slow or full, as JSON. Reads only. Used by scripts/lib/winsize.py.
$ErrorActionPreference = "SilentlyContinue"
function Size($path) { [long](Get-ChildItem -LiteralPath $path -Recurse -Force -File | Measure-Object Length -Sum).Sum }
$c = Get-PSDrive C
$disks = @(Get-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss\* | ForEach-Object {
  $file = Join-Path ($_.BasePath -replace '^\\\\\?\\', '') 'ext4.vhdx'
  [pscustomobject]@{ name = $_.DistributionName; path = $file; size = [long](Get-Item -LiteralPath $file).Length }
})
$sense = (Get-ItemProperty HKCU:\Software\Microsoft\Windows\CurrentVersion\StorageSense\Parameters\StoragePolicy).'01'
[pscustomobject]@{
  free = [long]$c.Free; used = [long]$c.Used; storage_sense = [bool]$sense
  folders = [pscustomobject]@{ 'User temp' = Size $env:TEMP; 'System temp' = Size "$env:SystemRoot\Temp"; 'Crash dumps' = Size "$env:LOCALAPPDATA\CrashDumps"; 'Update downloads' = Size "$env:SystemRoot\SoftwareDistribution\Download" }
  wsl_disks = $disks
} | ConvertTo-Json -Compress -Depth 4
