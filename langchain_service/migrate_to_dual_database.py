#!/usr/bin/env python3
"""
이중 데이터베이스 마이그레이션 스크립트
본문 데이터: 로컬 PostgreSQL (5432)
벡터 데이터: Docker pgvector (5433)
"""

import psycopg2
import logging
import sys
import os
from psycopg2.extras import RealDictCursor

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def migrate_to_dual_database():
    """이중 데이터베이스로 마이그레이션"""
    
    # 로컬 PostgreSQL 연결 설정 (본문 데이터용)
    local_db_params = {
        'host': 'localhost',
        'port': 5432,
        'database': 'postgres',  # 기본 데이터베이스
        'user': 'postgres',      # 실제 사용자명으로 변경
        'password': 'admin'     # 실제 비밀번호로 변경
    }
    
    # Docker pgvector 연결 설정 (벡터 데이터용)  
    vector_db_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        logger.info("🚀 이중 데이터베이스 마이그레이션 시작...")
        
        # 1. Docker pgvector에서 기존 데이터 조회
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor(cursor_factory=RealDictCursor) as cur:
                # 기존 데이터 조회
                cur.execute("""
                    SELECT cnr.*, cn.summary, cn.embedding
                    FROM crypto_news_raw cnr
                    LEFT JOIN crypto_news cn ON cn.raw_id = cnr.id
                    ORDER BY cnr.created_at DESC
                """)
                existing_data = cur.fetchall()
                
        logger.info(f"📦 Docker pgvector에서 {len(existing_data)}개 데이터 조회")
        
        if not existing_data:
            logger.warning("마이그레이션할 데이터가 없습니다.")
            return False
        
        # 2. 로컬 PostgreSQL 데이터베이스 초기화
        with psycopg2.connect(**local_db_params) as local_conn:
            with local_conn.cursor() as cur:
                # crypto_news_content 테이블 생성
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_content (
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
                
                # 인덱스 생성
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_content_url ON crypto_news_content (url);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_content_published_date ON crypto_news_content (published_date DESC);")
                
                local_conn.commit()
                logger.info("✅ 로컬 PostgreSQL 테이블 생성 완료")
        
        # 3. Docker pgvector 벡터 테이블 초기화
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                # 기존 테이블 백업
                cur.execute("DROP TABLE IF EXISTS crypto_news_backup2;")
                cur.execute("CREATE TABLE crypto_news_backup2 AS SELECT * FROM crypto_news;")
                cur.execute("DROP TABLE IF EXISTS crypto_news_raw_backup2;")
                cur.execute("CREATE TABLE crypto_news_raw_backup2 AS SELECT * FROM crypto_news_raw;")
                
                # 기존 테이블 삭제
                cur.execute("DROP TABLE IF EXISTS crypto_news CASCADE;")
                cur.execute("DROP TABLE IF EXISTS crypto_news_raw CASCADE;")
                
                # pgvector 확장 확인
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                
                # 새로운 벡터 테이블 생성
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_vectors (
                        id SERIAL PRIMARY KEY,
                        content_id INTEGER NOT NULL,  -- local postgres의 crypto_news_content.id 참조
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
                
                # 벡터 인덱스 생성
                cur.execute("""
                    CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_embedding 
                    ON crypto_news_vectors USING ivfflat (embedding vector_cosine_ops) 
                    WITH (lists = 100);
                """)
                
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_content_id ON crypto_news_vectors (content_id);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_published_date ON crypto_news_vectors (published_date DESC);")
                
                vector_conn.commit()
                logger.info("✅ Docker pgvector 벡터 테이블 생성 완료")
        
        # 4. 데이터 마이그레이션
        migrated_count = 0
        
        for data in existing_data:
            try:
                # 4-1. 로컬 PostgreSQL에 본문 데이터 저장
                with psycopg2.connect(**local_db_params) as local_conn:
                    with local_conn.cursor() as cur:
                        cur.execute("""
                            INSERT INTO crypto_news_content 
                            (title, content, url, source, published_date, keywords, sentiment, raw_data)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (url) DO NOTHING
                            RETURNING id
                        """, (
                            data.get('title', ''),
                            data.get('content', ''),
                            data.get('url', ''),
                            data.get('source', ''),
                            data.get('published_date'),
                            data.get('keywords', []),
                            data.get('sentiment', 'neutral'),
                            data.get('raw_data', {})
                        ))
                        
                        result = cur.fetchone()
                        if not result:
                            # 중복으로 인해 삽입되지 않은 경우 기존 ID 조회
                            cur.execute("SELECT id FROM crypto_news_content WHERE url = %s", (data.get('url'),))
                            result = cur.fetchone()
                        
                        if result:
                            content_id = result[0]
                        else:
                            logger.warning(f"본문 데이터 저장 실패: {data.get('url')}")
                            continue
                        
                        local_conn.commit()
                
                # 4-2. Docker pgvector에 벡터 데이터 저장 (요약이 있는 경우만)
                if data.get('summary') and data.get('embedding'):
                    with psycopg2.connect(**vector_db_params) as vector_conn:
                        with vector_conn.cursor() as cur:
                            cur.execute("""
                                INSERT INTO crypto_news_vectors 
                                (content_id, title, summary, url, source, published_date, 
                                 keywords, sentiment, embedding)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """, (
                                content_id,
                                data.get('title', ''),
                                data.get('summary', ''),
                                data.get('url', ''),
                                data.get('source', ''),
                                data.get('published_date'),
                                data.get('keywords', []),
                                data.get('sentiment', 'neutral'),
                                data.get('embedding')
                            ))
                            
                            vector_conn.commit()
                
                migrated_count += 1
                
                if migrated_count % 10 == 0:
                    logger.info(f"마이그레이션 진행: {migrated_count}/{len(existing_data)}")
                    
            except Exception as e:
                logger.error(f"데이터 마이그레이션 실패 ({data.get('url')}): {e}")
                continue
        
        # 5. 마이그레이션 결과 확인
        with psycopg2.connect(**local_db_params) as local_conn:
            with local_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_content")
                content_count = cur.fetchone()[0]
        
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_vectors")
                vector_count = cur.fetchone()[0]
        
        logger.info("🎉 이중 데이터베이스 마이그레이션 완료!")
        logger.info(f"📊 로컬 PostgreSQL (본문): {content_count}개 기사")
        logger.info(f"📊 Docker pgvector (벡터): {vector_count}개 기사")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ 마이그레이션 실패: {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("이중 데이터베이스 마이그레이션")
    print("본문 데이터: 로컬 PostgreSQL (5432)")
    print("벡터 데이터: Docker pgvector (5433)")
    print("=" * 60)
    
    print("\n⚠️  주의사항:")
    print("1. 로컬 PostgreSQL이 실행 중이어야 합니다 (포트 5432)")
    print("2. Docker pgvector가 실행 중이어야 합니다 (포트 5433)")
    print("3. 로컬 PostgreSQL 접속 정보를 확인해주세요:")
    print("   - 사용자: postgres")
    print("   - 비밀번호: admin (스크립트에서 수정 필요)")
    print("   - 데이터베이스: postgres")
    
    response = input("\n계속하시겠습니까? (y/N): ")
    if response.lower() != 'y':
        print("마이그레이션을 취소했습니다.")
        sys.exit(0)
    
    success = migrate_to_dual_database()
    
    if success:
        print("\n✅ 마이그레이션이 완료되었습니다!")
        print("이제 이중 데이터베이스 구조로 운영됩니다:")
        print("- 본문 데이터: 로컬 PostgreSQL (5432)")
        print("- 벡터 데이터: Docker pgvector (5433)")
    else:
        print("\n❌ 마이그레이션에 실패했습니다.")
        print("로그를 확인하고 문제를 해결한 후 다시 시도해주세요.")
        sys.exit(1)