"""
레거시 뉴스 전처리기 (호환성 유지)
새로운 newspaper_preprocessor.py를 사용하는 것을 권장하지만
기존 코드와의 호환성을 위해 유지
"""

import re
import logging
import sys
import os
from typing import List, Dict, Any, Optional
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import google.generativeai as genai
from dataclasses import dataclass

# 새로운 전처리기 import
from .newspaper_preprocessor import NewspaperPreprocessor, ProcessedArticle

# Windows 콘솔 UTF-8 설정
if sys.platform == "win32":
    os.environ['PYTHONIOENCODING'] = 'utf-8'

@dataclass
class NewsArticle:
    """레거시 뉴스 기사 데이터 클래스 (호환성 유지)"""
    title: str
    content: str
    url: str
    published_date: datetime
    source: str
    summary: str = ""
    keywords: List[str] = None
    sentiment: str = ""

class NewsPreprocessor:
    """
    레거시 뉴스 전처리기 (호환성 유지)
    
    ⚠️ DEPRECATED: 새로운 NewspaperPreprocessor 사용을 권장합니다.
    """
    
    def __init__(self, gemini_api_key: str = None):
        """뉴스 전처리기 초기화 (레거시)"""
        self.logger = logging.getLogger(__name__)
        self.logger.warning("⚠️ NewsPreprocessor는 deprecated입니다. NewspaperPreprocessor 사용을 권장합니다.")
        
        self.gemini_api_key = gemini_api_key or os.getenv('GEMINI_API_KEY')
        
        # 새로운 전처리기 초기화 (내부적으로 사용)
        try:
            self.modern_preprocessor = NewspaperPreprocessor(max_workers=2)
            self.logger.info("내부적으로 새로운 전처리기를 사용합니다")
        except Exception as e:
            self.logger.error(f"새로운 전처리기 초기화 실패: {e}")
            self.modern_preprocessor = None
        
        # Google Gemini 클라이언트 설정 (요약용)
        if self.gemini_api_key:
            try:
                genai.configure(api_key=self.gemini_api_key)
                self.gemini_model = genai.GenerativeModel('gemini-pro')
                self.logger.info("Google Gemini API 키 설정 완료")
            except Exception as e:
                self.logger.warning(f"Google Gemini API 키 설정 실패: {e}")
                self.gemini_model = None
        else:
            self.logger.warning("Gemini API key not found. Using basic summarization.")
            self.gemini_model = None
        
        # 암호화폐 관련 키워드
        self.crypto_keywords = [
            'bitcoin', 'btc', 'ethereum', 'eth', 'cryptocurrency', 'crypto',
            'blockchain', 'altcoin', 'defi', 'nft', 'web3', 'metaverse',
            'coinbase', 'binance', 'trading', 'digital currency', 'stablecoin'
        ]
    
    def process_articles(self, articles: List[Dict[str, Any]]) -> List[NewsArticle]:
        """
        기사 목록 전처리 (레거시 인터페이스)
        
        Args:
            articles: 원본 기사 목록 (Dict 형태)
            
        Returns:
            List[NewsArticle]: 전처리된 기사 목록 (레거시 형태)
        """
        if self.modern_preprocessor:
            # 새로운 전처리기 사용
            try:
                processed_articles = self.modern_preprocessor.process_articles(articles)
                # ProcessedArticle을 NewsArticle로 변환
                return self._convert_to_legacy_format(processed_articles)
            except Exception as e:
                self.logger.error(f"새로운 전처리기 사용 실패: {e}")
                # fallback to legacy processing
                pass
        
        # 레거시 전처리 로직
        processed_articles = []
        
        for article in articles:
            try:
                processed = self._process_single_article_legacy(article)
                if processed:
                    processed_articles.append(processed)
            except Exception as e:
                self.logger.error(f"기사 전처리 실패: {e}")
                continue
        
        self.logger.info(f"레거시 전처리 완료: {len(processed_articles)}개")
        return processed_articles
    
    def _convert_to_legacy_format(self, processed_articles: List[ProcessedArticle]) -> List[NewsArticle]:
        """ProcessedArticle을 레거시 NewsArticle 형태로 변환"""
        legacy_articles = []
        
        for article in processed_articles:
            try:
                # 발행일 변환
                published_date = datetime.now()
                if article.published_date:
                    try:
                        if isinstance(article.published_date, str):
                            published_date = datetime.fromisoformat(article.published_date.replace('Z', '+00:00'))
                        else:
                            published_date = article.published_date
                    except (ValueError, AttributeError):
                        pass
                
                legacy_article = NewsArticle(
                    title=article.title,
                    content=article.content,
                    url=article.url,
                    published_date=published_date,
                    source=article.source,
                    summary=article.summary,
                    keywords=article.keywords or [],
                    sentiment=article.sentiment
                )
                
                legacy_articles.append(legacy_article)
                
            except Exception as e:
                self.logger.error(f"레거시 형태 변환 실패: {e}")
                continue
        
        return legacy_articles
    
    def _process_single_article_legacy(self, article: Dict[str, Any]) -> Optional[NewsArticle]:
        """단일 기사 전처리 (레거시 로직)"""
        try:
            title = article.get('title', '').strip()
            content = article.get('content', '').strip()
            url = article.get('url', '').strip()
            source = article.get('source', 'unknown')
            
            if not title or not content or len(content) < 50:
                return None
            
            # 암호화폐 관련성 검사
            if not self._is_crypto_related_legacy(title + " " + content):
                self.logger.info(f"Article not crypto-related: {title[:50]}...")
                return None
            
            # 발행일 처리
            published_date = datetime.now()
            if 'published_date' in article:
                try:
                    if isinstance(article['published_date'], str):
                        published_date = datetime.fromisoformat(article['published_date'])
                    else:
                        published_date = article['published_date']
                except (ValueError, AttributeError):
                    pass
            
            # 요약 생성
            summary = self._generate_summary_legacy(content)
            
            # 키워드 추출
            keywords = self._extract_keywords_legacy(title + " " + content)
            
            # 감정 분석
            sentiment = self._analyze_sentiment_legacy(content)
            
            return NewsArticle(
                title=title,
                content=content,
                url=url,
                published_date=published_date,
                source=source,
                summary=summary,
                keywords=keywords,
                sentiment=sentiment
            )
            
        except Exception as e:
            self.logger.error(f"레거시 기사 전처리 실패: {e}")
            return None
    
    def _is_crypto_related_legacy(self, text: str) -> bool:
        """암호화폐 관련성 검사 (레거시)"""
        text_lower = text.lower()
        matches = sum(1 for keyword in self.crypto_keywords if keyword in text_lower)
        return matches >= 1
    
    def _generate_summary_legacy(self, content: str) -> str:
        """요약 생성 (레거시)"""
        if self.gemini_model:
            try:
                # Google Gemini를 사용한 요약
                prompt = f"다음 암호화폐 뉴스를 3문장으로 요약해주세요:\n\n{content[:1000]}"
                response = self.gemini_model.generate_content(
                    prompt,
                    generation_config=genai.types.GenerationConfig(
                        max_output_tokens=150,
                        temperature=0.3
                    )
                )
                return response.text.strip()
            except Exception as e:
                self.logger.warning(f"Gemini 요약 실패: {e}")
        
        # 기본 요약: 첫 2-3 문장
        sentences = re.split(r'[.!?]+', content)
        summary_sentences = []
        
        for sentence in sentences[:3]:
            sentence = sentence.strip()
            if len(sentence) > 20:
                summary_sentences.append(sentence)
                if len(' '.join(summary_sentences)) > 200:
                    break
        
        return '. '.join(summary_sentences)[:300] if summary_sentences else content[:200]
    
    def _extract_keywords_legacy(self, text: str) -> List[str]:
        """키워드 추출 (레거시)"""
        text_lower = text.lower()
        keywords = []
        
        # 암호화폐 키워드 추출
        for keyword in self.crypto_keywords:
            if keyword in text_lower and keyword not in keywords:
                keywords.append(keyword)
        
        # 간단한 명사 추출 (정규표현식 기반)
        word_pattern = re.compile(r'\b[A-Za-z]{4,}\b')
        words = word_pattern.findall(text)
        
        # 빈도수 기반 키워드 선별
        word_freq = {}
        for word in words[:100]:  # 처음 100개 단어만 검사
            word_lower = word.lower()
            if word_lower not in ['this', 'that', 'with', 'have', 'will', 'from', 'they', 'been', 'said']:
                word_freq[word_lower] = word_freq.get(word_lower, 0) + 1
        
        # 빈도수 상위 키워드 추가
        frequent_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)[:5]
        for word, freq in frequent_words:
            if freq > 1 and word not in keywords:
                keywords.append(word)
        
        return keywords[:10]  # 최대 10개
    
    def _analyze_sentiment_legacy(self, text: str) -> str:
        """감정 분석 (레거시)"""
        text_lower = text.lower()
        
        positive_words = [
            'bullish', 'surge', 'pump', 'gain', 'rise', 'up', 'high', 'rally',
            'positive', 'growth', 'increase', 'profit', 'success'
        ]
        
        negative_words = [
            'bearish', 'crash', 'dump', 'loss', 'fall', 'down', 'low', 'decline',
            'negative', 'decrease', 'drop', 'fail', 'collapse'
        ]
        
        positive_count = sum(1 for word in positive_words if word in text_lower)
        negative_count = sum(1 for word in negative_words if word in text_lower)
        
        if positive_count > negative_count:
            return 'positive'
        elif negative_count > positive_count:
            return 'negative'
        else:
            return 'neutral'
    
    def clean_content(self, content: str) -> str:
        """컨텐츠 정리 (레거시 메서드)"""
        if not content:
            return ""
        
        # HTML 태그 제거
        content = re.sub(r'<[^>]*>', '', content)
        
        # 특수 문자 정리
        content = re.sub(r'&[a-zA-Z0-9#]+;', ' ', content)
        
        # 여러 공백을 하나로
        content = re.sub(r'\s+', ' ', content)
        
        # 앞뒤 공백 제거
        return content.strip()

if __name__ == "__main__":
    # 테스트 코드
    logging.basicConfig(level=logging.INFO)
    
    preprocessor = NewsPreprocessor()
    
    # 테스트용 기사 데이터
    test_articles = [
        {
            'title': 'Bitcoin Surges to New All-Time High',
            'content': 'Bitcoin has reached a new all-time high today, crossing the $100,000 mark for the first time in its history. This surge comes amid increased institutional adoption and positive regulatory developments.',
            'url': 'https://example.com/bitcoin-news',
            'source': 'CryptoNews',
            'published_date': '2025-01-20T10:00:00'
        }
    ]
    
    try:
        results = preprocessor.process_articles(test_articles)
        print(f"✅ 레거시 전처리 완료: {len(results)}개 기사")
        
        if results:
            first_article = results[0]
            print(f"제목: {first_article.title}")
            print(f"키워드: {first_article.keywords}")
            print(f"감정: {first_article.sentiment}")
    except Exception as e:
        print(f"❌ 오류: {e}")