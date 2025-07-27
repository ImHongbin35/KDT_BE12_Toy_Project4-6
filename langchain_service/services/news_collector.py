"""
NewsData.io API + Newspaper3k 기반 뉴스 수집기
기존 RSS 크롤링을 대체하여 더 안정적이고 고품질의 뉴스 수집 제공
"""

import logging
import sys
import os
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import time
import json
import redis
from dataclasses import asdict

# NewsData.io 수집기 및 Newspaper3k 전처리기 import
from .newsdata_collector import NewsDataCollector, NewsArticle
from .newspaper_preprocessor import NewspaperPreprocessor, ProcessedArticle

# Windows 콘솔 UTF-8 설정
if sys.platform == "win32":
    os.environ['PYTHONIOENCODING'] = 'utf-8'

class NewsCollector:
    def __init__(self, 
                 redis_host: str = "localhost", 
                 redis_port: int = 6379,
                 newsdata_api_key: Optional[str] = None):
        """
        뉴스 수집기 초기화 (NewsData.io + Newspaper3k 기반)
        
        Args:
            redis_host: Redis 서버 호스트
            redis_port: Redis 서버 포트
            newsdata_api_key: NewsData.io API 키
        """
        self.logger = logging.getLogger(__name__)
        
        # Redis 연결 (캐싱용)
        try:
            self.redis_client = redis.Redis(host=redis_host, port=redis_port, decode_responses=True)
            self.redis_client.ping()
            self.logger.info("Redis connected successfully")
        except Exception as e:
            self.logger.error(f"Redis connection failed: {e}")
            self.redis_client = None
        
        # NewsData.io 수집기 초기화
        try:
            self.newsdata_collector = NewsDataCollector(api_key=newsdata_api_key)
            self.logger.info("NewsData.io 수집기 초기화 완료")
        except Exception as e:
            self.logger.error(f"NewsData.io 수집기 초기화 실패: {e}")
            self.newsdata_collector = None
        
        # Newspaper3k 전처리기 초기화
        try:
            self.preprocessor = NewspaperPreprocessor(max_workers=4)
            self.logger.info("Newspaper3k 전처리기 초기화 완료")
        except Exception as e:
            self.logger.error(f"Newspaper3k 전처리기 초기화 실패: {e}")
            self.preprocessor = None
        
        # 수집 통계
        self.collection_stats = {
            'total_collected': 0,
            'total_processed': 0,
            'total_saved': 0,
            'duplicates_filtered': 0,
            'errors': []
        }
    
    def is_duplicate(self, article_url: str) -> bool:
        """중복 기사 확인 (Redis 기반)"""
        if not self.redis_client:
            return False
        
        key = f"news:url:{hash(article_url)}"
        return self.redis_client.exists(key)
    
    def mark_as_processed(self, article_url: str, expiry_hours: int = 168):  # 7일
        """처리된 기사로 표시"""
        if not self.redis_client:
            return
        
        key = f"news:url:{hash(article_url)}"
        self.redis_client.setex(key, expiry_hours * 3600, "processed")  # Redis는 초 단위
    
    def collect_crypto_news(self, 
                           limit: int = 50, 
                           hours_back: int = 24,
                           languages: List[str] = None) -> List[ProcessedArticle]:
        """
        NewsData.io API를 통해 암호화폐 뉴스 수집 및 Newspaper3k로 전처리
        
        Args:
            limit: 수집할 뉴스 개수
            hours_back: 몇 시간 전까지의 뉴스 수집
            languages: 언어 목록 (기본값: ['en'])
            
        Returns:
            List[ProcessedArticle]: 전처리된 뉴스 기사 목록
        """
        if not self.newsdata_collector:
            self.logger.error("NewsData.io 수집기가 초기화되지 않았습니다")
            return []
        
        if not self.preprocessor:
            self.logger.error("Newspaper3k 전처리기가 초기화되지 않았습니다")
            return []
        
        if languages is None:
            languages = ['en']
        
        self.logger.info(f"뉴스 수집 시작: {limit}개, {hours_back}시간 전부터, 언어: {languages}")
        
        # 통계 초기화
        self.collection_stats = {
            'total_collected': 0,
            'total_processed': 0,
            'total_saved': 0,
            'duplicates_filtered': 0,
            'errors': []
        }
        
        try:
            # 1단계: NewsData.io로 원본 뉴스 수집
            raw_articles = self.newsdata_collector.collect_crypto_news(
                limit=limit,
                hours_back=hours_back,
                languages=languages
            )
            
            self.collection_stats['total_collected'] = len(raw_articles)
            self.logger.info(f"원본 뉴스 수집 완료: {len(raw_articles)}개")
            
            if not raw_articles:
                self.logger.warning("수집된 뉴스가 없습니다")
                return []
            
            # 중복 제거
            unique_articles = []
            for article in raw_articles:
                if hasattr(article, 'url') and not self.is_duplicate(article.url):
                    unique_articles.append(asdict(article))
                    self.mark_as_processed(article.url)
                else:
                    self.collection_stats['duplicates_filtered'] += 1
            
            self.logger.info(f"중복 제거 후: {len(unique_articles)}개 (중복 {self.collection_stats['duplicates_filtered']}개 제거)")
            
            if not unique_articles:
                self.logger.warning("중복 제거 후 남은 뉴스가 없습니다")
                return []
            
            # 2단계: Newspaper3k로 전처리
            processed_articles = self.preprocessor.process_articles(unique_articles)
            
            self.collection_stats['total_processed'] = len(processed_articles)
            self.logger.info(f"전처리 완료: {len(processed_articles)}개")
            
            # 3단계: 캐시에 저장
            if processed_articles:
                self.save_articles_to_cache(processed_articles)
                self.collection_stats['total_saved'] = len(processed_articles)
            
            # 처리 통계 로깅
            if processed_articles:
                stats = self.preprocessor.get_processing_stats(processed_articles)
                self.logger.info(f"처리 통계: {stats}")
            
            return processed_articles
            
        except Exception as e:
            error_msg = f"뉴스 수집 중 오류 발생: {e}"
            self.logger.error(error_msg)
            self.collection_stats['errors'].append(error_msg)
            return []
    
    def save_articles_to_cache(self, articles: List[ProcessedArticle]) -> None:
        """전처리된 기사들을 Redis 캐시에 저장"""
        if not self.redis_client:
            self.logger.warning("Redis 클라이언트가 없어 캐시 저장을 건너뜁니다")
            return
        
        try:
            cache_key = f"news:processed:{int(time.time())}"
            articles_data = [asdict(article) for article in articles]
            
            self.redis_client.setex(
                cache_key,
                3600 * 24,  # 24시간 보관
                json.dumps(articles_data, ensure_ascii=False, default=str)
            )
            
            # 최신 캐시 키 업데이트
            self.redis_client.set("news:latest_cache_key", cache_key)
            
            self.logger.info(f"{len(articles)}개 기사를 캐시에 저장했습니다 (키: {cache_key})")
            
        except Exception as e:
            self.logger.error(f"캐시 저장 실패: {e}")
    
    def get_cached_articles(self) -> List[ProcessedArticle]:
        """캐시에서 최신 기사들 조회"""
        if not self.redis_client:
            return []
        
        try:
            latest_key = self.redis_client.get("news:latest_cache_key")
            if not latest_key:
                return []
            
            cached_data = self.redis_client.get(latest_key)
            if not cached_data:
                return []
            
            articles_data = json.loads(cached_data)
            return [ProcessedArticle(**data) for data in articles_data]
            
        except Exception as e:
            self.logger.error(f"캐시 조회 실패: {e}")
            return []
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """수집 통계 정보 반환"""
        return self.collection_stats.copy()
    
    def test_apis(self) -> Dict[str, bool]:
        """API 연결 테스트"""
        results = {
            'newsdata_io': False,
            'redis': False
        }
        
        # NewsData.io 테스트
        if self.newsdata_collector:
            results['newsdata_io'] = self.newsdata_collector.test_connection()
        
        # Redis 테스트
        if self.redis_client:
            try:
                self.redis_client.ping()
                results['redis'] = True
            except Exception as e:
                self.logger.error(f"Redis 연결 테스트 실패: {e}")
        
        return results
    
    # 레거시 메서드들 (호환성을 위해 유지하되 deprecated 경고)
    def collect_all_news(self, limit_per_source: int = 25) -> List[Dict[str, Any]]:
        """
        레거시 메서드: collect_crypto_news() 사용을 권장
        """
        self.logger.warning("collect_all_news()는 deprecated입니다. collect_crypto_news()를 사용하세요.")
        
        try:
            processed_articles = self.collect_crypto_news(limit=limit_per_source * 4)
            # ProcessedArticle을 Dict로 변환 (기존 인터페이스 호환성)
            return [asdict(article) for article in processed_articles]
        except Exception as e:
            self.logger.error(f"레거시 뉴스 수집 실패: {e}")
            return []

