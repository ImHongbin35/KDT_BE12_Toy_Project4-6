#!/usr/bin/env python3
"""
직접 NewsData API로 비트코인 뉴스 수집
"""

import os
import requests
import logging
from services.dual_database_service import DualDatabaseService
from services.newspaper_preprocessor import NewspaperPreprocessor
from datetime import datetime

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def collect_bitcoin_direct():
    """직접 API로 비트코인 뉴스 수집"""
    
    api_key = "pub_c87f109d79cf4053bfa48c3cd47e8f6a"
    base_url = "https://newsdata.io/api/1/news"
    
    try:
        # 서비스 초기화
        logger.info("서비스 초기화 중...")
        dual_db = DualDatabaseService()
        preprocessor = NewspaperPreprocessor()
        
        # 여러 키워드로 순차 수집
        keywords = ['bitcoin', 'ethereum', 'cryptocurrency', 'crypto', 'blockchain']
        all_articles = []
        
        for keyword in keywords:
            try:
                logger.info(f"'{keyword}' 키워드로 뉴스 수집 중...")
                
                params = {
                    'apikey': api_key,
                    'q': keyword,
                    'language': 'en',
                    'size': 10  # 키워드당 10개씩
                }
                
                response = requests.get(base_url, params=params)
                
                if response.status_code == 200:
                    data = response.json()
                    
                    if data.get('status') == 'success':
                        results = data.get('results', [])
                        logger.info(f"'{keyword}': {len(results)}개 기사 수집")
                        
                        for item in results:
                            # 중복 체크 (URL 기준)
                            url = item.get('link', '')
                            if url and not any(art.get('url') == url for art in all_articles):
                                article_dict = {
                                    'title': item.get('title', ''),
                                    'content': item.get('description', '') or item.get('content', ''),
                                    'url': url,
                                    'source': item.get('source_id', ''),
                                    'published_date': item.get('pubDate'),
                                    'keywords': [keyword],
                                    'sentiment': 'neutral',
                                    'raw_data': item
                                }
                                all_articles.append(article_dict)
                    else:
                        logger.error(f"API 오류: {data}")
                else:
                    logger.error(f"HTTP 오류 ({keyword}): {response.status_code}")
                    
            except Exception as e:
                logger.error(f"'{keyword}' 수집 실패: {e}")
                continue
        
        logger.info(f"총 수집된 기사: {len(all_articles)}개")
        
        if not all_articles:
            logger.warning("수집된 기사가 없습니다.")
            return 0
        
        # 수집된 기사 처리 및 저장
        logger.info("기사 처리 및 저장 중...")
        
        processed_count = 0
        for i, article in enumerate(all_articles, 1):
            try:
                # URL이 없으면 건너뛰기
                if not article.get('url'):
                    continue
                
                # 기사 전처리
                processed_article = preprocessor.process_article(article)
                
                if processed_article:
                    # 이중 데이터베이스에 저장
                    success = dual_db.insert_news_article(processed_article)
                    
                    if success:
                        processed_count += 1
                        logger.info(f"저장 완료 ({processed_count}): {article.get('title', '제목없음')[:50]}...")
                    else:
                        logger.warning(f"저장 실패: {article.get('title', '제목없음')[:50]}...")
                else:
                    logger.warning(f"전처리 실패: {article.get('title', '제목없음')[:50]}...")
                    
            except Exception as e:
                logger.error(f"기사 처리 실패: {e}")
                continue
        
        # 최종 통계
        stats = dual_db.get_statistics()
        
        logger.info("비트코인 뉴스 수집 완료!")
        logger.info(f"최종 통계:")
        logger.info(f"   - 수집된 기사: {len(all_articles)}개")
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
    result = collect_bitcoin_direct()
    
    if result > 0:
        print(f"비트코인 뉴스 {result}개 수집 완료!")
        print("이제 비트코인 검색이 가능합니다!")
    else:
        print("뉴스 수집 실패")