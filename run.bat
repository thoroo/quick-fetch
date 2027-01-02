@echo off
setlocal
pushd "%~dp0" || exit /b 1

set "VENV_PYTHON=.venv\Scripts\python.exe"
set "QUICK_FETCH_WINDOWS_LAUNCHER=1"
set "RESULT=1"

if not exist "%VENV_PYTHON%" (
    echo:
    echo Virtual environment not found.
    choice /m "Do you want to create a virtual environment and install requirements?"
    if errorlevel 2 goto finish
    echo Creating virtual environment...
    python -m venv ".venv"
    if errorlevel 1 goto finish

    echo Installing requirements...
    "%VENV_PYTHON%" -m pip install -r "requirements.txt" --quiet --disable-pip-version-check
    if errorlevel 1 goto finish
    echo Requirements installed.
)

"%VENV_PYTHON%" -m quick_fetch %*
set "RESULT=%ERRORLEVEL%"

:finish
popd
exit /b %RESULT%
