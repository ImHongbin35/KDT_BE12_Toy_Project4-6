# CLAUDE.md

이 파일은 Claude Code (claude.ai/code)가 이 저장소의 코드를 작업할 때 가이드를 제공합니다.

## 프로젝트 개요

Spring Boot(Java)와 LangChain(Python)으로 구축된 암호화폐 챗봇 서비스로, 실시간 가격 업데이트, RAG(Retrieval-Augmented Generation)를 활용한 AI 기반 뉴스 검색, PostgreSQL + pgvector를 이용한 벡터 기반 유사도 검색 기능을 제공합니다.

### 아키텍처

- **백엔드**: Spring Boot 3.5.3 with Java 17, 웹 인터페이스 및 API 조정 담당
- **AI 서비스**: FastAPI + LangChain 서비스와 OpenAI GPT-3.5-turbo를 활용한 지능형 응답
- **데이터베이스**: PostgreSQL with pgvector 확장을 통한 뉴스 기사 임베딩
- **캐시**: Redis를 통한 가격 데이터 캐싱
- **외부 API**: 암호화폐 가격을 위한 업비트 API, 뉴스 수집을 위한 NewsData.io

## 개발 명령어

### Java (Spring Boot 백엔드)

```bash
# Spring Boot 애플리케이션 빌드 및 실행
cd backend
./gradlew bootRun

# 테스트 실행
./gradlew test

# 프로젝트 빌드
./gradlew build
```

### Python (LangChain 서비스)

```bash
# 의존성 설치
pip install -r requirements.txt

# LangChain 서비스 실행
cd langchain_service
python main.py

# 뉴스 파이프라인 실행 (배치 처리)
python news_pipeline.py

# 임포트 테스트
python test_import.py
```

### Docker 서비스

```bash
# PostgreSQL + Redis 서비스 시작
cd docker
docker-compose up -d

# 서비스 중지
docker-compose down
```

### 뉴스 파이프라인 운영

```bash
# Windows 뉴스 수집용 배치 스크립트
start_news_scheduler.bat       # 스케줄된 뉴스 수집 시작
run_pipeline.bat              # 수동 파이프라인 실행

# langchain_service 디렉토리 내부
run_full.bat                  # 전체 뉴스 수집
run_incremental.bat           # 증분 업데이트
run_status.bat               # 파이프라인 상태 확인
```

## 핵심 서비스 아키텍처

### Spring Boot 애플리케이션 (포트 8080)
- **메인 클래스**: backend/src/main/java/com/crypto/chatbot/의 `CryptoChatbotApplication.java`
- **컨트롤러**: HTTP 요청 처리 및 Python 서비스와의 조정
- **서비스**: 채팅 처리 및 로깅을 위한 비즈니스 로직
- **정적 파일**: backend/src/main/resources/static/의 웹 인터페이스

### LangChain 서비스 (포트 8001)
- **메인 진입점**: `langchain_service/main.py` - FastAPI 애플리케이션
- **핵심 에이전트**: `services/chatbot_agent.py` - 도구를 갖춘 LangChain 에이전트
- **도구들**: 
  - `tools/price_tools.py` - 암호화폐 가격을 위한 업비트 API 통합
  - `tools/news_tools.py` - 벡터 검색 및 뉴스 검색
- **서비스**:
  - `services/vector_service.py` - PostgreSQL pgvector 연산
  - `services/news_collector.py` - 뉴스 데이터 수집
  - `services/news_preprocessor.py` - 텍스트 전처리 및 임베딩

### 데이터베이스 스키마
- **news_articles**: 벡터 임베딩과 함께 전처리된 뉴스 저장
- **price_cache**: 암호화폐 가격을 위한 Redis 기반 캐싱
- pgvector 확장을 사용한 벡터 유사도 검색

## 주요 설정

### 필수 환경 변수
- `GEMINI_API_KEY` - Google Gemini API 키 (요약 생성 및 AI 에이전트용)
- `NEWSDATA_API_KEY` - 뉴스 수집용 NewsData.io API
- `backend/src/main/resources/application.yml`의 데이터베이스 연결 설정

### 환경 변수 설정
1. `.env.example`을 `.env`로 복사
2. Google AI Studio에서 Gemini API 키 발급: https://makersuite.google.com/app/apikey
3. NewsData.io에서 뉴스 API 키 발급: https://newsdata.io/

### 서비스 포트
- Spring Boot: 8080 (웹 인터페이스 및 API)
- LangChain FastAPI: 8001 (AI 처리)
- PostgreSQL: 5433 (로컬 인스턴스와의 충돌 방지)
- Redis: 6379

## 개발 패턴

### 새로운 도구 추가
1. `langchain_service/tools/`에 도구 클래스 생성
2. `services/chatbot_agent.py`의 `_initialize_tools()` 메서드에 등록
3. 도구는 description과 args_schema를 갖춘 LangChain Tool 인터페이스를 따라야 함

### 데이터베이스 연산
- pgvector 연산에는 `services/vector_service.py` 사용
- 뉴스 기사는 sentence-transformers를 사용하여 자동으로 임베딩됨
- RAG 기반 응답을 위한 벡터 유사도 검색

### 로깅
- `services/detailed_logger.py`를 통한 중앙집중식 로깅
- 로그 파일: `langchain_service.log`, `news_pipeline.log`
- 상태 추적이 포함된 구조화된 로깅

## 테스트 및 배포

### 로컬 개발
1. PostgreSQL과 Redis 시작: docker/ 디렉토리에서 `docker-compose up -d`
2. LangChain 서비스 실행: `python langchain_service/main.py`
3. Spring Boot 실행: backend/ 디렉토리에서 `./gradlew bootRun`
4. 웹 인터페이스 접속: http://localhost:8080

### 뉴스 데이터 파이프라인
- `scheduler/news_scheduler.py`를 통한 스케줄된 수집
- 배치 스크립트를 통한 수동 실행
- 중복 처리를 방지하는 증분 업데이트

### 서비스 상태 확인
- Spring Boot: GET /api/health
- LangChain: GET /health (포트 8001)
- 시작 시 데이터베이스 연결성 테스트