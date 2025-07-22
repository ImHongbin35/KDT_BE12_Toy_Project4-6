#!/bin/bash
# LangChain 서비스 시작 스크립트

echo "🚀 LangChain 서비스 시작..."
echo "📁 현재 디렉토리: $(pwd)"

# 프로젝트 루트로 이동
cd "$(dirname "$0")"

# Python 모듈로 실행
python -m langchain_service.main

echo "✅ 서비스 종료"
