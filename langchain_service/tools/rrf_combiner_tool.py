"""
RRF (Reciprocal Rank Fusion) Combiner Tool
여러 검색 시스템의 결과를 효과적으로 결합하는 도구
"""

import logging
from typing import List, Dict, Any, Optional, Tuple, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
import math
from collections import defaultdict

# 가중치 설정 import
try:
    from config.search_weights import get_search_weights, RRF_K, validate_weights
    validate_weights()
    SEARCH_WEIGHTS = get_search_weights()
except ImportError:
    # 기본값 fallback
    SEARCH_WEIGHTS = {'dense': 0.4, 'sparse': 0.3, 'hyde': 0.3}
    RRF_K = 60

logger = logging.getLogger(__name__)

class RRFInput(BaseModel):
    """RRF 입력 모델"""
    query: str = Field(description="검색 질문")
    k: int = Field(default=60, description="RRF 상수 (일반적으로 60)")
    limit: int = Field(default=10, description="최종 반환할 결과 수")

class RRFCombinerTool(BaseTool):
    """RRF 결과 결합 도구"""
    
    name: str = "rrf_combiner"
    description: str = """
    RRF (Reciprocal Rank Fusion) 알고리즘을 사용하여 
    여러 검색 시스템의 결과를 효과적으로 결합합니다.
    
    Dense(벡터) 검색, Sparse(BM25) 검색, HyDE 검색 등의 
    결과를 통합하여 더 정확한 최종 검색 결과를 제공합니다.
    
    입력: 검색 질문
    출력: 통합된 최적 검색 결과
    """
    args_schema: Type[BaseModel] = RRFInput
    
    def __init__(self, 
                 pgvector_service=None, 
                 bm25_tool=None, 
                 hyde_tool=None, 
                 **kwargs):
        super().__init__(**kwargs)
        # private 속성으로 설정하여 Pydantic 필드 검증 회피
        self._pgvector_service = pgvector_service
        self._bm25_tool = bm25_tool
        self._hyde_tool = hyde_tool
    
    @property
    def pgvector_service(self):
        return self._pgvector_service
    
    @property
    def bm25_tool(self):
        return self._bm25_tool
    
    @property  
    def hyde_tool(self):
        return self._hyde_tool
    
    def _run(self, query: str, k: int = 60, limit: int = 10) -> str:
        """RRF 결합 검색 실행"""
        try:
            logger.info(f"🔄 RRF 통합 검색 시작: {query}")
            
            # 1. 각 검색 시스템에서 결과 수집
            search_results = self._collect_search_results(query)
            
            if not search_results:
                return f"❌ '{query}'에 대한 통합 검색 결과가 없습니다."
            
            # 2. RRF 알고리즘으로 결과 결합
            combined_results = self._apply_rrf(search_results, k)
            
            # 3. 상위 N개 결과 선택
            top_results = combined_results[:limit]
            
            # 4. 결과 포맷팅
            return self._format_results(query, top_results, search_results)
            
        except Exception as e:
            logger.error(f"RRF 통합 검색 오류: {e}")
            return f"❌ RRF 통합 검색 중 오류 발생: {str(e)}"
    
    def _collect_search_results(self, query: str) -> Dict[str, List[Dict]]:
        """각 검색 시스템에서 결과 수집"""
        results = {}
        
        # 1. Dense 벡터 검색 (pgvector)
        if self.pgvector_service:
            try:
                dense_results = self.pgvector_service.search_similar_articles(
                    query, limit=20, similarity_threshold=0.1
                )
                results['dense'] = dense_results
                logger.info(f"Dense 검색 결과: {len(dense_results)}개")
            except Exception as e:
                logger.error(f"Dense 검색 실패: {e}")
                results['dense'] = []
        
        # 2. BM25 키워드 검색 (sparse)
        if self.bm25_tool:
            try:
                sparse_results = self.bm25_tool.bm25_engine.search(query, limit=20)
                results['sparse'] = sparse_results
                logger.info(f"Sparse 검색 결과: {len(sparse_results)}개")
            except Exception as e:
                logger.error(f"Sparse 검색 실패: {e}")
                results['sparse'] = []
        
        # 3. HyDE 가상 문서 검색
        if self.hyde_tool:
            try:
                # HyDE로 가상 문서 생성
                hyde_result = self.hyde_tool.hyde_generator._run(query, num_documents=2)
                
                if 'embeddings' in hyde_result and self.pgvector_service:
                    hyde_results = []
                    for embedding in hyde_result['embeddings']:
                        search_result = self.pgvector_service.search_by_embedding(
                            embedding, limit=10, similarity_threshold=0.1
                        )
                        hyde_results.extend(search_result)
                    
                    # 중복 제거
                    unique_hyde = self._deduplicate_by_url(hyde_results)
                    results['hyde'] = unique_hyde
                    logger.info(f"HyDE 검색 결과: {len(unique_hyde)}개")
                else:
                    results['hyde'] = []
            except Exception as e:
                logger.error(f"HyDE 검색 실패: {e}")
                results['hyde'] = []
        
        return results
    
    def _apply_rrf(self, search_results: Dict[str, List[Dict]], k: int = None) -> List[Dict]:
        """RRF 알고리즘 적용"""
        try:
            # k 값 설정 (기본값 사용)
            if k is None:
                k = RRF_K
                
            # 문서별 RRF 점수 계산
            rrf_scores = defaultdict(float)
            doc_data = {}  # URL을 키로 하는 문서 메타데이터
            
            for search_type, results in search_results.items():
                logger.info(f"{search_type} 검색 결과 RRF 처리: {len(results)}개")
                
                for rank, doc in enumerate(results, 1):
                    url = doc.get('url', '')
                    if not url:
                        continue
                    
                    # RRF 점수 = 가중치 * (1 / (k + rank))
                    base_rrf_score = 1.0 / (k + rank)
                    weight = SEARCH_WEIGHTS.get(search_type, 1.0)
                    weighted_rrf_score = weight * base_rrf_score
                    rrf_scores[url] += weighted_rrf_score
                    
                    # 문서 메타데이터 저장 (처음 등장하는 경우)
                    if url not in doc_data:
                        doc_data[url] = doc.copy()
                        doc_data[url]['search_sources'] = []
                        doc_data[url]['individual_scores'] = {}
                    
                    # 검색 출처 및 개별 점수 기록
                    doc_data[url]['search_sources'].append(search_type)
                    
                    if search_type == 'dense':
                        doc_data[url]['individual_scores']['similarity'] = doc.get('similarity', 0)
                    elif search_type == 'sparse':
                        doc_data[url]['individual_scores']['bm25_score'] = doc.get('bm25_score', 0)
                    elif search_type == 'hyde':
                        doc_data[url]['individual_scores']['hyde_similarity'] = doc.get('similarity', 0)
            
            # RRF 점수 기준으로 정렬
            sorted_docs = []
            for url, rrf_score in sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True):
                doc = doc_data[url]
                doc['rrf_score'] = rrf_score
                doc['num_sources'] = len(doc['search_sources'])
                sorted_docs.append(doc)
            
            logger.info(f"RRF 결합 완료: {len(sorted_docs)}개 문서")
            return sorted_docs
            
        except Exception as e:
            logger.error(f"RRF 알고리즘 적용 실패: {e}")
            return []
    
    def _deduplicate_by_url(self, results: List[Dict]) -> List[Dict]:
        """URL 기준으로 중복 제거"""
        seen_urls = set()
        unique_results = []
        
        for result in results:
            url = result.get('url', '')
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique_results.append(result)
        
        return unique_results
    
    def _format_results(self, query: str, results: List[Dict], search_results: Dict) -> str:
        """결과 포맷팅"""
        try:
            # 통계 정보
            total_sources = len([src for src in search_results.keys() if search_results[src]])
            total_candidates = sum(len(results) for results in search_results.values())
            
            formatted = f"🔄 **RRF 통합 검색 결과** ('{query}')\n\n"
            formatted += f"📊 **검색 통계**:\n"
            formatted += f"• 활용된 검색 엔진: {total_sources}개\n"
            formatted += f"• 총 후보 문서: {total_candidates}개\n"
            formatted += f"• RRF 통합 결과: {len(results)}개\n"
            formatted += f"• 가중치: Dense({SEARCH_WEIGHTS.get('dense', 0.4):.1f}) + Sparse({SEARCH_WEIGHTS.get('sparse', 0.3):.1f}) + HyDE({SEARCH_WEIGHTS.get('hyde', 0.3):.1f})\n\n"
            
            # 검색 엔진별 결과 수
            for search_type, type_results in search_results.items():
                if type_results:
                    type_name = {
                        'dense': 'Dense(벡터)',
                        'sparse': 'Sparse(BM25)', 
                        'hyde': 'HyDE(가상문서)'
                    }.get(search_type, search_type)
                    formatted += f"• {type_name}: {len(type_results)}개\n"
            
            formatted += "\n📋 **통합 검색 결과**:\n\n"
            
            # 상위 결과 표시
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                rrf_score = result.get('rrf_score', 0)
                num_sources = result.get('num_sources', 0)
                sources = result.get('search_sources', [])
                source = result.get('source', '알 수 없음')
                url = result.get('url', '#')
                
                formatted += f"{i}. **{title}** (RRF: {rrf_score:.4f})\n"
                formatted += f"   📰 출처: {source}\n"
                formatted += f"   🎯 검색엔진: {num_sources}개 ({', '.join(sources)})\n"
                
                # 개별 점수 표시
                individual_scores = result.get('individual_scores', {})
                score_parts = []
                if 'similarity' in individual_scores:
                    score_parts.append(f"Dense: {individual_scores['similarity']:.3f}")
                if 'bm25_score' in individual_scores:
                    score_parts.append(f"BM25: {individual_scores['bm25_score']:.3f}")
                if 'hyde_similarity' in individual_scores:
                    score_parts.append(f"HyDE: {individual_scores['hyde_similarity']:.3f}")
                
                if score_parts:
                    formatted += f"   📈 개별점수: {' | '.join(score_parts)}\n"
                
                formatted += f"   🔗 링크: {url}\n\n"
            
            return formatted
            
        except Exception as e:
            logger.error(f"결과 포맷팅 실패: {e}")
            return f"❌ 결과 포맷팅 중 오류 발생: {str(e)}"

