@echo off
chcp 65001 >nul
rem ---------------------------------------------------------------------------
rem  Qwen4-35B-A3B UD-IQ4_XS on an RX 9060 XT (gfx1200) -- MTP draft layer ON
rem  Measured: 81.7 tok/s median decode at 128K (vs 61.8 with the drafter off),
rem  4.25 bits per expert weight. Same model, same pack, one variable.
rem
rem  Why this does not just add "--mtp on" to start-iq4-xs.bat: for a GGUF build
rem  "strata launch" writes the .strata sidecar path, finds no dense.bin there,
rem  and drops the draft layer without saying so (docs/05 pitfall 8). So: build
rem  the runtime once, patch the run config to point at the DIRECTORY, and start
rem  serve\server.py with that config.
rem ---------------------------------------------------------------------------

set STRATA_ROOT=%~dp0..\..
if exist "%STRATA_ROOT%\control\bin\strata.cmd" goto found

rem Not next to the repo: set this to your Strata install directory.
set STRATA_ROOT=%STRATA_DIR%
if not exist "%STRATA_ROOT%\control\bin\strata.cmd" (
  echo Strata not found. Set STRATA_DIR to the folder holding control\bin\strata.cmd
  pause
  exit /b 1
)

:found
set PY=%STRATA_ROOT%\control\python\python.exe

echo [1/4] Stopping any running instance...
pushd "%STRATA_ROOT%\control"
call bin\strata.cmd launch --stop >nul 2>&1
popd
taskkill /F /IM strata.exe >nul 2>&1
taskkill /F /IM strata-q4-lite.exe >nul 2>&1
timeout /t 3 /nobreak >nul

echo [2/4] Building the drafter runtime and patching the run config...
"%PY%" "%~dp0enable-mtp.py" --strata "%STRATA_ROOT%"
if errorlevel 1 (
  echo enable-mtp.py failed -- see the message above
  pause
  exit /b 1
)

echo [3/4] Starting UD-IQ4_XS + MTP (128K context)...
rem gfx1200 switches measured on this card (docs/04)
set STRATA_HIP_WMMA=1
set STRATA_ATTN_LANECELL=0

set CFG=%LOCALAPPDATA%\Strata\install\strata-qwen4-35b-a3b-ud-iq4_xs-mtp.json
if not exist "%CFG%" (
  echo Run config not found: %CFG%
  pause
  exit /b 1
)

pushd "%STRATA_ROOT%\control"
start "Strata IQ4_XS + MTP" /min "%PY%" "serve\server.py" --engine strata --config "%CFG%" --port 8080
popd

echo [4/4] Waiting for the model to load (about 60-120 s)...
set /a n=0
:wait
timeout /t 5 /nobreak >nul
set /a n+=5
curl -s -o nul -m 3 http://127.0.0.1:8080/v1/models
if errorlevel 1 if %n% lss 300 goto wait

echo.
echo ==========================================================
echo   OpenAI-compatible endpoint: http://127.0.0.1:8080/v1
echo   model id: qwen4-35b-a3b-ud-iq4_xs
echo   expected: ~82 tok/s decode at 128K (drafter on)
echo   log: %LOCALAPPDATA%\Strata\install\strata-qwen4-35b-a3b-ud-iq4_xs-mtp.log
echo   look for: "strata mtp: draft layer loaded" and "drafts accepted N of M"
echo   stop: taskkill /F /IM strata.exe
echo ==========================================================
pause
