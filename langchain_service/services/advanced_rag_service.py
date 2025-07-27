"""
Advanced RAG Service
통합 검색 및 고급 RAG 기능을 제공하는 서비스
"""

import logging
import os
import sys
from typing import Dict, List, Any, Optional
from pathlib import Path

# 현재 디렉토리를 Python 경로에 추가
current_dir = Path(__file__).parent.parent
sys.path.append(str(current_dir))

# 고급 RAG 도구들 import
from tools.hyde_generator_tool import HyDEGeneratorTool, HyDESearchTool
from tools.bm25_search_tool import BM25SearchTool
from tools.rrf_combiner_tool import RRFCombinerTool, HybridSearchTool
from tools.news_summarizer_tool import NewsSummarizerTool, QuickSummaryTool
from services.pgvector_service import PgVectorService

logger = logging.getLogger(__name__)

class AdvancedRAGService:
    """고급 RAG 기능을 제공하는 통합 서비스"""
    
    def __init__(self):
        """서비스 초기화"""
        self.pgvector_service = None
        self.hyde_generator = None
        self.hyde_search = None
        self.bm25_search = None
        self.rrf_combiner = None
        self.hybrid_search = None
        self.news_summarizer = None
        self.quick_summary = None
        
        self.is_initialized = False
        
        # 초기화 실행
        self.initialize()
    
    def initialize(self) -> bool:
        """모든 RAG 도구들 초기화"""
        try:
            logger.info("🚀 Advanced RAG Service 초기화 시작...")
            
            # 1. PgVector 서비스 초기화
            self.pgvector_service = PgVectorService()
            logger.info("✅ PgVector 서비스 초기화 완료")
            
            # 2. HyDE 도구들 초기화
            self.hyde_generator = HyDEGeneratorTool()
            self.hyde_search = HyDESearchTool(pgvector_service=self.pgvector_service)
            logger.info("✅ HyDE 도구들 초기화 완료")
            
            # 3. BM25 검색 도구 초기화
            self.bm25_search = BM25SearchTool(pgvector_service=self.pgvector_service)
            logger.info("✅ BM25 검색 도구 초기화 완료")
            
            # 4. RRF 결합기 초기화
            self.rrf_combiner = RRFCombinerTool(
                pgvector_service=self.pgvector_service,
                bm25_tool=self.bm25_search,
                hyde_tool=self.hyde_search
            )
            logger.info("✅ RRF 결합기 초기화 완료")
            
            # 5. 하이브리드 검색 도구 초기화
            self.hybrid_search = HybridSearchTool(
                pgvector_service=self.pgvector_service,
                bm25_tool=self.bm25_search,
                hyde_tool=self.hyde_search
            )
            logger.info("✅ 하이브리드 검색 도구 초기화 완료")
            
            # 6. 뉴스 요약 도구들 초기화
            self.news_summarizer = NewsSummarizerTool(
                pgvector_service=self.pgvector_service,
                hybrid_search_tool=self.hybrid_search
            )
            self.quick_summary = QuickSummaryTool(
                pgvector_service=self.pgvector_service
            )
            logger.info("✅ 뉴스 요약 도구들 초기화 완료")
            
            self.is_initialized = True
            logger.info("🎉 Advanced RAG Service 초기화 완료!")
            return True
            
        except Exception as e:
            logger.error(f"Advanced RAG Service 초기화 실패: {e}")
            self.is_initialized = False
            return False
    
    def search_with_hyde(self, query: str, num_documents: int = 3) -> str:
        """HyDE 기반 검색"""
        if not self.is_initialized or not self.hyde_search:
            return "❌ HyDE 검색 서비스가 초기화되지 않았습니다."
        
        try:
            return self.hyde_search._run(query, num_documents)
        except Exception as e:
            logger.error(f"HyDE 검색 오류: {e}")
            return f"❌ HyDE 검색 중 오류 발생: {str(e)}"
    
    def search_with_bm25(self, query: str, limit: int = 10) -> str:
        """BM25 키워드 검색"""
        if not self.is_initialized or not self.bm25_search:
            return "❌ BM25 검색 서비스가 초기화되지 않았습니다."
        
        try:
            return self.bm25_search._run(query, limit)
        except Exception as e:
            logger.error(f"BM25 검색 오류: {e}")
            return f"❌ BM25 검색 중 오류 발생: {str(e)}"
    
    def search_hybrid(self, query: str, k: int = 60, limit: int = 10) -> str:
        """하이브리드 통합 검색 (최고 성능)"""
        if not self.is_initialized or not self.hybrid_search:
            return "❌ 하이브리드 검색 서비스가 초기화되지 않았습니다."
        
        try:
            return self.hybrid_search._run(query, k, limit)
        except Exception as e:
            logger.error(f"하이브리드 검색 오류: {e}")
            return f"❌ 하이브리드 검색 중 오류 발생: {str(e)}"
    
    def summarize_news(self, query: str, max_articles: int = 10, summary_type: str = "comprehensive") -> str:
        """Map-Reduce 기반 뉴스 요약"""
        if not self.is_initialized or not self.news_summarizer:
            return "❌ 뉴스 요약 서비스가 초기화되지 않았습니다."
        
        try:
            return self.news_summarizer._run(query, max_articles, summary_type)
        except Exception as e:
            logger.error(f"뉴스 요약 오류: {e}")
            return f"❌ 뉴스 요약 중 오류 발생: {str(e)}"
    
    def quick_summarize(self, query: str, max_articles: int = 5) -> str:
        """빠른 뉴스 요약"""
        if not self.is_initialized or not self.quick_summary:
            return "❌ 빠른 요약 서비스가 초기화되지 않았습니다."
        
        try:
            return self.quick_summary._run(query, max_articles)
        except Exception as e:
            logger.error(f"빠른 요약 오류: {e}")
            return f"❌ 빠른 요약 중 오류 발생: {str(e)}"
    
    def generate_hypothetical_documents(self, query: str, num_documents: int = 3) -> Dict[str, Any]:
        """가상 문서 생성 (HyDE)"""
        if not self.is_initialized or not self.hyde_generator:
            return {"error": "HyDE 생성기가 초기화되지 않았습니다."}
        
        try:
            return self.hyde_generator._run(query, num_documents)
        except Exception as e:
            logger.error(f"가상 문서 생성 오류: {e}")
            return {"error": str(e)}
    
    def rebuild_bm25_index(self) -> str:
        """BM25 인덱스 재구축"""
        if not self.is_initialized or not self.bm25_search:
            return "❌ BM25 검색 서비스가 초기화되지 않았습니다."
        
        try:
            return self.bm25_search.rebuild_index()
        except Exception as e:
            logger.error(f"BM25 인덱스 재구축 오류: {e}")
            return f"❌ BM25 인덱스 재구축 중 오류 발생: {str(e)}"
    
    def get_service_status(self) -> Dict[str, Any]:
        """서비스 상태 확인"""
        return {
            "is_initialized": self.is_initialized,
            "pgvector_service": self.pgvector_service is not None,
            "hyde_generator": self.hyde_generator is not None,
            "hyde_search": self.hyde_search is not None,
            "bm25_search": self.bm25_search is not None,
            "rrf_combiner": self.rrf_combiner is not None,
            "hybrid_search": self.hybrid_search is not None,
            "news_summarizer": self.news_summarizer is not None,
            "quick_summary": self.quick_summary is not None,
            "bm25_initialized": getattr(self.bm25_search, 'bm25_engine', {}).get('is_initialized', False) if self.bm25_search else False
        }
    
    def search_comparison(self, query: str, limit: int = 5) -> str:
        """각 검색 방법 비교 결과 제공"""
        if not self.is_initialized:
            return "❌ 서비스가 초기화되지 않았습니다."
        
        try:
            logger.info(f"🔍 검색 방법 비교 시작: {query}")
            
            results = []
            
            # 1. Dense 벡터 검색
            if self.pgvector_service:
                dense_results = self.pgvector_service.search_similar_articles(query, limit=limit)
                results.append(("Dense (벡터)", dense_results))
            
            # 2. BM25 검색  
            if self.bm25_search and self.bm25_search.bm25_engine.is_initialized:
                bm25_results = self.bm25_search.bm25_engine.search(query, limit=limit)
                results.append(("BM25 (키워드)", bm25_results))
            
            # 3. 하이브리드 검색 (상위 3개만)
            if self.hybrid_search:
                # 간단한 비교를 위해 직접 RRF 수행
                try:
                    search_results = self.rrf_combiner._collect_search_results(query)
                    hybrid_results = self.rrf_combiner._apply_rrf(search_results)[:limit]
                    results.append(("Hybrid (RRF)", hybrid_results))
                except:
                    results.append(("Hybrid (RRF)", []))
            
            # 결과 포맷팅
            comparison = f"🔍 **검색 방법별 결과 비교** ('{query}')\n\n"
            
            for search_type, search_results in results:
                comparison += f"## {search_type}\n"
                if search_results:
                    for i, result in enumerate(search_results[:3], 1):
                        title = result.get('title', '제목 없음')[:50]
                        
                        # 점수 표시
                        if 'similarity' in result:
                            score = f"유사도: {result['similarity']:.3f}"
                        elif 'bm25_score' in result:
                            score = f"BM25: {result['bm25_score']:.3f}"
                        elif 'rrf_score' in result:
                            score = f"RRF: {result['rrf_score']:.4f}"
                        else:
                            score = "점수 없음"
                        
                        comparison += f"{i}. {title}... ({score})\n"
                else:
                    comparison += "결과 없음\n"
                comparison += "\n"
            
            logger.info("✅ 검색 방법 비교 완료")
            return comparison
            
        except Exception as e:
            logger.error(f"검색 비교 오류: {e}")
            return f"❌ 검색 비교 중 오류 발생: {str(e)}"

# 전역 서비스 인스턴스
_advanced_rag_service = None

def get_advanced_rag_service() -> AdvancedRAGService:
    """Advanced RAG Service 싱글톤 인스턴스 반환"""
    global _advanced_rag_service
    
    if _advanced_rag_service is None:
        _advanced_rag_service = AdvancedRAGService()
    
    return _advanced_rag_service

def initialize_advanced_rag() -> bool:
    """Advanced RAG 서비스 초기화"""
    service = get_advanced_rag_service()
    return service.is_initialized