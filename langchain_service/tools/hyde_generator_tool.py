"""
HyDE (Hypothetical Document Embeddings) Generator Tool
가상 문서 생성을 통한 향상된 검색 성능 제공
"""

import logging
from typing import List, Dict, Any, Type
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer
import google.generativeai as genai
import os

logger = logging.getLogger(__name__)

class HyDEInput(BaseModel):
    """HyDE 입력 모델"""
    query: str = Field(description="검색 질문 또는 키워드")
    num_documents: int = Field(default=3, description="생성할 가상 문서 수")

class HyDEGeneratorTool(BaseTool):
    """HyDE 가상 문서 생성 도구"""
    
    name: str = "hyde_generator"
    description: str = """
    HyDE (Hypothetical Document Embeddings) 기법을 사용하여 검색 성능을 향상시킵니다.
    
    사용자의 질문을 바탕으로 가상의 관련 문서들을 생성하고, 
    이를 임베딩하여 더 정확한 벡터 검색을 수행합니다.
    
    입력: 검색 질문
    출력: 생성된 가상 문서들과 임베딩 벡터들
    """
    args_schema: Type[BaseModel] = HyDEInput
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Google Gemini 설정
        api_key = os.getenv("GEMINI_API_KEY")
        if api_key:
            genai.configure(api_key=api_key)
            self._model = genai.GenerativeModel('gemini-pro')
        else:
            self._model = None
            logger.warning("GEMINI_API_KEY가 설정되지 않았습니다")
            
        self._embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        
        # HyDE 프롬프트 템플릿
        self._hyde_prompt_template = """
당신은 암호화폐 뉴스 전문가입니다. 다음 질문에 대한 답변이 될 수 있는 상세하고 구체적인 뉴스 기사를 작성해주세요.

질문: {query}

다음 조건을 만족하는 뉴스 기사를 작성해주세요:
1. 실제 뉴스 기사처럼 구체적이고 상세하게 작성
2. 암호화폐 관련 전문 용어와 시장 데이터 포함
3. 최신 트렌드와 시장 상황 반영
4. 200-300 단어 분량

뉴스 기사:
"""
        )
    
    def _run(self, query: str, num_documents: int = 3) -> Dict[str, Any]:
        """HyDE 가상 문서 생성 실행"""
        try:
            logger.info(f"🔍 HyDE 가상 문서 생성 시작: {query}")
            
            generated_docs = []
            embeddings = []
            
            # 여러 개의 가상 문서 생성
            for i in range(num_documents):
                # 다양성을 위해 약간 다른 프롬프트 사용
                varied_query = self._add_variation(query, i)
                
                # Gemini로 가상 문서 생성
                if not self._model:
                    logger.error("Gemini 모델이 초기화되지 않았습니다")
                    return {"error": "Gemini API 키가 설정되지 않았습니다"}
                
                prompt = self._hyde_prompt_template.format(query=varied_query)
                response = self._model.generate_content(
                    prompt,
                    generation_config=genai.types.GenerationConfig(
                        max_output_tokens=500,
                        temperature=0.7
                    )
                )
                generated_doc = response.text.strip()
                
                # 생성된 문서 임베딩
                embedding = self._embedding_model.encode(generated_doc)
                
                generated_docs.append({
                    'document': generated_doc,
                    'variation': i + 1,
                    'original_query': query
                })
                embeddings.append(embedding.tolist())
                
                logger.info(f"✅ HyDE 문서 {i+1}/{num_documents} 생성 완료")
            
            # 평균 임베딩 계산 (선택적)
            import numpy as np
            avg_embedding = np.mean(embeddings, axis=0).tolist()
            
            result = {
                'original_query': query,
                'generated_documents': generated_docs,
                'embeddings': embeddings,
                'average_embedding': avg_embedding,
                'num_generated': len(generated_docs)
            }
            
            logger.info(f"🎯 HyDE 생성 완료: {len(generated_docs)}개 문서")
            return result
            
        except Exception as e:
            logger.error(f"HyDE 생성 오류: {e}")
            return {
                'error': str(e),
                'original_query': query,
                'generated_documents': [],
                'embeddings': [],
                'average_embedding': [],
                'num_generated': 0
            }
    
    def _add_variation(self, query: str, variation_index: int) -> str:
        """질문에 다양성 추가"""
        variations = [
            query,  # 원본
            f"{query}에 대한 최신 시장 동향",  # 시장 동향 관점
            f"{query} 관련 투자자 의견 및 분석",  # 투자 분석 관점
            f"{query}의 기술적 배경과 전망",  # 기술적 관점
            f"{query} 시장 영향과 가격 변동 요인"  # 시장 영향 관점
        ]
        
        if variation_index < len(variations):
            return variations[variation_index]
        return query

