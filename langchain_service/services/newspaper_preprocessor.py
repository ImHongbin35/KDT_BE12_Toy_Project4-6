"""
Newspaper3k를 사용한 뉴스 전처리기
"""

import logging
import time
import re
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import nltk
from newspaper import Article, Config
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from urllib.parse import urlparse
import hashlib

logger = logging.getLogger(__name__)

@dataclass
class ProcessedArticle:
    """전처리된 뉴스 기사 데이터 클래스"""
    title: str
    content: str
    summary: str
    url: str
    source: str
    published_date: str
    keywords: List[str]
    sentiment: str
    author: Optional[str] = None
    top_image: Optional[str] = None
    videos: List[str] = None
    meta_description: Optional[str] = None
    meta_keywords: List[str] = None
    language: str = "en"
    word_count: int = 0
    reading_time: int = 0  # 분 단위
    is_crypto_related: bool = True
    confidence_score: float = 0.0
    raw_data: Optional[Dict] = None

class NewspaperPreprocessor:
    """Newspaper3k를 사용한 뉴스 전처리기"""
    
    def __init__(self, max_workers: int = 4):
        """
        전처리기 초기화
        
        Args:
            max_workers (int): 동시 처리 워커 수
        """
        self.max_workers = max_workers
        
        # Newspaper3k 설정
        self.config = Config()
        self.config.browser_user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        self.config.request_timeout = 10
        self.config.number_threads = 1
        self.config.fetch_images = False  # 성능 향상을 위해 이미지 다운로드 비활성화
        self.config.memoize_articles = False
        
        # NLTK 데이터 다운로드 (필요한 경우)
        self._download_nltk_data()
        
        # 암호화폐 관련 키워드
        self.crypto_keywords = {
            'primary': [
                'bitcoin', 'btc', 'ethereum', 'eth', 'cryptocurrency', 'crypto',
                'blockchain', 'altcoin', 'defi', 'nft', 'web3'
            ],
            'secondary': [
                'coinbase', 'binance', 'trading', 'digital currency', 'stablecoin',
                'mining', 'wallet', 'exchange', 'token', 'ico', 'dao', 'metaverse',
                'smart contract', 'consensus', 'validator', 'staking'
            ]
        }
        
        logger.info("Newspaper3k 전처리기 초기화 완료")
    
    def _download_nltk_data(self):
        """필요한 NLTK 데이터 다운로드"""
        try:
            import ssl
            try:
                _create_unverified_https_context = ssl._create_unverified_context
            except AttributeError:
                pass
            else:
                ssl._create_default_https_context = _create_unverified_https_context
            
            nltk.download('punkt', quiet=True)
            nltk.download('stopwords', quiet=True)
            logger.info("NLTK 데이터 다운로드 완료")
        except Exception as e:
            logger.warning(f"NLTK 데이터 다운로드 실패: {e}")
    
    def process_articles(self, raw_articles: List[Dict[str, Any]]) -> List[ProcessedArticle]:
        """
        뉴스 기사들을 병렬 처리
        
        Args:
            raw_articles: 원본 뉴스 기사 목록
            
        Returns:
            List[ProcessedArticle]: 전처리된 기사 목록
        """
        logger.info(f"뉴스 전처리 시작: {len(raw_articles)}개 기사")
        processed_articles = []
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 각 기사를 비동기적으로 처리
            future_to_article = {
                executor.submit(self._process_single_article, article): article 
                for article in raw_articles
            }
            
            for i, future in enumerate(as_completed(future_to_article)):
                try:
                    processed_article = future.result(timeout=30)
                    if processed_article:
                        processed_articles.append(processed_article)
                        
                    # 진행률 로깅
                    if (i + 1) % 10 == 0 or (i + 1) == len(raw_articles):
                        logger.info(f"전처리 진행률: {i + 1}/{len(raw_articles)}")
                        
                except Exception as e:
                    article = future_to_article[future]
                    logger.error(f"기사 전처리 실패 ({article.get('url', 'unknown')}): {e}")
                    continue
        
        logger.info(f"전처리 완료: {len(processed_articles)}/{len(raw_articles)}개 성공")
        return processed_articles
    
    def _process_single_article(self, raw_article: Dict[str, Any]) -> Optional[ProcessedArticle]:
        """단일 기사 전처리"""
        try:
            url = raw_article.get('url', '').strip()
            if not url:
                logger.warning("URL이 없는 기사 건너뜀")
                return None
            
            # Newspaper3k로 기사 파싱
            article = Article(url, config=self.config)
            
            try:
                article.download()
                article.parse()
                article.nlp()  # 키워드 추출 및 요약
            except Exception as e:
                logger.warning(f"기사 파싱 실패 ({url}): {e}")
                # 파싱 실패 시 원본 데이터 사용
                return self._create_fallback_article(raw_article)
            
            # 기사 내용 검증
            if not article.text or len(article.text.strip()) < 100:
                logger.warning(f"기사 내용이 너무 짧음 ({url})")
                return self._create_fallback_article(raw_article)
            
            # 암호화폐 관련성 검사
            crypto_relevance = self._check_crypto_relevance(article.title + " " + article.text)
            if not crypto_relevance['is_related']:
                logger.info(f"암호화폐와 관련 없는 기사: {article.title[:50]}...")
                return None
            
            # 감정 분석
            sentiment = self._analyze_sentiment(article.text)
            
            # 키워드 정리 및 확장
            keywords = self._process_keywords(article.keywords, article.text)
            
            # 메타 키워드 추출
            meta_keywords = []
            if hasattr(article, 'meta_keywords') and article.meta_keywords:
                meta_keywords = [kw.strip() for kw in article.meta_keywords.split(',')][:10]
            
            # 읽기 시간 계산 (평균 200 단어/분)
            word_count = len(article.text.split())
            reading_time = max(1, round(word_count / 200))
            
            # 발행일 처리
            published_date = self._process_publish_date(article.publish_date, raw_article.get('published_date'))
            
            processed_article = ProcessedArticle(
                title=article.title.strip() if article.title else raw_article.get('title', 'No Title'),
                content=article.text.strip(),
                summary=self._generate_summary(article.summary, article.text),
                url=url,
                source=self._extract_source(url, raw_article.get('source')),
                published_date=published_date,
                keywords=keywords,
                sentiment=sentiment,
                author=', '.join(article.authors) if article.authors else None,
                top_image=article.top_image if hasattr(article, 'top_image') else None,
                videos=list(article.movies) if hasattr(article, 'movies') else [],
                meta_description=article.meta_description if hasattr(article, 'meta_description') else None,
                meta_keywords=meta_keywords,
                language=article.meta_lang if hasattr(article, 'meta_lang') else 'en',
                word_count=word_count,
                reading_time=reading_time,
                is_crypto_related=crypto_relevance['is_related'],
                confidence_score=crypto_relevance['confidence'],
                raw_data=raw_article
            )
            
            return processed_article
            
        except Exception as e:
            logger.error(f"기사 전처리 중 오류: {e}")
            return None
    
    def _create_fallback_article(self, raw_article: Dict[str, Any]) -> Optional[ProcessedArticle]:
        """파싱 실패 시 원본 데이터로 기본 기사 생성"""
        try:
            title = raw_article.get('title', 'No Title').strip()
            content = raw_article.get('content', raw_article.get('description', '')).strip()
            
            if len(content) < 50:
                return None
            
            # 암호화폐 관련성 검사
            crypto_relevance = self._check_crypto_relevance(title + " " + content)
            if not crypto_relevance['is_related']:
                return None
            
            processed_article = ProcessedArticle(
                title=title,
                content=content,
                summary=self._generate_summary('', content),
                url=raw_article.get('url', ''),
                source=raw_article.get('source', 'unknown'),
                published_date=raw_article.get('published_date', datetime.now().isoformat()),
                keywords=raw_article.get('keywords', []),
                sentiment=self._analyze_sentiment(content),
                word_count=len(content.split()),
                reading_time=max(1, round(len(content.split()) / 200)),
                is_crypto_related=crypto_relevance['is_related'],
                confidence_score=crypto_relevance['confidence'],
                raw_data=raw_article
            )
            
            return processed_article
            
        except Exception as e:
            logger.error(f"Fallback 기사 생성 실패: {e}")
            return None
    
    def _check_crypto_relevance(self, text: str) -> Dict[str, Any]:
        """텍스트의 암호화폐 관련성 검사"""
        text_lower = text.lower()
        
        primary_matches = sum(1 for keyword in self.crypto_keywords['primary'] if keyword in text_lower)
        secondary_matches = sum(1 for keyword in self.crypto_keywords['secondary'] if keyword in text_lower)
        
        # 점수 계산 (primary 키워드는 가중치 2배)
        total_score = (primary_matches * 2) + secondary_matches
        max_possible = len(self.crypto_keywords['primary']) * 2 + len(self.crypto_keywords['secondary'])
        
        confidence = min(total_score / max_possible, 1.0) if max_possible > 0 else 0.0
        
        # 최소 1개의 primary 키워드 또는 2개 이상의 secondary 키워드 필요
        is_related = primary_matches >= 1 or secondary_matches >= 2
        
        return {
            'is_related': is_related,
            'confidence': confidence,
            'primary_matches': primary_matches,
            'secondary_matches': secondary_matches
        }
    
    def _analyze_sentiment(self, text: str) -> str:
        """간단한 감정 분석 (키워드 기반)"""
        text_lower = text.lower()
        
        positive_words = [
            'bullish', 'surge', 'pump', 'gain', 'rise', 'up', 'high', 'bull', 'rally',
            'positive', 'growth', 'increase', 'profit', 'win', 'success', 'strong'
        ]
        
        negative_words = [
            'bearish', 'crash', 'dump', 'loss', 'fall', 'down', 'low', 'bear', 'decline',
            'negative', 'decrease', 'drop', 'lose', 'fail', 'weak', 'collapse'
        ]
        
        positive_count = sum(1 for word in positive_words if word in text_lower)
        negative_count = sum(1 for word in negative_words if word in text_lower)
        
        if positive_count > negative_count:
            return 'positive'
        elif negative_count > positive_count:
            return 'negative'
        else:
            return 'neutral'
    
    def _process_keywords(self, article_keywords: List[str], text: str) -> List[str]:
        """키워드 처리 및 정리"""
        keywords = []
        
        # Newspaper3k에서 추출한 키워드
        if article_keywords:
            keywords.extend([kw.lower().strip() for kw in article_keywords[:10]])
        
        # 암호화폐 관련 키워드 추가
        text_lower = text.lower()
        for keyword in self.crypto_keywords['primary'] + self.crypto_keywords['secondary']:
            if keyword in text_lower and keyword not in keywords:
                keywords.append(keyword)
        
        # 중복 제거 및 정리
        unique_keywords = []
        for keyword in keywords:
            if keyword and len(keyword) > 2 and keyword not in unique_keywords:
                unique_keywords.append(keyword)
        
        return unique_keywords[:15]  # 최대 15개
    
    def _generate_summary(self, article_summary: str, content: str) -> str:
        """요약 생성 - Google Gemini를 사용한 한국어 요약"""
        try:
            # Google Gemini API를 사용한 요약 생성
            import google.generativeai as genai
            import os
            
            api_key = os.getenv('GEMINI_API_KEY')
            if api_key:
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel('gemini-pro')
                
                # 내용이 너무 길면 앞부분만 사용
                content_to_summarize = content[:2000] if len(content) > 2000 else content
                
                prompt = f"""당신은 암호화폐 뉴스 전문가입니다. 
주어진 뉴스 기사를 한국어로 간결하게 요약해주세요. 
요약은 2-3문장으로 작성하고, 핵심 내용만 포함해주세요.

뉴스 기사:
{content_to_summarize}

한국어 요약:"""
                
                response = model.generate_content(
                    prompt,
                    generation_config=genai.types.GenerationConfig(
                        max_output_tokens=150,
                        temperature=0.3
                    )
                )
                
                summary = response.text.strip()
                if summary and len(summary) > 20:
                    return summary[:300]  # 최대 300자
                    
        except Exception as e:
            logger.warning(f"Gemini 요약 생성 실패: {e}")
        
        # Fallback: 기존 로직 사용
        if article_summary and len(article_summary.strip()) > 50:
            return article_summary.strip()[:300]  # 최대 300자
        
        # 간단한 요약: 첫 2-3 문장 사용
        sentences = re.split(r'[.!?]+', content)
        summary_sentences = []
        
        for sentence in sentences[:3]:
            sentence = sentence.strip()
            if len(sentence) > 20:  # 너무 짧은 문장 제외
                summary_sentences.append(sentence)
                if len(' '.join(summary_sentences)) > 200:
                    break
        
        return '. '.join(summary_sentences)[:300] if summary_sentences else content[:150]
    
    def _extract_source(self, url: str, raw_source: Optional[str]) -> str:
        """소스 추출"""
        if raw_source:
            return raw_source.strip()
        
        try:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            
            # 일반적인 도메인에서 소스명 추출
            if domain.startswith('www.'):
                domain = domain[4:]
            
            source_mapping = {
                'coindesk.com': 'CoinDesk',
                'cointelegraph.com': 'Cointelegraph',
                'decrypt.co': 'Decrypt',
                'bitcoinmagazine.com': 'Bitcoin Magazine',
                'coinbase.com': 'Coinbase',
                'binance.com': 'Binance'
            }
            
            return source_mapping.get(domain, domain)
            
        except Exception:
            return 'unknown'
    
    def _process_publish_date(self, article_date, raw_date: Optional[str]) -> str:
        """발행일 처리"""
        if article_date:
            try:
                return article_date.isoformat()
            except AttributeError:
                return str(article_date)
        
        if raw_date:
            return raw_date
        
        return datetime.now().isoformat()
    
    def get_processing_stats(self, processed_articles: List[ProcessedArticle]) -> Dict[str, Any]:
        """전처리 통계 정보"""
        if not processed_articles:
            return {}
        
        total_articles = len(processed_articles)
        total_words = sum(article.word_count for article in processed_articles)
        sentiments = [article.sentiment for article in processed_articles]
        
        return {
            'total_articles': total_articles,
            'total_words': total_words,
            'average_words_per_article': round(total_words / total_articles),
            'sentiment_distribution': {
                'positive': sentiments.count('positive'),
                'negative': sentiments.count('negative'),
                'neutral': sentiments.count('neutral')
            },
            'average_confidence': round(sum(article.confidence_score for article in processed_articles) / total_articles, 3),
            'sources': list(set(article.source for article in processed_articles)),
            'average_reading_time': round(sum(article.reading_time for article in processed_articles) / total_articles, 1)
        }

if __name__ == "__main__":
    # 테스트 코드
    logging.basicConfig(level=logging.INFO)
    
    preprocessor = NewspaperPreprocessor(max_workers=2)
    
    # 테스트용 기사 데이터
    test_articles = [
        {
            'title': 'Bitcoin Surges to New All-Time High',
            'url': 'https://example.com/bitcoin-news',
            'content': 'Bitcoin has reached a new all-time high today...',
            'source': 'CryptoNews',
            'published_date': '2025-01-20T10:00:00'
        }
    ]
    
    try:
        results = preprocessor.process_articles(test_articles)
        print(f"✅ 전처리 완료: {len(results)}개 기사")
        
        if results:
            stats = preprocessor.get_processing_stats(results)
            print(f"📊 통계: {stats}")
    except Exception as e:
        print(f"❌ 오류: {e}")