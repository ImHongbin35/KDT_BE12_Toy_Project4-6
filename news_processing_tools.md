# 뉴스 처리 과정에 사용된 주요 툴들

## 📊 처리 흐름 개요

```mermaid
graph TD
    A[뉴스 수집] --> B[기본 전처리]
    B --> C[PostgreSQL 원본 저장]
    C --> D[RDB에서 본문 읽기]
    D --> E[요약 생성]
    E --> F[임베딩 생성]
    F --> G[PgVector 요약 저장]
```

## 🔧 단계별 사용 툴

### **1단계: 뉴스 수집**
**파일**: `langchain_service/services/news_collector.py`

**사용 툴:**
- `feedparser>=6.0.10` - RSS 피드 파싱
- `requests>=2.31.0` - HTTP 요청 (API/웹 접근)
- `beautifulsoup4>=4.12.0` - HTML 파싱 및 스크래핑
- `lxml>=4.9.3` - XML/HTML 고속 파싱

**데이터 소스:**
- **NewsData.io API**: `https://newsdata.io/api/1/news`
- **RSS 피드들**:
  - CoinDesk: `https://www.coindesk.com/arc/outboundfeeds/rss/`
  - Cointelegraph: `https://cointelegraph.com/rss`
  - Bitcoin Magazine: `https://bitcoinmagazine.com/.rss/full/`
  - Decrypt: `https://decrypt.co/feed`

### **2단계: 기본 전처리**
**파일**: `langchain_service/services/news_preprocessor.py`

**사용 툴:**
- `re` (정규표현식) - HTML 태그 제거, 텍스트 정리
- `datetime` - 날짜 파싱 및 처리
- 암호화폐 관련성 확인 (키워드 기반)

**처리 내용:**
- HTML 태그 제거: `re.sub(r'<[^>]+>', '', text)`
- 공백 정리: `re.sub(r'\s+', ' ', text)`
- 특수문자 정리: `re.sub(r'[^\w\s\.,!?;:\-()%$]', '', text)`
- 날짜 표준화: ISO 포맷 변환

### **3단계: PostgreSQL 원본 저장 (localhost:5432)**
**파일**: `langchain_service/services/dual_db_service.py`
**메서드**: `insert_content_only()`

**사용 툴:**
- `psycopg2-binary>=2.9.9` - PostgreSQL 연결
- `psycopg2.extras.RealDictCursor` - 딕셔너리 형태 결과
- `json` - 메타데이터 직렬화

**저장 테이블**: `crypto_news_content`
```sql
CREATE TABLE crypto_news_content (
    id SERIAL PRIMARY KEY,
    url TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    content TEXT,
    raw_html TEXT,
    published_date TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source TEXT,
    raw_data JSONB
);
```

### **4단계: RDB에서 본문 읽기**
**파일**: `langchain_service/services/dual_db_service.py`
**메서드**: `get_article_content()`

**사용 툴:**
- `psycopg2` - PostgreSQL 쿼리 실행
- SQL SELECT 문으로 URL 기반 본문 조회

### **5단계: 요약 생성**
**파일**: `langchain_service/services/news_preprocessor.py`
**메서드**: `generate_summary_from_content()`

**사용 툴:**
- `openai>=1.12.0` - OpenAI API 클라이언트
- **GPT-3.5-turbo** - 요약 생성
- **프롬프트**: "암호화폐 뉴스 전문 요약가, 2-3문장으로 핵심 내용만 요약"

**추가 분석:**
- **키워드 추출**: 빈도수 기반 + 암호화폐 키워드
- **감정 분석**: 키워드 기반 (positive/negative/neutral)

### **6단계: 임베딩 생성**
**파일**: `langchain_service/services/dual_db_service.py`
**메서드**: `generate_embedding()`

**사용 툴:**
- `openai.embeddings.create()` - OpenAI 임베딩 API
- **text-embedding-ada-002** 모델
- **차원**: 1536차원 벡터
- **입력**: 제목 + 요약 텍스트 결합

### **7단계: PgVector 요약 저장 (localhost:5433)**
**파일**: `langchain_service/services/dual_db_service.py`
**메서드**: `insert_summary_with_embedding()`

**사용 툴:**
- `psycopg2` - PgVector 데이터베이스 연결
- **vector 확장** - PostgreSQL 벡터 연산
- `numpy>=1.26.0` - 벡터 데이터 처리

**저장 테이블**: `crypto_news_summary`
```sql
CREATE TABLE crypto_news_summary (
    id SERIAL PRIMARY KEY,
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT UNIQUE NOT NULL,
    source TEXT,
    published_date TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    keywords TEXT[],
    sentiment VARCHAR(20),
    embedding vector(1536),
    metadata JSONB
);
```

**벡터 인덱스**: `ivfflat (embedding vector_cosine_ops)`

## 🚀 실행 스크립트

### **파이프라인 실행**
```bash
# 전체 파이프라인 실행
python langchain_service/news_pipeline.py

# 단발성 뉴스 수집
python langchain_service/run_news_collection.py

# 30분마다 자동 실행
python run_cron.py
```

### **API 서버 실행**
```bash
# FastAPI 서버 (포트 8001)
python langchain_service/main.py
```

### **요약 처리 전용**
```bash
# 미요약 기사 일괄 처리
python langchain_service/services/summary_service.py --process-all

# 최근 24시간 기사 요약
python langchain_service/services/summary_service.py --recent 24

# 통계 조회
python langchain_service/services/summary_service.py --stats
```

## 🔍 검색 및 조회

### **벡터 유사도 검색**
- **도구**: PgVector 코사인 유사도
- **쿼리**: `1 - (embedding <=> query_vector) as similarity`
- **임계값**: 0.3 (기본값)

### **API 엔드포인트**
- `POST /news/search` - 벡터 기반 뉴스 검색
- `GET /news/recent` - 최근 뉴스 조회
- `GET /news/statistics` - 데이터베이스 통계
- `POST /pipeline/run` - 파이프라인 수동 실행

## 📦 주요 의존성

```
# 핵심 프레임워크
openai>=1.12.0
langchain>=0.1.0
fastapi>=0.109.0
psycopg2-binary>=2.9.9

# 데이터 처리
numpy>=1.26.0
feedparser>=6.0.10
beautifulsoup4>=4.12.0
requests>=2.31.0

# 유틸리티
python-dotenv>=1.0.0
```

## 🗂️ 파일 구조

```
langchain_service/
├── services/
│   ├── news_collector.py      # 1단계: 뉴스 수집
│   ├── news_preprocessor.py   # 2,5단계: 전처리, 요약
│   ├── dual_db_service.py     # 3,4,6,7단계: DB 저장/조회
│   └── summary_service.py     # 요약 처리 전용
├── news_pipeline.py           # 전체 파이프라인 조합
├── run_news_collection.py     # 단발성 실행 스크립트
└── main.py                   # FastAPI 서버

```

## 💾 데이터베이스 구조

### **PostgreSQL (5432포트) - 본문 저장**
- **테이블**: `crypto_news_content`
- **용도**: 뉴스 원본, 본문, HTML 저장
- **인덱스**: URL, 발행일

### **PgVector (5433포트) - 요약 저장**
- **테이블**: `crypto_news_summary`
- **용도**: 요약, 키워드, 감정분석, 임베딩 저장
- **인덱스**: 벡터 유사도 검색용 ivfflat


---

**마지막 업데이트**: 2024년 (RDB 먼저 → PgVector 나중에 구조로 변경 후)