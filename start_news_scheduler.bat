@echo off
echo ========================================
echo    Crypto News Scheduler Starter
echo ========================================
echo.

REM NewsData.io API 키 확인
if "%NEWSDATA_API_KEY%"=="" (
    echo ❌ NEWSDATA_API_KEY 환경변수가 설정되지 않았습니다.
    echo.
    echo 다음과 같이 설정하세요:
    echo set NEWSDATA_API_KEY=your-api-key-here
    echo.
    pause
    exit /b 1
)

echo ✅ NewsData.io API 키가 설정되어 있습니다.
echo.

REM 가상환경 활성화
if exist ".venv\Scripts\activate" (
    echo 🔧 가상환경 활성화...
    call .venv\Scripts\activate
) else (
    echo ⚠️ 가상환경이 없습니다. 시스템 Python을 사용합니다.
)

echo.
echo 📰 뉴스 스케줄러 시작...
echo - 오전 10시: 뉴스 10개 수집
echo - 오후 6시: 뉴스 10개 수집
echo - 새벽 2시: 오래된 데이터 정리 (6개월 이상)
echo.
echo Ctrl+C로 중지할 수 있습니다.
echo.

python langchain_service\scheduler\news_scheduler.py

pause