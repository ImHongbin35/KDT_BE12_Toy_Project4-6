#!/usr/bin/env python3
"""
벡터 검색 직접 테스트
"""

import psycopg2
from psycopg2.extras import RealDictCursor
from sentence_transformers import SentenceTransformer
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_vector_search():
    """벡터 검색 직접 테스트"""
    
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
        
        # 검색 쿼리 임베딩
        query = "ethereum"
        query_embedding = model.encode(query).tolist()
        
        logger.info(f"검색 쿼리: {query}")
        logger.info(f"임베딩 차원: {len(query_embedding)}")
        
        with psycopg2.connect(**vector_db_params) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # 단순 선택 쿼리로 데이터 확인
                cur.execute("SELECT id, title, summary FROM crypto_news_vectors LIMIT 3")
                basic_results = cur.fetchall()
                
                print("=== 기본 데이터 확인 ===")
                for row in basic_results:
                    print(f"ID: {row['id']}, Title: {row['title'][:50]}...")
                
                # 벡터 검색 쿼리 테스트 (간단한 버전)
                print("\n=== 벡터 검색 테스트 ===")
                try:
                    cur.execute("""
                        SELECT id, title, summary, 
                               embedding <=> %s::vector as distance
                        FROM crypto_news_vectors
                        ORDER BY embedding <=> %s::vector
                        LIMIT 3
                    """, (query_embedding, query_embedding))
                    
                    search_results = cur.fetchall()
                    
                    for i, row in enumerate(search_results, 1):
                        similarity = 1 - row['distance']
                        print(f"{i}. {row['title']}")
                        print(f"   거리: {row['distance']:.3f}, 유사도: {similarity:.3f}")
                        print()
                        
                except Exception as e:
                    logger.error(f"벡터 검색 실패: {e}")
                    
                # 유사도 임계값 테스트
                print("=== 유사도 임계값 테스트 ===")
                try:
                    cur.execute("""
                        SELECT id, title, 
                               1 - (embedding <=> %s::vector) as similarity
                        FROM crypto_news_vectors
                        WHERE 1 - (embedding <=> %s::vector) > 0.0
                        ORDER BY embedding <=> %s::vector
                        LIMIT 5
                    """, (query_embedding, query_embedding, query_embedding))
                    
                    similarity_results = cur.fetchall()
                    
                    for i, row in enumerate(similarity_results, 1):
                        print(f"{i}. {row['title'][:60]}...")
                        print(f"   유사도: {row['similarity']:.3f}")
                        print()
                        
                except Exception as e:
                    logger.error(f"유사도 검색 실패: {e}")
        
    except Exception as e:
        logger.error(f"테스트 실패: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_vector_search()