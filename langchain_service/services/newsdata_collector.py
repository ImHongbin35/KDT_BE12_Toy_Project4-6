"""
NewsData.io API를 사용한 뉴스 수집기
"""

import logging
import requests
import time
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import os
from dataclasses import dataclass
import json

logger = logging.getLogger(__name__)

@dataclass
class NewsArticle:
    """뉴스 기사 데이터 클래스"""
    title: str
    description: str
    content: str
    url: str
    source: str
    published_date: str
    image_url: Optional[str] = None
    category: Optional[str] = None
    keywords: Optional[List[str]] = None
    language: str = "en"
    country: Optional[str] = None

class NewsDataCollector:
    """NewsData.io API를 사용한 뉴스 수집기"""
    
    def __init__(self, api_key: Optional[str] = None):
        """
        NewsData 수집기 초기화
        
        Args:
            api_key (str): NewsData.io API 키
        """
        self.api_key = api_key or os.getenv('NEWSDATA_API_KEY')
        if not self.api_key:
            raise ValueError("NewsData.io API 키가 필요합니다. NEWSDATA_API_KEY 환경변수를 설정하거나 api_key 매개변수를 제공하세요.")
        
        self.base_url = "https://newsdata.io/api/1/news"
        self.session = requests.Session()
        self.session.headers.update({
            'X-ACCESS-KEY': self.api_key,
            'Content-Type': 'application/json'
        })
        
        logger.info("NewsData.io 수집기 초기화 완료")
    
    def collect_crypto_news(self, 
                          limit: int = 50, 
                          hours_back: int = 24,
                          languages: List[str] = None) -> List[NewsArticle]:
        """
        암호화폐 관련 뉴스 수집
        
        Args:
            limit (int): 수집할 뉴스 개수
            hours_back (int): 몇 시간 전까지의 뉴스를 수집할지
            languages (List[str]): 언어 목록 (기본값: ['en'])
            
        Returns:
            List[NewsArticle]: 수집된 뉴스 기사 목록
        """
        if languages is None:
            languages = ['en']
            
        articles = []
        
        # 암호화폐 관련 키워드들
        crypto_keywords = [
            "bitcoin", "ethereum", "crypto", "cryptocurrency", "blockchain",
            "BTC", "ETH", "altcoin", "defi", "nft", "web3", "metaverse",
            "coinbase", "binance", "trading", "investment", "digital currency"
        ]
        
        # 각 언어별로 뉴스 수집
        for language in languages:
            try:
                # 암호화폐 키워드로 검색
                params = {
                    'apikey': self.api_key,
                    'q': ' OR '.join(crypto_keywords[:5]),  # API 한계로 인해 키워드 수 제한
                    'language': language,
                    'size': min(limit, 50)  # API 한계
                }
                
                logger.info(f"뉴스 수집 시작 - 언어: {language}, 키워드: {params['q']}")
                
                response = self.session.get(self.base_url, params=params)
                response.raise_for_status()
                
                data = response.json()
                
                if data.get('status') == 'success':
                    news_items = data.get('results', [])
                    logger.info(f"{language} 언어로 {len(news_items)}개 뉴스 수집")
                    
                    for item in news_items:
                        try:
                            article = self._parse_news_item(item, language)
                            if article and self._is_crypto_related(article):
                                articles.append(article)
                        except Exception as e:
                            logger.warning(f"뉴스 파싱 실패: {e}")
                            continue
                            
                else:
                    logger.error(f"NewsData API 오류: {data.get('message', 'Unknown error')}")
                    
                # API 제한을 위한 대기
                time.sleep(1)
                
            except requests.exceptions.RequestException as e:
                logger.error(f"NewsData API 요청 실패 ({language}): {e}")
                continue
            except Exception as e:
                logger.error(f"뉴스 수집 중 오류 ({language}): {e}")
                continue
        
        # 중복 제거 (URL 기준)
        unique_articles = []
        seen_urls = set()
        
        for article in articles:
            if article.url not in seen_urls:
                unique_articles.append(article)
                seen_urls.add(article.url)
        
        logger.info(f"총 {len(unique_articles)}개의 고유한 암호화폐 뉴스 수집 완료")
        return unique_articles[:limit]  # 요청된 개수만큼 반환
    
    def _parse_news_item(self, item: Dict[str, Any], language: str) -> Optional[NewsArticle]:
        """뉴스 아이템을 NewsArticle 객체로 변환"""
        try:
            # 필수 필드 검증
            if not all(key in item for key in ['title', 'link']):
                return None
            
            # 발행일 파싱
            published_date = item.get('pubDate', '')
            if published_date:
                try:
                    # ISO 8601 형식으로 변환
                    dt = datetime.fromisoformat(published_date.replace('Z', '+00:00'))
                    published_date = dt.isoformat()
                except (ValueError, AttributeError):
                    published_date = datetime.now().isoformat()
            else:
                published_date = datetime.now().isoformat()
            
            # 키워드 추출
            keywords = []
            if item.get('keywords'):
                keywords = item['keywords'] if isinstance(item['keywords'], list) else [item['keywords']]
            
            # 소스 정보 처리
            source_info = item.get('source_id', 'unknown')
            if isinstance(source_info, dict):
                source_info = source_info.get('name', 'unknown')
            
            article = NewsArticle(
                title=item.get('title', '').strip(),
                description=item.get('description', '').strip(),
                content=item.get('content', item.get('description', '')).strip(),
                url=item.get('link', '').strip(),
                source=source_info,
                published_date=published_date,
                image_url=item.get('image_url'),
                category=', '.join(item.get('category', [])) if item.get('category') else None,
                keywords=keywords,
                language=language,
                country=', '.join(item.get('country', [])) if item.get('country') else None
            )
            
            return article
            
        except Exception as e:
            logger.warning(f"뉴스 아이템 파싱 실패: {e}")
            return None
    
    def _is_crypto_related(self, article: NewsArticle) -> bool:
        """기사가 암호화폐 관련인지 확인"""
        crypto_terms = [
            'bitcoin', 'btc', 'ethereum', 'eth', 'crypto', 'cryptocurrency',
            'blockchain', 'altcoin', 'defi', 'nft', 'web3', 'metaverse',
            'coinbase', 'binance', 'trading', 'digital currency', 'stablecoin',
            'mining', 'wallet', 'exchange', 'token', 'ico', 'dao'
        ]
        
        # 제목과 설명에서 암호화폐 관련 용어 검색
        text_to_check = f"{article.title} {article.description}".lower()
        
        for term in crypto_terms:
            if term in text_to_check:
                return True
                
        return False
    
    def get_api_usage(self) -> Dict[str, Any]:
        """API 사용량 정보 조회 (NewsData.io에서 지원하는 경우)"""
        try:
            # NewsData.io는 별도의 usage endpoint가 없으므로 기본 정보만 반환
            return {
                "api_key_status": "active" if self.api_key else "missing",
                "base_url": self.base_url,
                "session_active": True
            }
        except Exception as e:
            logger.error(f"API 사용량 조회 실패: {e}")
            return {"error": str(e)}
    
    def test_connection(self) -> bool:
        """API 연결 테스트"""
        try:
            params = {
                'q': 'bitcoin',
                'size': 1,
                'language': 'en'
            }
            
            response = self.session.get(self.base_url, params=params)
            response.raise_for_status()
            
            data = response.json()
            success = data.get('status') == 'success'
            
            if success:
                logger.info("NewsData.io API 연결 테스트 성공")
            else:
                logger.error(f"NewsData.io API 연결 테스트 실패: {data.get('message')}")
            
            return success
            
        except Exception as e:
            logger.error(f"NewsData.io API 연결 테스트 실패: {e}")
            return False

if __name__ == "__main__":
    # 테스트 코드
    logging.basicConfig(level=logging.INFO)
    
    try:
        collector = NewsDataCollector()
        
        # 연결 테스트
        if collector.test_connection():
            print("✅ API 연결 성공")
            
            # 뉴스 수집 테스트
            articles = collector.collect_crypto_news(limit=5, hours_back=24)
            print(f"📰 수집된 뉴스: {len(articles)}개")
            
            for i, article in enumerate(articles, 1):
                print(f"{i}. {article.title} - {article.source}")
        else:
            print("❌ API 연결 실패")
            
    except Exception as e:
        print(f"❌ 오류: {e}")