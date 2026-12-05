@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv || goto :failed
    ) else (
        py -3.12 -m venv .venv || goto :failed
    )
)
".venv\Scripts\python.exe" -c "import libtorrent,PySide6,defusedxml,regex" >nul 2>nul
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install --only-binary=:all: -r requirements.txt || goto :failed
start "" ".venv\Scripts\pythonw.exe" "%~dp0mrtor_app.pyw" %*
exit /b 0

:failed
echo Could not start MrTor. Install Python 3.12 x64 and run the setup in README.md.
pause
exit /b 1