class HybridSearchTool(BaseTool):
    """하이브리드 검색 통합 도구"""
    
    name: str = "hybrid_search"
    description: str = """
    Dense, Sparse, HyDE 검색을 모두 수행하고 RRF로 통합한 최고 성능의 검색 도구입니다.
    
    여러 검색 방식의 장점을 결합하여:
    - 의미적 유사성 (Dense 벡터 검색)
    - 키워드 정확성 (BM25 검색)  
    - 질문 이해도 (HyDE 가상 문서)
    
    가장 관련성 높은 검색 결과를 제공합니다.
    """
    args_schema: Type[BaseModel] = RRFInput
    
    def __init__(self, 
                 pgvector_service=None,
                 bm25_tool=None, 
                 hyde_tool=None,
                 **kwargs):
        super().__init__(**kwargs)
        # 초기화 후 속성 설정
        self._pgvector_service = pgvector_service
        self._bm25_tool = bm25_tool
        self._hyde_tool = hyde_tool
        
        # RRF 결합기 초기화
        self._rrf_combiner = RRFCombinerTool(
            pgvector_service=pgvector_service,
            bm25_tool=bm25_tool,
            hyde_tool=hyde_tool
        )
    
    @property
    def pgvector_service(self):
        return self._pgvector_service
    
    @property
    def bm25_tool(self):
        return self._bm25_tool
    
    @property
    def hyde_tool(self):
        return self._hyde_tool
    
    @property
    def rrf_combiner(self):
        return self._rrf_combiner
    
    def _run(self, query: str, k: int = 60, limit: int = 10) -> str:
        """하이브리드 검색 실행"""
        try:
            logger.info(f"🚀 하이브리드 검색 시작: {query}")
            
            # RRF 통합 검색 실행
            result = self._rrf_combiner._run(query, k, limit)
            
            logger.info("✅ 하이브리드 검색 완료")
            return result
            
        except Exception as e:
            logger.error(f"하이브리드 검색 오류: {e}")
            return f"❌ 하이브리드 검색 중 오류 발생: {str(e)}"