class HyDESearchTool(BaseTool):
    """HyDE 기반 향상된 검색 도구"""
    
    name: str = "hyde_search"
    description: str = """
    HyDE 기법을 활용한 향상된 뉴스 검색을 수행합니다.
    
    일반적인 벡터 검색보다 더 정확하고 관련성 높은 결과를 제공합니다.
    가상 문서 생성 → 임베딩 → 벡터 검색 → 결과 반환 과정을 거칩니다.
    """
    args_schema: Type[BaseModel] = HyDEInput
    
    def __init__(self, pgvector_service=None, **kwargs):
        super().__init__(**kwargs)
        # 초기화 후 속성 설정
        self._hyde_generator = HyDEGeneratorTool()
        self._pgvector_service = pgvector_service
    
    @property
    def hyde_generator(self):
        return self._hyde_generator
    
    @property  
    def pgvector_service(self):
        return self._pgvector_service
    
    def _run(self, query: str, num_documents: int = 3) -> str:
        """HyDE 기반 검색 실행"""
        try:
            logger.info(f"🚀 HyDE 검색 시작: {query}")
            
            # 1. HyDE로 가상 문서 생성
            hyde_result = self._hyde_generator._run(query, num_documents)
            
            if 'error' in hyde_result:
                return f"❌ HyDE 생성 실패: {hyde_result['error']}"
            
            # 2. 생성된 임베딩들로 검색 수행
            search_results = []
            
            if self._pgvector_service:
                # 각 생성된 임베딩으로 검색
                for i, embedding in enumerate(hyde_result['embeddings']):
                    results = self._pgvector_service.search_by_embedding(
                        embedding, 
                        limit=5,
                        similarity_threshold=0.2
                    )
                    search_results.extend(results)
                
                # 중복 제거 및 점수 기반 정렬
                unique_results = self._deduplicate_results(search_results)
                top_results = sorted(unique_results, key=lambda x: x.get('similarity', 0), reverse=True)[:10]
            else:
                top_results = []
            
            # 3. 결과 포맷팅
            if not top_results:
                return f"🔍 '{query}'에 대한 HyDE 검색 결과가 없습니다."
            
            formatted_results = f"🎯 **HyDE 향상 검색 결과** ('{query}')\n\n"
            formatted_results += f"📄 **생성된 가상 문서 수**: {hyde_result['num_generated']}개\n"
            formatted_results += f"📊 **검색된 관련 뉴스**: {len(top_results)}개\n\n"
            
            for i, result in enumerate(top_results[:5], 1):
                title = result.get('title', '제목 없음')
                similarity = result.get('similarity', 0)
                source = result.get('source', '알 수 없음')
                url = result.get('url', '#')
                
                formatted_results += f"{i}. **{title}** (관련도: {similarity:.3f})\n"
                formatted_results += f"   📰 출처: {source}\n"
                formatted_results += f"   🔗 링크: {url}\n\n"
            
            # 생성된 가상 문서 샘플 포함
            if hyde_result['generated_documents']:
                sample_doc = hyde_result['generated_documents'][0]['document'][:200]
                formatted_results += f"💡 **생성된 가상 문서 예시**:\n{sample_doc}...\n"
            
            logger.info(f"✅ HyDE 검색 완료: {len(top_results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"HyDE 검색 오류: {e}")
            return f"❌ HyDE 검색 중 오류 발생: {str(e)}"
    
    def _deduplicate_results(self, results: List[Dict]) -> List[Dict]:
        """검색 결과 중복 제거"""
        seen_urls = set()
        unique_results = []
        
        for result in results:
            url = result.get('url', '')
            if url and url not in seen_urls:
                seen_urls.add(url)
                unique_results.append(result)
        
        return unique_results