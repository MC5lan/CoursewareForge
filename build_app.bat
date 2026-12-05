@echo off
setlocal
rem ============================================================
rem  Courseware Forge - build script
rem  1) compile the C# shell with the in-box .NET Framework 3.5
rem     compiler (Windows 7 ships .NET 3.5.1, so no extra runtime)
rem  2) assemble dist\ with shell + embedded Python + engine
rem  Target: Windows 7 SP1 and later, 32-bit and 64-bit.
rem ============================================================

set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "SRC=%ROOT%\src\CoursewareForge"
set "DIST=%ROOT%\dist"
set "RUNTIME=%ROOT%\build\py38"
set "ENGINE=%ROOT%\build\engine"

rem .NET 3.5 csc is 32-bit only and lives under Framework (not Framework64).
set "CSC=%WINDIR%\Microsoft.NET\Framework\v3.5\csc.exe"
if not exist "%CSC%" (
    echo [build] .NET Framework 3.5 csc.exe not found.
    echo [build] Windows 7 ships it by default; on newer Windows enable
    echo [build] "Microsoft .NET Framework 3.5" from Windows Features.
    exit /b 1
)

if not exist "%DIST%" mkdir "%DIST%"

echo [build] compiling shell (C# 3, .NET 3.5, AnyCPU) ...
rem app.ico is used for both the exe resource and the runtime window icon.
if not exist "%SRC%\app.ico" (
    echo [build] ERROR: src\CoursewareForge\app.ico missing
    exit /b 1
)
"%CSC%" /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 ^
    /win32icon:"%SRC%\app.ico" ^
    /out:"%DIST%\CoursewareForge.exe" ^
    "%SRC%\MainForm.cs" "%SRC%\Theme.cs" "%SRC%\Controls.cs" ^
    "%SRC%\Bundle.cs" "%SRC%\Splash.cs" "%SRC%\Payload.cs" ^
    "%SRC%\AssemblyInfo.cs" ^
    "%SRC%\Engine.cs" "%SRC%\Cli.cs" ^
    /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll
if errorlevel 1 (
    echo [build] compile FAILED
    exit /b 1
)

if not exist "%RUNTIME%\python.exe" (
    echo [build] ERROR: %RUNTIME%\python.exe missing - run prepare_runtime.bat first.
    exit /b 1
)

echo [build] copying embedded python 3.8 (32-bit) ...
if not exist "%DIST%\runtime" mkdir "%DIST%\runtime"
xcopy /E /I /Y /Q "%RUNTIME%" "%DIST%\runtime" >nul

echo [build] copying engine ...
if not exist "%DIST%\engine" mkdir "%DIST%\engine"
xcopy /E /I /Y /Q "%ENGINE%" "%DIST%\engine" >nul

rem 去掉不需要的杂项，减小体积
if exist "%DIST%\runtime\__pycache__" rmdir /s /q "%DIST%\runtime\__pycache__"

echo.
echo [build] ok
echo    exe     : dist\CoursewareForge.exe
echo    runtime : dist\runtime\python.exe  ^(3.8 32-bit + UCRT app-local^)
echo    engine  : dist\engine\scripts
echo.
echo    verify  : dist\CoursewareForge.exe --check
echo.
exit /b 0
