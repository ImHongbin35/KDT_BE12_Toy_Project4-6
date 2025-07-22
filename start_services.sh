#!/bin/bash

# 비트코인 챗봇 실행 스크립트
# Spring Boot + LangChain 서비스 통합 실행

echo "🚀 비트코인 챗봇 서비스 시작 중..."
echo "=========================================="

# 현재 디렉토리를 저장
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 환경 변수 로드
if [ -f ".env" ]; then
    export $(cat .env | grep -v '^#' | xargs)
    echo "✅ 환경 변수 로드됨"
else
    echo "⚠️ .env 파일이 없습니다. 기본 설정으로 실행합니다."
fi

# Python 가상환경 확인 및 활성화
echo "🐍 Python 환경 확인 중..."
if [ ! -d "venv" ]; then
    echo "📦 Python 가상환경 생성 중..."
    python3 -m venv venv
fi

# 가상환경 활성화
source venv/bin/activate || {
    echo "❌ Python 가상환경 활성화 실패"
    exit 1
}

# Python 의존성 설치
echo "📦 Python 의존성 설치 중..."
pip install -r requirements.txt

# LangChain 서비스 시작 (백그라운드)
echo "🤖 LangChain 서비스 시작 중..."
cd langchain_service
nohup python main.py > ../logs/langchain.log 2>&1 &
LANGCHAIN_PID=$!
cd ..

# 로그 디렉토리 생성
mkdir -p logs

# 잠시 대기 (LangChain 서비스 초기화 시간)
echo "⏳ LangChain 서비스 초기화 대기 중... (10초)"
sleep 10

# Spring Boot 서비스 시작
echo "🌱 Spring Boot 서비스 시작 중..."
cd backend
./gradlew bootRun &
SPRING_PID=$!
cd ..

echo ""
echo "🎉 서비스 시작 완료!"
echo "=========================================="
echo "📱 웹 인터페이스: http://localhost:8080"
echo "🤖 LangChain API: http://localhost:8001"
echo "📚 API 문서: http://localhost:8001/docs"
echo "📊 Spring Boot 상태: http://localhost:8080/api/health"
echo "=========================================="
echo ""
echo "서비스 중지: Ctrl+C 또는 ./stop_services.sh"
echo "로그 확인: tail -f logs/langchain.log"

# PID 저장
echo $LANGCHAIN_PID > logs/langchain.pid
echo $SPRING_PID > logs/spring.pid

# 종료 신호 처리
cleanup() {
    echo ""
    echo "🛑 서비스 종료 중..."
    
    # Spring Boot 종료
    if [ -f "logs/spring.pid" ]; then
        SPRING_PID=$(cat logs/spring.pid)
        kill $SPRING_PID 2>/dev/null
        echo "✅ Spring Boot 서비스 종료됨"
    fi
    
    # LangChain 서비스 종료
    if [ -f "logs/langchain.pid" ]; then
        LANGCHAIN_PID=$(cat logs/langchain.pid)
        kill $LANGCHAIN_PID 2>/dev/null
        echo "✅ LangChain 서비스 종료됨"
    fi
    
    # PID 파일 정리
    rm -f logs/langchain.pid logs/spring.pid
    
    echo "👋 모든 서비스가 종료되었습니다."
    exit 0
}

# 종료 신호 등록
trap cleanup SIGINT SIGTERM

# 사용자 입력 대기
echo "Press Ctrl+C to stop all services..."
wait
