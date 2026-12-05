@echo off
setlocal enabledelayedexpansion
rem ============================================================
rem  prepare_runtime.bat
rem  构建内置 Python 运行时（只需跑一次，产物在 build\ 下）
rem
rem  产物:
rem    build\py38\        Python 3.8.10 32 位 + 依赖 + Win7 UCRT
rem    build\engine\      pptx/enbx 转换引擎脚本与资源
rem
rem  需要的源料（都已放在 build\ 下，或从离线包解出）:
rem    build\wheels\*.whl                       cp38 win32 wheels
rem    build\kbcab\                             已解开的 KB2999226 cab
rem ============================================================

set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "B=%ROOT%\build"
set "PY=%B%\py38\python.exe"

if not exist "%PY%" (
    echo [1/4] extracting python 3.8.10 embeddable ...
    if not exist "%B%\py38win32.zip" (
        echo [error] missing %B%\py38win32.zip
        echo         download: https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-win32.zip
        exit /b 1
    )
    if exist "%B%\py38" rmdir /s /q "%B%\py38"
    mkdir "%B%\py38"
    tar -xf "%B%\py38win32.zip" -C "%B%\py38"
)

echo [2/4] enabling site-packages in python38._pth ...
> "%B%\py38\python38._pth" echo python38.zip
>>"%B%\py38\python38._pth" echo .
>>"%B%\py38\python38._pth" echo Lib\site-packages
>>"%B%\py38\python38._pth" echo.
>>"%B%\py38\python38._pth" echo #import site

echo [3/4] installing wheels ...
if not exist "%B%\py38\Lib\site-packages\pptx" (
    "%PY%" "%B%\install_wheels.py" "%B%\wheels" "%B%\py38\Lib\site-packages"
) else (
    echo       already installed, skip
)

echo [4/4] installing Windows 7 UCRT (app-local) ...
if not exist "%B%\kbcab" (
    echo [error] missing %B%\kbcab
    echo         expand the official patch first:
    echo           expand -F:* Windows6.1-KB2999226-x86.msu kbext
    echo           expand -F:* kbext\Windows6.1-KB2999226-x86.cab kbcab
    exit /b 1
)
"%PY%" "%B%\install_ucrt_win7.py" "%B%\py38"

echo.
echo [verify] python + deps
"%PY%" -c "import sys,pptx,PIL,lxml.etree;print('  python',sys.version.split()[0],'(32-bit)' if sys.maxsize<2**32 else '(64-bit)');print('  pptx',pptx.__version__);print('  pillow',PIL.__version__);print('  lxml ok')"
if errorlevel 1 (
    echo [error] runtime self-test FAILED
    exit /b 1
)
echo.
echo [ok] runtime ready -^> build\py38
echo      now run build_app.bat to assemble dist\
exit /b 0
