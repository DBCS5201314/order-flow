$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    if ($env:pythonLocation) {
        & (Join-Path $env:pythonLocation 'python.exe') scripts\prepare_windows_environment.py
    } elseif (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 scripts\prepare_windows_environment.py
    } else {
        python scripts\prepare_windows_environment.py
    }
    if ($LASTEXITCODE -ne 0) { throw '构建机需要 Python 3.11–3.14 x64（最终用户无需安装）。' }
}
& .\.venv\Scripts\python.exe scripts\check_build_environment.py
if ($LASTEXITCODE -ne 0) { throw '解释器检查失败，请查看上方架构、ABI 或版本的具体原因。' }
& .\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if ($LASTEXITCODE -ne 0) { throw '依赖安装失败；请查看 pip 首个错误。这并不一定是 Python 版本问题。' }
