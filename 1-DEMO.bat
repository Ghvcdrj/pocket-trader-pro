@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
python --version >nul 2>&1
if errorlevel 1 (
  echo Python не установлен. Сейчас откроется сайт: скачайте Python и при установке
  echo ОБЯЗАТЕЛЬНО поставьте галочку "Add python.exe to PATH". Потом запустите этот файл снова.
  start https://www.python.org/downloads/
  pause
  exit /b 1
)
echo Устанавливаю нужные библиотеки (первый раз может занять пару минут)...
python -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Не удалось установить библиотеки. Проверьте интернет и запустите файл снова.
  pause
  exit /b 1
)
python -m wb_reviews.setup ai
echo.
echo Пишу ответы на 3 примерных отзыва...
python -m wb_reviews --demo
echo.
pause
