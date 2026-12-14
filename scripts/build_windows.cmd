@echo off
setlocal
cd /d "%~dp0\.."
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (
    python scripts\prepare_windows_environment.py
  ) else (
    py -3 scripts\prepare_windows_environment.py
  )
  if errorlevel 1 goto failed_bootstrap
)
.venv\Scripts\python.exe scripts\check_build_environment.py
if errorlevel 1 goto failed_environment
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if errorlevel 1 goto failed_dependencies
set QT_QPA_PLATFORM=offscreen
.venv\Scripts\python.exe scripts\build_windows.py
if errorlevel 1 goto failed_build
echo Build completed.
pause
exit /b 0
:failed_bootstrap
echo Could not create the virtual environment. See the error above.
goto failed
:failed_environment
echo Interpreter check failed. See the specific architecture, ABI or version error above.
goto failed
:failed_dependencies
echo Dependency installation failed. This alone does not mean the Python version is wrong.
echo Check the first pip error, interpreter architecture, ABI, and configured package source.
goto failed
:failed_build
echo A test, packaging step, or EXE smoke check failed. See the first error above.
:failed
pause
exit /b 1
