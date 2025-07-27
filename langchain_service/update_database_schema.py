#!/usr/bin/env python3
"""
데이터베이스 스키마 업데이트 스크립트
기존 crypto_news 테이블을 crypto_news_raw로 변경하고 새로운 구조 생성
"""

import psycopg2
import logging
import sys
import os

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def update_database_schema():
    """데이터베이스 스키마 업데이트"""
    connection_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        with psycopg2.connect(**connection_params) as conn:
            with conn.cursor() as cur:
                logger.info("🚀 데이터베이스 스키마 업데이트 시작...")
                
                # 1. pgvector 확장 활성화
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                logger.info("✅ pgvector 확장 확인")
                
                # 2. 기존 테이블이 있는지 확인
                cur.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_name = 'crypto_news'
                    );
                """)
                old_table_exists = cur.fetchone()[0]
                
                # 3. 기존 데이터 백업 (기존 테이블이 있다면)
                if old_table_exists:
                    logger.info("📦 기존 데이터 백업 중...")
                    cur.execute("""
                        CREATE TABLE IF NOT EXISTS crypto_news_backup AS 
                        SELECT * FROM crypto_news;
                    """)
                    
                    # 기존 테이블 삭제
                    cur.execute("DROP TABLE IF EXISTS crypto_news CASCADE;")
                    logger.info("🗑️ 기존 crypto_news 테이블 삭제")
                
                # 4. crypto_news_raw 테이블 생성 (본문 데이터 저장)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_raw (
                        id SERIAL PRIMARY KEY,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        url TEXT UNIQUE NOT NULL,
                        source TEXT,
                        published_date TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        keywords TEXT[],
                        sentiment VARCHAR(20),
                        raw_data JSONB
                    );
                """)
                logger.info("✅ crypto_news_raw 테이블 생성")
                
                # 5. crypto_news 테이블 새로 생성 (요약 및 벡터 데이터)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news (
                        id SERIAL PRIMARY KEY,
                        raw_id INTEGER REFERENCES crypto_news_raw(id) ON DELETE CASCADE,
                        title TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        url TEXT NOT NULL,
                        source TEXT,
                        published_date TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        keywords TEXT[],
                        sentiment VARCHAR(20),
                        embedding vector(384)
                    );
                """)
                logger.info("✅ crypto_news 테이블 생성")
                
                # 6. 인덱스 생성
                indexes = [
                    # crypto_news_raw 인덱스
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_raw_url ON crypto_news_raw (url);",
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_raw_published_date ON crypto_news_raw (published_date DESC);",
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_raw_source ON crypto_news_raw (source);",
                    
                    # crypto_news 인덱스
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_embedding ON crypto_news USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);",
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_published_date ON crypto_news (published_date DESC);",
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_raw_id ON crypto_news (raw_id);",
                    "CREATE INDEX IF NOT EXISTS idx_crypto_news_url ON crypto_news (url);",
                ]
                
                for idx_sql in indexes:
                    try:
                        cur.execute(idx_sql)
                    except Exception as e:
                        logger.warning(f"인덱스 생성 경고: {e}")
                
                logger.info("✅ 인덱스 생성 완료")
                
                # 7. 기존 데이터 마이그레이션 (백업이 있다면)
                if old_table_exists:
                    logger.info("🔄 기존 데이터 마이그레이션 중...")
                    try:
                        # crypto_news_backup에서 데이터를 crypto_news_raw로 이동
                        cur.execute("""
                            INSERT INTO crypto_news_raw (title, content, url, source, published_date, created_at, keywords, sentiment, raw_data)
                            SELECT 
                                title, 
                                COALESCE(content, summary, 'No content') as content,
                                url, 
                                source, 
                                published_date, 
                                created_at, 
                                keywords, 
                                sentiment,
                                raw_data
                            FROM crypto_news_backup
                            ON CONFLICT (url) DO NOTHING;
                        """)
                        
                        migrated_count = cur.rowcount
                        logger.info(f"✅ {migrated_count}개 기사를 crypto_news_raw로 마이그레이션")
                        
                        # crypto_news에는 요약 데이터만 삽입 (임베딩은 나중에 생성)
                        cur.execute("""
                            INSERT INTO crypto_news (raw_id, title, summary, url, source, published_date, created_at, keywords, sentiment)
                            SELECT 
                                cnr.id,
                                cnr.title,
                                COALESCE(cb.summary, LEFT(cnr.content, 200)) as summary,
                                cnr.url,
                                cnr.source,
                                cnr.published_date,
                                cnr.created_at,
                                cnr.keywords,
                                cnr.sentiment
                            FROM crypto_news_raw cnr
                            LEFT JOIN crypto_news_backup cb ON cnr.url = cb.url;
                        """)
                        
                        summary_count = cur.rowcount
                        logger.info(f"✅ {summary_count}개 요약 데이터를 crypto_news로 마이그레이션")
                        
                    except Exception as e:
                        logger.error(f"❌ 데이터 마이그레이션 실패: {e}")
                
                conn.commit()
                logger.info("🎉 데이터베이스 스키마 업데이트 완료!")
                
                # 8. 테이블 정보 출력
                cur.execute("SELECT COUNT(*) FROM crypto_news_raw;")
                raw_count = cur.fetchone()[0]
                
                cur.execute("SELECT COUNT(*) FROM crypto_news;")
                summary_count = cur.fetchone()[0]
                
                logger.info(f"📊 crypto_news_raw: {raw_count}개 기사")
                logger.info(f"📊 crypto_news: {summary_count}개 요약")
                
    except Exception as e:
        logger.error(f"❌ 데이터베이스 스키마 업데이트 실패: {e}")
        return False
    
    return True

if __name__ == "__main__":
    print("=" * 60)
    print("데이터베이스 스키마 업데이트")
    print("=" * 60)
    
    success = update_database_schema()
    
    if success:
        print("\n✅ 스키마 업데이트가 완료되었습니다!")
        print("이제 langchain_service를 다시 시작할 수 있습니다.")
    else:
        print("\n❌ 스키마 업데이트에 실패했습니다.")
        sys.exit(1)