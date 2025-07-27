#!/usr/bin/env python3
"""
간단한 벡터화 스크립트
"""

import logging
import psycopg2
from psycopg2.extras import RealDictCursor
from sentence_transformers import SentenceTransformer

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def simple_vectorize():
    """기존 본문 데이터를 간단히 벡터화"""
    
    # 연결 설정
    local_db_params = {
        'host': 'localhost',
        'port': 5432,
        'database': 'postgres',
        'user': 'postgres',
        'password': 'admin'
    }
    
    vector_db_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        # 임베딩 모델 초기화
        model = SentenceTransformer('all-MiniLM-L6-v2')
        
        # 로컬 DB에서 데이터 조회
        with psycopg2.connect(**local_db_params) as local_conn:
            with local_conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT id, title, content, url, source, published_date
                    FROM crypto_news_content
                    LIMIT 5
                """)
                
                local_data = cur.fetchall()
        
        logger.info(f"처리할 데이터: {len(local_data)}개")
        
        # 벡터 DB에 저장
        processed = 0
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                for row in local_data:
                    try:
                        content_id = row['id']
                        title = row['title'] or ''
                        content = row['content'] or ''
                        
                        # 요약 생성 (간단히 앞부분 300자)
                        summary = content[:300] + "..." if len(content) > 300 else content
                        
                        # 임베딩 생성
                        text_to_embed = f"{title} {summary}"
                        embedding = model.encode(text_to_embed).tolist()
                        
                        # 벡터 테이블에 삽입
                        cur.execute("""
                            INSERT INTO crypto_news_vectors 
                            (content_id, title, summary, url, source, published_date, keywords, sentiment, embedding)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT DO NOTHING
                        """, (
                            content_id,
                            title,
                            summary,
                            row['url'],
                            row['source'],
                            row['published_date'],
                            [],  # keywords
                            'neutral',  # sentiment
                            embedding
                        ))
                        
                        processed += 1
                        logger.info(f"벡터화 완료 ({processed}): {title[:50]}...")
                        
                    except Exception as e:
                        logger.error(f"데이터 처리 실패: {e}")
                        continue
                
                vector_conn.commit()
        
        # 결과 확인
        with psycopg2.connect(**vector_db_params) as vector_conn:
            with vector_conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_vectors")
                vector_count = cur.fetchone()[0]
        
        logger.info(f"벡터화 완료: {processed}개 처리됨")
        logger.info(f"현재 벡터 데이터: {vector_count}개")
        
        return processed > 0
        
    except Exception as e:
        logger.error(f"벡터화 실패: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    logger.info("간단 벡터화 시작...")
    success = simple_vectorize()
    
    if success:
        print("벡터화 완료! 이제 뉴스 검색이 가능합니다.")
    else:
        print("벡터화 실패")