#!/bin/bash

# 비트코인 챗봇 서비스 상태 확인 스크립트

echo "📊 비트코인 챗봇 서비스 상태 확인"
echo "=========================================="

# Spring Boot 서비스 확인
echo "🌱 Spring Boot 서비스:"
if curl -s http://localhost:8080/api/health > /dev/null 2>&1; then
    echo "   ✅ 정상 실행 중 (http://localhost:8080)"
    curl -s http://localhost:8080/api/health | python3 -m json.tool 2>/dev/null || echo "   📊 상태 정보 조회 실패"
else
    echo "   ❌ 서비스 중지됨 또는 응답 없음"
fi

echo ""

# LangChain 서비스 확인
echo "🤖 LangChain 서비스:"
if curl -s http://localhost:8001/health > /dev/null 2>&1; then
    echo "   ✅ 정상 실행 중 (http://localhost:8001)"
    curl -s http://localhost:8001/health | python3 -m json.tool 2>/dev/null || echo "   📊 상태 정보 조회 실패"
else
    echo "   ❌ 서비스 중지됨 또는 응답 없음"
fi

echo ""

# 프로세스 확인
echo "🔍 프로세스 상태:"
SPRING_PROCESSES=$(pgrep -f "java.*spring-boot" | wc -l)
LANGCHAIN_PROCESSES=$(pgrep -f "langchain_service/main.py" | wc -l)

echo "   Spring Boot 프로세스: $SPRING_PROCESSES 개"
echo "   LangChain 프로세스: $LANGCHAIN_PROCESSES 개"

echo ""

# 포트 확인
echo "🔗 포트 상태:"
if lsof -i:8080 > /dev/null 2>&1; then
    echo "   포트 8080: 사용 중"
else
    echo "   포트 8080: 사용 가능"
fi

if lsof -i:8001 > /dev/null 2>&1; then
    echo "   포트 8001: 사용 중"
else
    echo "   포트 8001: 사용 가능"
fi

echo ""

# 로그 파일 확인
echo "📝 로그 파일:"
if [ -f "logs/langchain.log" ]; then
    LOG_SIZE=$(wc -l < logs/langchain.log)
    echo "   LangChain 로그: $LOG_SIZE 줄 (logs/langchain.log)"
else
    echo "   LangChain 로그: 파일 없음"
fi

echo ""
echo "=========================================="
echo "📱 웹 인터페이스: http://localhost:8080"
echo "🔗 API 문서: http://localhost:8001/docs"
echo "📊 서비스 통계: http://localhost:8001/stats"
