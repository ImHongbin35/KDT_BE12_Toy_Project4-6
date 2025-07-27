#!/usr/bin/env python3
"""
검색 문제 디버깅
"""

import psycopg2
from psycopg2.extras import RealDictCursor
from sentence_transformers import SentenceTransformer

def debug_search():
    """벡터 검색 문제 디버깅"""
    
    vector_db_params = {
        'host': 'localhost',
        'port': 5433,
        'database': 'mydb',
        'user': 'myuser',
        'password': 'mypassword'
    }
    
    try:
        model = SentenceTransformer('all-MiniLM-L6-v2')
        
        with psycopg2.connect(**vector_db_params) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                # 1. 데이터 존재 확인
                cur.execute("SELECT COUNT(*) as total FROM crypto_news_vectors")
                total = cur.fetchone()['total']
                print(f"총 벡터 데이터: {total}개")
                
                # 2. 비트코인 관련 데이터 확인
                cur.execute("SELECT id, title FROM crypto_news_vectors WHERE title ILIKE '%bitcoin%' LIMIT 5")
                bitcoin_articles = cur.fetchall()
                print(f"\n비트코인 관련 기사: {len(bitcoin_articles)}개")
                for article in bitcoin_articles:
                    print(f"  - ID {article['id']}: {article['title']}")
                
                # 3. 직접 벡터 검색 테스트
                query = "bitcoin"
                query_embedding = model.encode(query).tolist()
                
                print(f"\n검색 쿼리: '{query}'")
                print(f"임베딩 차원: {len(query_embedding)}")
                
                # 간단한 거리 계산 테스트
                cur.execute("""
                    SELECT id, title, 
                           embedding <=> %s::vector as distance
                    FROM crypto_news_vectors
                    ORDER BY embedding <=> %s::vector
                    LIMIT 5
                """, (query_embedding, query_embedding))
                
                results = cur.fetchall()
                print(f"\n벡터 검색 결과 (거리 기준):")
                for i, result in enumerate(results, 1):
                    distance = result['distance']
                    similarity = 1 - distance
                    print(f"{i}. {result['title'][:60]}...")
                    print(f"   거리: {distance:.3f}, 유사도: {similarity:.3f}")
                
                # 4. 임계값별 결과 확인
                thresholds = [0.0, 0.1, 0.2, 0.3]
                for threshold in thresholds:
                    cur.execute("""
                        SELECT COUNT(*) as count
                        FROM crypto_news_vectors
                        WHERE 1 - (embedding <=> %s::vector) > %s
                    """, (query_embedding, threshold))
                    
                    count = cur.fetchone()['count']
                    print(f"임계값 {threshold}: {count}개 결과")
                
    except Exception as e:
        print(f"디버깅 실패: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    debug_search()