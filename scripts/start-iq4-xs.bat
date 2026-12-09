@echo off
chcp 65001 >nul
rem ---------------------------------------------------------------------------
rem  Qwen4-35B-A3B UD-IQ4_XS on an RX 9060 XT (gfx1200)
rem  Measured: 58.0 tok/s decode at 128K context, 4.25 bits per expert weight.
rem
rem  Two things this does that "strata launch" alone does not:
rem   1. kills orphaned engine processes -- a leftover strata-q4-lite.exe holds
rem      the pinned expert arena, drops free RAM to ~5 GB against a 10.7 GB PLE
rem      table, and collapses decode to ~20 tok/s (docs/05 pitfall 5)
rem   2. sets the two environment switches that measured best here
rem      (docs/04)
rem ---------------------------------------------------------------------------

set STRATA_ROOT=%~dp0..\..
if exist "%STRATA_ROOT%\control\bin\strata.cmd" goto found

rem Not next to the repo: set this to your Strata install directory.
set STRATA_ROOT=%STRATA_DIR%
if not exist "%STRATA_ROOT%\control\bin\strata.cmd" (
  echo Strata not found. Set STRATA_DIR to the folder holding control\bin\strata.cmd
  echo   the default is usually %%LOCALAPPDATA%%\Programs\Strata or where the installer put it.
  pause
  exit /b 1
)

:found
echo [1/3] Stopping any running instance...
pushd "%STRATA_ROOT%\control"
call bin\strata.cmd launch --stop >nul 2>&1
popd

echo [2/3] Removing orphaned engine processes...
taskkill /F /IM strata-q4-lite.exe >nul 2>&1
timeout /t 3 /nobreak >nul

echo [3/3] Starting UD-IQ4_XS (128K context, 4.25 bits)...
rem matrix-core prompt attention: off by default on Windows for gfx12
set STRATA_HIP_WMMA=1
rem gfx12 defaults this to 1 (tuned on R9700); on this card with this model =0
rem measured +2.7%.  See docs/04 -- it did NOT reproduce the reported +16-22%.
set STRATA_ATTN_LANECELL=0

pushd "%STRATA_ROOT%\control"
call bin\strata.cmd launch ^
  --family qwen4-35b-a3b ^
  --model UD-IQ4_XS ^
  --vision off ^
  --no-tui ^
  --yes ^
  --port 8080 ^
  --thinking off ^
  --effort off ^
  --mtp off
popd

echo.
echo ==========================================================
echo   OpenAI-compatible endpoint: http://127.0.0.1:8080/v1
echo   model id: qwen4-35b-a3b-ud-iq4_xs
echo   expected: ~58 tok/s decode at 128K context
echo ==========================================================
pause
