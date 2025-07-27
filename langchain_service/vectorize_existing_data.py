#!/usr/bin/env python3
"""
기존 본문 데이터를 벡터화하여 테스트 데이터 생성
"""

import logging
import sys
from services.dual_database_service import DualDatabaseService
from services.newspaper_preprocessor import NewspaperPreprocessor

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def vectorize_existing_data():
    """기존 본문 데이터를 벡터화"""
    try:
        # 서비스 초기화
        dual_db = DualDatabaseService()
        preprocessor = NewspaperPreprocessor()
        
        # 로컬 PostgreSQL에서 벡터화되지 않은 데이터 조회
        with dual_db.get_local_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT id, title, content, url, source, published_date, keywords, sentiment
                    FROM crypto_news_content
                    WHERE id NOT IN (
                        SELECT DISTINCT content_id 
                        FROM crypto_news_vectors 
                        WHERE content_id IS NOT NULL
                    )
                    LIMIT 10
                """)
                
                local_data = cur.fetchall()
        
        logger.info(f"벡터화할 데이터: {len(local_data)}개")
        
        if not local_data:
            logger.info("벡터화할 새로운 데이터가 없습니다.")
            return
        
        # 각 데이터를 처리하여 벡터화
        processed_count = 0
        
        for row in local_data:
            try:
                content_id = row[0]
                title = row[1] or ''
                content = row[2] or ''
                url = row[3] or ''
                source = row[4] or ''
                published_date = row[5]
                keywords = row[6] or []
                sentiment = row[7] or 'neutral'
                
                # 요약 생성 (간단한 요약)
                if len(content) > 300:
                    summary = content[:300] + "..."
                else:
                    summary = content
                
                # 벡터 데이터 생성을 위한 딕셔너리
                article_data = {
                    'title': title,
                    'content': content,
                    'summary': summary,
                    'url': url,
                    'source': source,
                    'published_date': published_date,
                    'keywords': keywords,
                    'sentiment': sentiment
                }
                
                # 벡터 데이터 저장
                success = dual_db._insert_vector_data(article_data, content_id)
                
                if success:
                    processed_count += 1
                    logger.info(f"벡터화 완료: {title[:50]}...")
                else:
                    logger.warning(f"벡터화 실패: {title[:50]}...")
                    
            except Exception as e:
                logger.error(f"데이터 처리 실패: {e}")
                continue
        
        # 결과 확인
        stats = dual_db.get_statistics()
        logger.info(f"처리 완료: {processed_count}개 벡터화")
        logger.info(f"최종 통계 - 본문: {stats.get('content_articles', 0)}개, 벡터: {stats.get('vector_articles', 0)}개")
        
        return processed_count > 0
        
    except Exception as e:
        logger.error(f"벡터화 실패: {e}")
        return False

if __name__ == "__main__":
    logger.info("기존 데이터 벡터화 시작...")
    success = vectorize_existing_data()
    
    if success:
        print("✅ 벡터화 완료! 이제 뉴스 검색이 가능합니다.")
    else:
        print("❌ 벡터화 실패")