#!/usr/bin/env python3
"""
비트코인 관련 뉴스 수집 (간단 버전)
"""

import os
import logging
from services.newsdata_collector import NewsDataCollector
from services.dual_database_service import DualDatabaseService
from services.newspaper_preprocessor import NewspaperPreprocessor

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def collect_bitcoin_news():
    """비트코인 뉴스 수집"""
    
    # API 키 설정
    api_key = "pub_c87f109d79cf4053bfa48c3cd47e8f6a"
    os.environ['NEWSDATA_API_KEY'] = api_key
    
    try:
        # 서비스 초기화
        logger.info("서비스 초기화 중...")
        newsdata_collector = NewsDataCollector(api_key=api_key)
        dual_db = DualDatabaseService()
        preprocessor = NewspaperPreprocessor()
        
        logger.info("암호화폐 뉴스 수집 시작...")
        
        # 암호화폐 뉴스 수집 (최대 100개)
        articles = newsdata_collector.collect_crypto_news(
            limit=100,
            hours_back=72,  # 3일간의 뉴스
            languages=['en']
        )
        
        logger.info(f"수집된 기사: {len(articles)}개")
        
        if not articles:
            logger.warning("수집된 기사가 없습니다.")
            return 0
        
        # 수집된 기사 처리 및 저장
        logger.info("기사 처리 및 저장 중...")
        
        processed_count = 0
        for i, article in enumerate(articles, 1):
            try:
                # 기사를 딕셔너리로 변환
                article_dict = {
                    'title': article.title,
                    'content': article.content,
                    'url': article.url,
                    'source': article.source,
                    'published_date': article.published_date,
                    'keywords': getattr(article, 'keywords', []),
                    'sentiment': getattr(article, 'sentiment', 'neutral'),
                    'raw_data': {}
                }
                
                # 기사 전처리
                processed_article = preprocessor.process_article(article_dict)
                
                if processed_article:
                    # 이중 데이터베이스에 저장
                    success = dual_db.insert_news_article(processed_article)
                    
                    if success:
                        processed_count += 1
                        
                        if processed_count % 10 == 0:
                            logger.info(f"처리 진행: {processed_count}/{len(articles)}")
                    else:
                        logger.warning(f"저장 실패: {article.title[:50]}...")
                else:
                    logger.warning(f"전처리 실패: {article.title[:50]}...")
                    
            except Exception as e:
                logger.error(f"기사 처리 실패: {e}")
                continue
        
        # 최종 통계
        stats = dual_db.get_statistics()
        
        logger.info("비트코인 뉴스 수집 완료!")
        logger.info(f"최종 통계:")
        logger.info(f"   - 수집된 기사: {len(articles)}개")
        logger.info(f"   - 처리된 기사: {processed_count}개")
        logger.info(f"   - 로컬 PostgreSQL: {stats.get('content_articles', 0)}개")
        logger.info(f"   - Docker pgvector: {stats.get('vector_articles', 0)}개")
        
        return processed_count
        
    except Exception as e:
        logger.error(f"뉴스 수집 실패: {e}")
        import traceback
        traceback.print_exc()
        return 0

if __name__ == "__main__":
    result = collect_bitcoin_news()
    
    if result > 0:
        print(f"비트코인 뉴스 {result}개 수집 완료!")
        print("이제 비트코인 검색이 가능합니다!")
    else:
        print("뉴스 수집 실패")