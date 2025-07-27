#!/usr/bin/env python3
"""
비트코인 관련 뉴스 150개 수집
"""

import os
import logging
import asyncio
from services.newsdata_collector import NewsDataCollector
from services.dual_database_service import DualDatabaseService
from services.newspaper_preprocessor import NewspaperPreprocessor

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def collect_bitcoin_news():
    """비트코인 뉴스 150개 수집"""
    
    # API 키 설정
    api_key = "pub_c87f109d79cf4053bfa48c3cd47e8f6a"
    os.environ['NEWSDATA_API_KEY'] = api_key
    
    try:
        # 서비스 초기화
        logger.info("🚀 서비스 초기화 중...")
        newsdata_collector = NewsDataCollector(api_key=api_key)
        dual_db = DualDatabaseService()
        preprocessor = NewspaperPreprocessor()
        
        # 비트코인 관련 키워드
        bitcoin_keywords = [
            "bitcoin", "BTC", "cryptocurrency", "crypto", "blockchain",
            "비트코인", "암호화폐", "블록체인"
        ]
        
        logger.info("📰 비트코인 뉴스 수집 시작...")
        
        collected_articles = []
        
        # 각 키워드로 뉴스 수집
        for keyword in bitcoin_keywords:
            try:
                logger.info(f"🔍 '{keyword}' 키워드로 뉴스 수집 중...")
                
                # 키워드별로 20개씩 수집
                articles = await newsdata_collector.collect_news(
                    query=keyword,
                    language="en",
                    size=20
                )
                
                logger.info(f"✅ '{keyword}': {len(articles)}개 기사 수집")
                collected_articles.extend(articles)
                
                # 중복 제거
                unique_articles = {}
                for article in collected_articles:
                    url = article.get('url', '')
                    if url and url not in unique_articles:
                        unique_articles[url] = article
                
                collected_articles = list(unique_articles.values())
                
                if len(collected_articles) >= 150:
                    logger.info(f"🎯 목표 달성: {len(collected_articles)}개 기사 수집")
                    break
                    
            except Exception as e:
                logger.error(f"'{keyword}' 수집 실패: {e}")
                continue
        
        logger.info(f"📊 총 수집된 기사: {len(collected_articles)}개")
        
        # 수집된 기사 처리 및 저장
        logger.info("🔄 기사 처리 및 저장 중...")
        
        processed_count = 0
        for i, article in enumerate(collected_articles, 1):
            try:
                # 기사 전처리
                processed_article = preprocessor.process_article(article)
                
                if processed_article:
                    # 이중 데이터베이스에 저장
                    success = dual_db.insert_news_article(processed_article)
                    
                    if success:
                        processed_count += 1
                        
                        if processed_count % 10 == 0:
                            logger.info(f"📈 처리 진행: {processed_count}/{len(collected_articles)}")
                    else:
                        logger.warning(f"저장 실패: {article.get('title', '제목없음')[:50]}...")
                else:
                    logger.warning(f"전처리 실패: {article.get('title', '제목없음')[:50]}...")
                    
            except Exception as e:
                logger.error(f"기사 처리 실패: {e}")
                continue
        
        # 최종 통계
        stats = dual_db.get_statistics()
        
        logger.info("🎉 비트코인 뉴스 수집 완료!")
        logger.info(f"📊 최종 통계:")
        logger.info(f"   - 수집된 기사: {len(collected_articles)}개")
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
    result = asyncio.run(collect_bitcoin_news())
    
    if result > 0:
        print(f"✅ 비트코인 뉴스 {result}개 수집 완료!")
        print("이제 비트코인 검색이 가능합니다! 🚀")
    else:
        print("❌ 뉴스 수집 실패")