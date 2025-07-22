#!/bin/bash

# 비트코인 챗봇 서비스 중지 스크립트

echo "🛑 비트코인 챗봇 서비스 중지 중..."

# 현재 디렉토리를 저장
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 로그 디렉토리 확인
if [ ! -d "logs" ]; then
    mkdir -p logs
fi

# Spring Boot 프로세스 종료
echo "🌱 Spring Boot 서비스 종료 중..."
pkill -f "bootRun" 2>/dev/null
pkill -f "java.*spring-boot" 2>/dev/null

# LangChain 프로세스 종료
echo "🤖 LangChain 서비스 종료 중..."
pkill -f "langchain_service/main.py" 2>/dev/null
pkill -f "uvicorn.*main:app" 2>/dev/null

# PID 파일 기반 종료
if [ -f "logs/spring.pid" ]; then
    SPRING_PID=$(cat logs/spring.pid)
    kill $SPRING_PID 2>/dev/null
    rm -f logs/spring.pid
fi

if [ -f "logs/langchain.pid" ]; then
    LANGCHAIN_PID=$(cat logs/langchain.pid)
    kill $LANGCHAIN_PID 2>/dev/null
    rm -f logs/langchain.pid
fi

# 포트 기반 프로세스 종료 (강제)
echo "🔍 포트 기반 프로세스 확인 및 종료..."
lsof -ti:8080 | xargs kill -9 2>/dev/null
lsof -ti:8001 | xargs kill -9 2>/dev/null

# 잠시 대기
sleep 2

# 프로세스 확인
echo "📊 프로세스 상태 확인..."
SPRING_RUNNING=$(pgrep -f "java.*spring-boot" | wc -l)
LANGCHAIN_RUNNING=$(pgrep -f "langchain_service/main.py" | wc -l)

if [ $SPRING_RUNNING -eq 0 ] && [ $LANGCHAIN_RUNNING -eq 0 ]; then
    echo "✅ 모든 서비스가 성공적으로 종료되었습니다."
else
    echo "⚠️ 일부 프로세스가 아직 실행 중일 수 있습니다."
    echo "   Spring Boot: $SPRING_RUNNING 개 프로세스"
    echo "   LangChain: $LANGCHAIN_RUNNING 개 프로세스"
fi

echo "👋 서비스 중지 완료!"
