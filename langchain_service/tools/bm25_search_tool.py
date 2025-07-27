"""
BM25 검색 엔진 Tool
키워드 기반 sparse retrieval을 위한 BM25 알고리즘 구현
"""

import logging
import pickle
import os
from typing import List, Dict, Any, Optional, Type
from pathlib import Path
import re
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from rank_bm25 import BM25Okapi
from sklearn.feature_extraction.text import TfidfVectorizer
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
import json

logger = logging.getLogger(__name__)

# NLTK 데이터 다운로드 (필요시)
try:
    nltk.data.find('tokenizers/punkt')
    nltk.data.find('corpora/stopwords')
except LookupError:
    try:
        nltk.download('punkt', quiet=True)
        nltk.download('stopwords', quiet=True)
    except:
        logger.warning("NLTK 데이터 다운로드 실패 - 기본 토크나이징 사용")

class BM25Input(BaseModel):
    """BM25 검색 입력 모델"""
    query: str = Field(description="검색 질문 또는 키워드")
    limit: int = Field(default=10, description="반환할 결과 수")

class BM25SearchEngine:
    """BM25 검색 엔진 클래스"""
    
    def __init__(self, cache_dir: str = "bm25_cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        
        self.bm25 = None
        self.documents = []
        self.doc_metadata = []
        self.is_initialized = False
        
        # 한국어 불용어 추가
        self.korean_stopwords = {
            '이', '그', '저', '것', '수', '등', '들', '를', '을', '가', '이', 
            '에', '의', '로', '으로', '에서', '와', '과', '한', '하다', '있다',
            '되다', '하는', '있는', '되는', '같은', '다른', '새로운', '많은'
        }
        
        try:
            english_stopwords = set(stopwords.words('english'))
            self.stopwords = english_stopwords.union(self.korean_stopwords)
        except:
            self.stopwords = self.korean_stopwords
            logger.warning("영어 불용어 로딩 실패 - 한국어 불용어만 사용")
    
    def preprocess_text(self, text: str) -> List[str]:
        """텍스트 전처리 및 토크나이징"""
        if not text:
            return []
        
        # 소문자 변환 및 특수문자 제거
        text = re.sub(r'[^\w\s]', ' ', text.lower())
        text = re.sub(r'\s+', ' ', text).strip()
        
        # 토크나이징
        try:
            tokens = word_tokenize(text)
        except:
            # NLTK 실패시 간단한 공백 분할
            tokens = text.split()
        
        # 불용어 제거 및 길이 필터링
        tokens = [
            token for token in tokens 
            if token not in self.stopwords and len(token) > 1
        ]
        
        return tokens
    
    def build_index(self, documents: List[Dict[str, Any]]) -> bool:
        """BM25 인덱스 구축"""
        try:
            logger.info(f"🔨 BM25 인덱스 구축 시작: {len(documents)}개 문서")
            
            self.documents = []
            self.doc_metadata = []
            
            # 문서 전처리
            for doc in documents:
                # 제목, 내용, 요약을 결합하여 검색 대상 텍스트 생성
                search_text = ""
                if doc.get('title'):
                    search_text += doc['title'] + " "
                if doc.get('content'):
                    search_text += doc['content'] + " "
                if doc.get('summary'):
                    search_text += doc['summary'] + " "
                
                # 토크나이징
                tokenized = self.preprocess_text(search_text)
                if tokenized:  # 빈 문서 제외
                    self.documents.append(tokenized)
                    self.doc_metadata.append(doc)
            
            if not self.documents:
                logger.error("전처리된 문서가 없습니다")
                return False
            
            # BM25 인덱스 생성
            self.bm25 = BM25Okapi(self.documents)
            self.is_initialized = True
            
            # 캐시 저장
            self._save_index()
            
            logger.info(f"✅ BM25 인덱스 구축 완료: {len(self.documents)}개 문서")
            return True
            
        except Exception as e:
            logger.error(f"BM25 인덱스 구축 실패: {e}")
            return False
    
    def search(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """BM25 검색 수행"""
        if not self.is_initialized:
            logger.error("BM25 인덱스가 초기화되지 않았습니다")
            return []
        
        try:
            # 쿼리 전처리
            query_tokens = self.preprocess_text(query)
            if not query_tokens:
                return []
            
            # BM25 점수 계산
            scores = self.bm25.get_scores(query_tokens)
            
            # 점수와 문서 매칭
            scored_docs = []
            for i, score in enumerate(scores):
                if score > 0:  # 관련성이 있는 문서만
                    doc_data = self.doc_metadata[i].copy()
                    doc_data['bm25_score'] = float(score)
                    doc_data['search_type'] = 'bm25'
                    scored_docs.append(doc_data)
            
            # 점수순 정렬 및 상위 N개 반환
            scored_docs.sort(key=lambda x: x['bm25_score'], reverse=True)
            return scored_docs[:limit]
            
        except Exception as e:
            logger.error(f"BM25 검색 실패: {e}")
            return []
    
    def _save_index(self):
        """인덱스 캐시 저장"""
        try:
            cache_file = self.cache_dir / "bm25_index.pkl"
            metadata_file = self.cache_dir / "bm25_metadata.json"
            
            # BM25 객체 저장
            with open(cache_file, 'wb') as f:
                pickle.dump({
                    'bm25': self.bm25,
                    'documents': self.documents
                }, f)
            
            # 메타데이터 저장
            with open(metadata_file, 'w', encoding='utf-8') as f:
                json.dump(self.doc_metadata, f, ensure_ascii=False, indent=2)
                
            logger.info("BM25 인덱스 캐시 저장 완료")
            
        except Exception as e:
            logger.error(f"BM25 인덱스 캐시 저장 실패: {e}")
    
    def load_index(self) -> bool:
        """캐시된 인덱스 로딩"""
        try:
            cache_file = self.cache_dir / "bm25_index.pkl"
            metadata_file = self.cache_dir / "bm25_metadata.json"
            
            if not cache_file.exists() or not metadata_file.exists():
                return False
            
            # BM25 객체 로딩
            with open(cache_file, 'rb') as f:
                cached_data = pickle.load(f)
                self.bm25 = cached_data['bm25']
                self.documents = cached_data['documents']
            
            # 메타데이터 로딩
            with open(metadata_file, 'r', encoding='utf-8') as f:
                self.doc_metadata = json.load(f)
            
            self.is_initialized = True
            logger.info(f"BM25 인덱스 캐시 로딩 완료: {len(self.documents)}개 문서")
            return True
            
        except Exception as e:
            logger.error(f"BM25 인덱스 캐시 로딩 실패: {e}")
            return False

class BM25SearchTool(BaseTool):
    """BM25 키워드 검색 도구"""
    
    name: str = "bm25_search"
    description: str = """
    BM25 알고리즘을 사용한 키워드 기반 뉴스 검색을 수행합니다.
    
    벡터 검색과 달리 정확한 키워드 매칭과 용어 빈도를 기반으로 검색합니다.
    특히 고유명사, 브랜드명, 기술 용어 검색에 효과적입니다.
    
    입력: 검색 키워드나 질문
    출력: BM25 점수 기반 관련 뉴스 목록
    """
    args_schema: Type[BaseModel] = BM25Input
    
    def __init__(self, pgvector_service=None, **kwargs):
        super().__init__(**kwargs)
        # 초기화 후 속성 설정
        self._bm25_engine = BM25SearchEngine()
        self._pgvector_service = pgvector_service
        self._initialize_index()
    
    @property
    def bm25_engine(self):
        return self._bm25_engine
    
    @property  
    def pgvector_service(self):
        return self._pgvector_service
    
    def _initialize_index(self):
        """BM25 인덱스 초기화"""
        try:
            # 캐시된 인덱스 로딩 시도
            if self._bm25_engine.load_index():
                logger.info("BM25 캐시된 인덱스 사용")
                return
            
            # 캐시가 없으면 새로 구축
            if self._pgvector_service:
                # 데이터베이스에서 모든 뉴스 가져오기
                documents = self._fetch_all_documents()
                if documents:
                    self._bm25_engine.build_index(documents)
                else:
                    logger.warning("BM25 인덱스 구축용 문서가 없습니다")
            else:
                logger.warning("PgVector 서비스가 없어 BM25 인덱스를 구축할 수 없습니다")
                
        except Exception as e:
            logger.error(f"BM25 인덱스 초기화 실패: {e}")
    
    def _fetch_all_documents(self) -> List[Dict[str, Any]]:
        """데이터베이스에서 모든 문서 가져오기"""
        try:
            if not self._pgvector_service:
                return []
            
            # pgvector_service에서 모든 문서 조회
            conn = self._pgvector_service.get_connection()
            with conn.cursor() as cur:
                # 새로운 구조: crypto_news_raw에서 본문, crypto_news에서 요약 조회
                try:
                    cur.execute("""
                        SELECT cn.id, cn.title, cnr.content, cn.summary, cn.url, cn.source, 
                               cn.published_date, cn.keywords, cn.sentiment
                        FROM crypto_news cn
                        JOIN crypto_news_raw cnr ON cn.raw_id = cnr.id
                        ORDER BY cn.published_date DESC
                    """)
                except Exception as e:
                    logger.warning(f"조인 실패, crypto_news_raw만 사용: {e}")
                    # 백업: crypto_news_raw만 있는 경우
                    cur.execute("""
                        SELECT id, title, content, 
                               CASE WHEN LENGTH(content) > 300 
                                    THEN LEFT(content, 300) || '...' 
                                    ELSE content 
                               END as summary,
                               url, source, published_date, keywords, sentiment
                        FROM crypto_news_raw
                        ORDER BY published_date DESC
                    """)
                
                results = cur.fetchall()
                
                documents = []
                for row in results:
                    doc = {
                        'id': row[0],
                        'title': row[1] or '',
                        'content': row[2] or '',
                        'summary': row[3] or '',
                        'url': row[4] or '',
                        'source': row[5] or '',
                        'published_date': str(row[6]) if row[6] else '',
                        'keywords': row[7] or [],
                        'sentiment': row[8] or 'neutral'
                    }
                    documents.append(doc)
                
                logger.info(f"BM25용 문서 {len(documents)}개 로딩 완료")
                return documents
                
        except Exception as e:
            logger.error(f"문서 로딩 실패: {e}")
            return []
    
    def _run(self, query: str, limit: int = 10) -> str:
        """BM25 검색 실행"""
        try:
            logger.info(f"🔍 BM25 검색 시작: {query}")
            
            if not self._bm25_engine.is_initialized:
                return "❌ BM25 검색 엔진이 초기화되지 않았습니다. 인덱스를 먼저 구축해주세요."
            
            # BM25 검색 수행
            results = self._bm25_engine.search(query, limit)
            
            if not results:
                return f"🔍 '{query}'에 대한 BM25 검색 결과가 없습니다."
            
            # 결과 포맷팅
            formatted_results = f"🔍 **BM25 키워드 검색 결과** ('{query}')\n\n"
            formatted_results += f"📊 **검색된 뉴스**: {len(results)}개\n"
            formatted_results += f"🎯 **검색 방식**: 키워드 빈도 기반 (BM25)\n\n"
            
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                bm25_score = result.get('bm25_score', 0)
                source = result.get('source', '알 수 없음')
                published_date = result.get('published_date', '')
                url = result.get('url', '#')
                
                formatted_results += f"{i}. **{title}** (BM25: {bm25_score:.3f})\n"
                formatted_results += f"   📰 출처: {source}\n"
                if published_date:
                    formatted_results += f"   📅 날짜: {published_date[:10]}\n"
                formatted_results += f"   🔗 링크: {url}\n\n"
            
            logger.info(f"✅ BM25 검색 완료: {len(results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"BM25 검색 오류: {e}")
            return f"❌ BM25 검색 중 오류 발생: {str(e)}"
    
    def rebuild_index(self) -> str:
        """BM25 인덱스 재구축"""
        try:
            logger.info("🔨 BM25 인덱스 재구축 시작")
            
            documents = self._fetch_all_documents()
            if not documents:
                return "❌ 인덱스 구축용 문서가 없습니다."
            
            success = self._bm25_engine.build_index(documents)
            if success:
                return f"✅ BM25 인덱스 재구축 완료: {len(documents)}개 문서"
            else:
                return "❌ BM25 인덱스 재구축 실패"
                
        except Exception as e:
            logger.error(f"BM25 인덱스 재구축 오류: {e}")
            return f"❌ 인덱스 재구축 중 오류 발생: {str(e)}"