#!/bin/bash

# Docker 컨테이너 중지 스크립트

echo "🛑 Docker 컨테이너 중지 중..."

# 현재 디렉토리를 저장
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# 전체 시스템 중지
echo "🌐 전체 시스템 중지 중..."
docker-compose -f docker-compose.full.yml down

# 데이터베이스만 중지
echo "🐘 데이터베이스 중지 중..."
docker-compose down

# 컨테이너 상태 확인
echo ""
echo "📊 컨테이너 상태 확인:"
docker ps -a --filter "name=postgres-pgvector\|langchain-service\|spring-boot-service"

echo ""
echo "🗑️ 사용하지 않는 이미지 정리하려면:"
echo "   docker system prune -f"
echo ""
echo "💾 데이터 볼륨 삭제하려면 (주의: 데이터 손실):"
echo "   docker volume rm test2_pgvector_data"

echo ""
echo "✅ Docker 컨테이너 중지 완료!"
