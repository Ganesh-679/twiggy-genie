@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call ".venv\Scripts\activate.bat" || exit /b 1
set "TWIGGY_LIVE_CHAT="
set "REPORT=%TEMP%\twiggy-check-%RANDOM%-%RANDOM%"
mkdir "%REPORT%" || exit /b 1
echo Reports in "%REPORT%"
cd backend || exit /b 1
python -m compileall -q app tests scripts || exit /b 1
python -m pip check || exit /b 1
if /i "%~1"=="resume" goto recheck
python -m alembic check || exit /b 1
python -m pytest tests -q --tb=short --junitxml="%REPORT%\tests.xml" || exit /b 1
goto evaluate
:recheck
echo Targeted recheck only. Run without arguments for a full regression.
python -m pytest tests/test_local_meal.py tests/test_auth_connection.py -q --tb=short --junitxml="%REPORT%\local.xml" || exit /b 1
python -m scripts.recheck_budget "%REPORT%" || exit /b 1
:evaluate
python -m scripts.verify_intents --out "%REPORT%" || exit /b 1
cd ..\frontend || exit /b 1
call npm ci --no-audit --no-fund || exit /b 1
call npm run build || exit /b 1
cd ..\backend || exit /b 1
python -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',8060)); s.close()" || exit /b 1
start "Twiggy combined service" cmd /k "python -m uvicorn app.production:create_app --factory --host 127.0.0.1 --port 8060"
curl.exe --noproxy "*" -fsS --max-time 15 --retry 8 --retry-delay 2 --retry-connrefused http://127.0.0.1:8060/ready || exit /b 1
python -m scripts.check_public http://127.0.0.1:8060 || exit /b 1
echo Local checks finished. Inspect REVIEW cases in "%REPORT%".
start "" http://127.0.0.1:8060/
