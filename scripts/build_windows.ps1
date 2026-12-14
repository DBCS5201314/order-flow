param([switch]$SkipInstall)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if ($env:OS -ne 'Windows_NT') { throw '请在 Windows x64 上构建。' }
if (-not $SkipInstall) { & (Join-Path $PSScriptRoot 'install_windows.ps1') }
$env:QT_QPA_PLATFORM = 'offscreen'
& .\.venv\Scripts\python.exe scripts\build_windows.py
if ($LASTEXITCODE -ne 0) { throw '测试、打包或 EXE 冒烟失败。' }