if __name__ == "__main__":
    # 테스트 코드
    logging.basicConfig(level=logging.INFO, 
                       format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    
    # 환경변수에서 API 키 가져오기
    api_key = os.getenv('NEWSDATA_API_KEY')
    if not api_key:
        print("❌ NEWSDATA_API_KEY 환경변수를 설정해주세요")
        sys.exit(1)
    
    try:
        collector = NewsCollector(newsdata_api_key=api_key)
        
        # API 연결 테스트
        test_results = collector.test_apis()
        print(f"🔍 API 테스트 결과: {test_results}")
        
        if test_results.get('newsdata_io', False):
            # 뉴스 수집 테스트
            articles = collector.collect_crypto_news(limit=5, hours_back=24)
            print(f"📰 수집된 뉴스: {len(articles)}개")
            
            # 통계 출력
            stats = collector.get_collection_stats()
            print(f"📊 수집 통계: {stats}")
            
            # 첫 번째 기사 상세 정보 출력
            if articles:
                first_article = articles[0]
                print(f"\n📄 첫 번째 기사:")
                print(f"제목: {first_article.title}")
                print(f"소스: {first_article.source}")
                print(f"키워드: {first_article.keywords[:5]}")  # 처음 5개만
                print(f"감정: {first_article.sentiment}")
        else:
            print("❌ NewsData.io API 연결에 실패했습니다")
            
    except Exception as e:
        print(f"❌ 오류: {e}")