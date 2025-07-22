#!/bin/bash

# Docker로 비트코인 챗봇 실행하기

echo "🐳 Docker로 비트코인 챗봇 시작 중..."
echo "=========================================="

# 현재 디렉토리를 저장
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Docker와 Docker Compose 확인
if ! command -v docker &> /dev/null; then
    echo "❌ Docker가 설치되지 않았습니다."
    echo "   Docker를 설치하고 다시 시도해주세요."
    exit 1
fi

if ! command -v docker-compose &> /dev/null && ! command -v docker compose &> /dev/null; then
    echo "❌ Docker Compose가 설치되지 않았습니다."
    echo "   Docker Compose를 설치하고 다시 시도해주세요."
    exit 1
fi

# .env 파일 확인
if [ ! -f ".env" ]; then
    echo "❌ .env 파일이 없습니다."
    echo "   .env 파일을 생성하고 OpenAI API 키를 설정해주세요."
    exit 1
fi

# OpenAI API 키 확인
if ! grep -q "OPENAI_API_KEY=sk-" .env; then
    echo "⚠️ OpenAI API 키가 설정되지 않았습니다."
    echo "   .env 파일에서 OPENAI_API_KEY를 확인해주세요."
fi

# 사용자에게 실행 모드 선택 요청
echo "실행 모드를 선택해주세요:"
echo "1) 데이터베이스만 실행 (PostgreSQL + pgvector)"
echo "2) 전체 시스템 실행 (DB + LangChain + Spring Boot)"
echo ""
read -p "선택 (1 또는 2): " choice

case $choice in
    1)
        echo "📊 데이터베이스만 실행합니다..."
        docker-compose up -d postgres-pgvector
        
        echo ""
        echo "✅ PostgreSQL + pgvector 실행 완료!"
        echo "=========================================="
        echo "🐘 데이터베이스 접속 정보:"
        echo "   호스트: localhost"
        echo "   포트: 5433"
        echo "   데이터베이스: mydb"
        echo "   사용자: myuser"
        echo "   비밀번호: mypassword"
        echo ""
        echo "🔍 상태 확인: docker-compose logs postgres-pgvector"
        echo "🛑 중지: docker-compose down"
        ;;
    2)
        echo "🌐 전체 시스템을 실행합니다..."
        docker-compose -f docker-compose.full.yml up -d
        
        # 서비스 시작 대기
        echo "⏳ 서비스 초기화 대기 중..."
        sleep 30
        
        echo ""
        echo "🎉 전체 시스템 실행 완료!"
        echo "=========================================="
        echo "📱 웹 인터페이스: http://localhost:8080"
        echo "🤖 LangChain API: http://localhost:8001"
        echo "🐘 데이터베이스: localhost:5433"
        echo "📚 API 문서: http://localhost:8001/docs"
        echo ""
        echo "🔍 전체 상태 확인: docker-compose -f docker-compose.full.yml ps"
        echo "📝 로그 확인: docker-compose -f docker-compose.full.yml logs"
        echo "🛑 전체 중지: docker-compose -f docker-compose.full.yml down"
        ;;
    *)
        echo "❌ 잘못된 선택입니다. 1 또는 2를 선택해주세요."
        exit 1
        ;;
esac

echo ""
echo "🐳 Docker 실행 완료!"
