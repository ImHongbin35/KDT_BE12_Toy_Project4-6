"""
News Summarizer Tool with Map-Reduce
대용량 뉴스 문서를 효율적으로 요약하는 Map-Reduce 기반 도구
"""

import logging
from typing import List, Dict, Any, Optional, Type
from langchain.tools import BaseTool
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain.prompts import PromptTemplate
from langchain.chains.summarize import load_summarize_chain
from langchain.schema import Document
from langchain.text_splitter import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field
from typing import Any
import os
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json

logger = logging.getLogger(__name__)

class SummarizerInput(BaseModel):
    """요약 도구 입력 모델"""
    query: str = Field(description="요약 주제 또는 키워드")
    max_articles: int = Field(default=10, description="요약할 최대 기사 수")
    summary_type: str = Field(default="comprehensive", description="요약 유형: brief, comprehensive, analytical")

class NewsSummarizerTool(BaseTool):
    """Map-Reduce 기반 뉴스 요약 도구"""
    
    name: str = "news_summarizer"
    description: str = """
    Map-Reduce 알고리즘을 사용하여 대용량 뉴스 문서를 효율적으로 요약합니다.
    
    기능:
    - 여러 뉴스 기사를 개별적으로 요약 (Map)
    - 개별 요약을 종합하여 최종 요약 생성 (Reduce)
    - 주제별, 시간별, 감정별 분석 포함
    
    입력: 검색 키워드 또는 주제
    출력: 구조화된 종합 뉴스 요약
    """
    args_schema: Type[BaseModel] = SummarizerInput
    
    pgvector_service: Any = Field(default=None, description="벡터 서비스 인스턴스")
    hybrid_search_tool: Any = Field(default=None, description="하이브리드 검색 도구")
    llm: Any = Field(default=None, description="LLM 인스턴스")
    text_splitter: Any = Field(default=None, description="텍스트 분할기")
    map_prompt: Any = Field(default=None, description="Map 단계 프롬프트")
    reduce_prompt: Any = Field(default=None, description="Reduce 단계 프롬프트")
    analytical_prompt: Any = Field(default=None, description="분석적 프롬프트")
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # LLM 초기화
        if not self.llm:
            from langchain_google_genai import ChatGoogleGenerativeAI
            self.llm = ChatGoogleGenerativeAI(
                model="gemini-pro",
                temperature=0.3,
                google_api_key=os.getenv("GEMINI_API_KEY")
            )
        
        # 텍스트 분할기
        if not self.text_splitter:
            self.text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=1000,
                chunk_overlap=100,
                separators=["\n\n", "\n", ".", "!", "?", ",", " ", ""]
            )
        
        # 프롬프트 템플릿들
        self._setup_prompts()
    
    def _setup_prompts(self):
        """프롬프트 템플릿 설정"""
        
        # Map 단계: 개별 기사 요약
        if not self.map_prompt:
            self.map_prompt = PromptTemplate(
                input_variables=["text", "topic"],
                template="""
다음 암호화폐 뉴스 기사를 '{topic}' 주제 관점에서 요약해주세요.

기사 내용:
{text}

다음 형식으로 요약해주세요:
- 핵심 내용: (2-3문장)
- 주요 키워드: (5개 이내)
- 시장 영향: (긍정적/부정적/중립적)
- 중요도: (높음/보통/낮음)

요약:
"""
            )
        
        # Reduce 단계: 종합 요약
        if not self.reduce_prompt:
            self.reduce_prompt = PromptTemplate(
                input_variables=["summaries", "topic"],
                template="""
다음은 '{topic}' 주제와 관련된 여러 뉴스 기사의 개별 요약들입니다.

개별 요약들:
{summaries}

이들을 종합하여 다음 형식으로 최종 요약을 작성해주세요:

# {topic} 뉴스 종합 요약

## 📊 전체 개요
- 총 분석 기사 수:
- 주요 트렌드:
- 전반적 시장 감정:

## 🎯 핵심 내용
1. 주요 이슈:
2. 시장 동향:
3. 기술적 발전:

## 📈 시장 영향 분석
- 긍정적 요인:
- 부정적 요인:
- 중립적 요인:

## 🔮 향후 전망
- 단기 전망:
- 장기 전망:

## 💡 투자 시사점
- 주요 고려사항:
- 위험 요인:

최종 요약:
"""
            )
        
        # 분석적 요약 프롬프트
        if not self.analytical_prompt:
            self.analytical_prompt = PromptTemplate(
                input_variables=["summaries", "topic"],
                template="""
'{topic}' 관련 뉴스들을 분석하여 심층적인 인사이트를 제공해주세요.

개별 요약들:
{summaries}

# {topic} 심층 분석 보고서

## 🔍 시장 분석
- 현재 상황:
- 주요 변화:
- 트렌드 분석:

## 📊 데이터 기반 인사이트
- 언급 빈도가 높은 키워드:
- 감정 분석 결과:
- 시장 반응:

## 🎯 전략적 시사점
- 기회 요인:
- 위험 요인:
- 대응 전략:

## 📈 예측 및 전망
- 단기 예측:
- 중장기 전망:
- 시나리오 분석:

분석 결과:
"""
            )
    
    def _run(self, query: str, max_articles: int = 10, summary_type: str = "comprehensive") -> str:
        """뉴스 요약 실행"""
        try:
            logger.info(f"📰 뉴스 요약 시작: {query} ({summary_type})")
            
            # 1. 관련 뉴스 기사 검색
            articles = self._search_articles(query, max_articles)
            
            if not articles:
                return f"❌ '{query}'와 관련된 뉴스를 찾을 수 없습니다."
            
            logger.info(f"📚 요약 대상 기사: {len(articles)}개")
            
            # 2. Map 단계: 개별 기사 요약
            individual_summaries = self._map_summaries(articles, query)
            
            if not individual_summaries:
                return f"❌ 기사 요약 처리 중 오류가 발생했습니다."
            
            # 3. Reduce 단계: 종합 요약 생성
            final_summary = self._reduce_summaries(individual_summaries, query, summary_type)
            
            logger.info("✅ 뉴스 요약 완료")
            return final_summary
            
        except Exception as e:
            logger.error(f"뉴스 요약 오류: {e}")
            return f"❌ 뉴스 요약 중 오류 발생: {str(e)}"
    
    def _search_articles(self, query: str, max_articles: int) -> List[Dict[str, Any]]:
        """관련 뉴스 기사 검색"""
        try:
            articles = []
            
            # 하이브리드 검색 도구 사용 (가능한 경우)
            if self.hybrid_search_tool:
                # 하이브리드 검색으로 더 정확한 결과 획득
                search_result = self.hybrid_search_tool._run(query, limit=max_articles)
                # 결과 파싱은 별도 구현 필요 (여기서는 pgvector 사용)
            
            # pgVectorService로 기사 검색
            if self.pgvector_service:
                articles = self.pgvector_service.search_similar_articles(
                    query, 
                    limit=max_articles,
                    similarity_threshold=0.2
                )
            
            return articles
            
        except Exception as e:
            logger.error(f"기사 검색 실패: {e}")
            return []
    
    def _map_summaries(self, articles: List[Dict], topic: str) -> List[Dict[str, Any]]:
        """Map 단계: 개별 기사 요약"""
        try:
            summaries = []
            
            # 병렬 처리를 위한 ThreadPoolExecutor 사용
            with ThreadPoolExecutor(max_workers=3) as executor:
                # 각 기사에 대해 요약 태스크 생성
                future_to_article = {
                    executor.submit(self._summarize_single_article, article, topic): article
                    for article in articles
                }
                
                # 완료된 태스크에서 결과 수집
                for future in future_to_article:
                    try:
                        summary = future.result(timeout=30)  # 30초 타임아웃
                        if summary:
                            summaries.append(summary)
                    except Exception as e:
                        logger.error(f"개별 기사 요약 실패: {e}")
                        continue
            
            logger.info(f"개별 요약 완료: {len(summaries)}/{len(articles)}")
            return summaries
            
        except Exception as e:
            logger.error(f"Map 단계 실패: {e}")
            return []
    
    def _summarize_single_article(self, article: Dict, topic: str) -> Optional[Dict[str, Any]]:
        """단일 기사 요약"""
        try:
            # 기사 텍스트 조합
            article_text = ""
            if article.get('title'):
                article_text += f"제목: {article['title']}\n\n"
            if article.get('content'):
                article_text += f"내용: {article['content']}\n\n"
            elif article.get('summary'):
                article_text += f"요약: {article['summary']}\n\n"
            
            if not article_text.strip():
                return None
            
            # 텍스트가 너무 긴 경우 분할
            if len(article_text) > 3000:
                chunks = self.text_splitter.split_text(article_text)
                article_text = chunks[0]  # 첫 번째 청크만 사용
            
            # LLM으로 요약 생성
            prompt = self.map_prompt.format(text=article_text, topic=topic)
            response = self.llm.invoke(prompt)
            summary_text = response.content.strip()
            
            return {
                'original_article': article,
                'summary': summary_text,
                'title': article.get('title', ''),
                'source': article.get('source', ''),
                'url': article.get('url', ''),
                'published_date': article.get('published_date', '')
            }
            
        except Exception as e:
            logger.error(f"단일 기사 요약 실패: {e}")
            return None
    
    def _reduce_summaries(self, summaries: List[Dict], topic: str, summary_type: str) -> str:
        """Reduce 단계: 종합 요약 생성"""
        try:
            # 개별 요약들을 텍스트로 결합
            combined_summaries = ""
            for i, summary in enumerate(summaries, 1):
                combined_summaries += f"\n{i}. {summary['title']} ({summary['source']})\n"
                combined_summaries += f"{summary['summary']}\n"
                combined_summaries += "-" * 50 + "\n"
            
            # 요약 유형에 따른 프롬프트 선택
            if summary_type == "analytical":
                prompt_template = self.analytical_prompt
            else:
                prompt_template = self.reduce_prompt
            
            # 최종 요약 생성
            prompt = prompt_template.format(summaries=combined_summaries, topic=topic)
            response = self.llm.invoke(prompt)
            final_summary = response.content.strip()
            
            # 메타데이터 추가
            metadata = f"\n\n---\n📊 **요약 정보**\n"
            metadata += f"• 분석 기사 수: {len(summaries)}개\n"
            metadata += f"• 요약 유형: {summary_type}\n"
            metadata += f"• 주요 출처: {', '.join(set(s['source'] for s in summaries[:5]))}\n"
            
            return final_summary + metadata
            
        except Exception as e:
            logger.error(f"Reduce 단계 실패: {e}")
            return f"❌ 종합 요약 생성 실패: {str(e)}"

class QuickSummaryTool(BaseTool):
    """빠른 요약 도구 (간단한 요약용)"""
    
    name: str = "quick_summary"
    description: str = """
    간단하고 빠른 뉴스 요약을 제공합니다.
    
    Map-Reduce 과정 없이 상위 3-5개 기사만을 사용하여
    신속하게 요약을 생성합니다.
    """
    args_schema: Type[BaseModel] = SummarizerInput
    
    pgvector_service: Any = Field(default=None, description="벡터 서비스 인스턴스")
    llm: Any = Field(default=None, description="LLM 인스턴스")
    quick_prompt: Any = Field(default=None, description="빠른 요약 프롬프트")
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        if not self.llm:
            from langchain_google_genai import ChatGoogleGenerativeAI
            self.llm = ChatGoogleGenerativeAI(
                model="gemini-pro",
                temperature=0.3,
                google_api_key=os.getenv("GEMINI_API_KEY")
            )
        
        if not self.quick_prompt:
            self.quick_prompt = PromptTemplate(
                input_variables=["articles", "topic"],
                template="""
다음은 '{topic}' 관련 최신 뉴스들입니다:

{articles}

이를 바탕으로 간단명료한 요약을 작성해주세요:

## {topic} 뉴스 요약

### 🎯 주요 내용
- 

### 📈 시장 동향
- 

### 💡 핵심 포인트
- 

요약:
"""
            )
    
    def _run(self, query: str, max_articles: int = 5, summary_type: str = "brief") -> str:
        """빠른 요약 실행"""
        try:
            logger.info(f"⚡ 빠른 뉴스 요약: {query}")
            
            if not self.pgvector_service:
                return "❌ 뉴스 검색 서비스를 사용할 수 없습니다."
            
            # 상위 기사 검색
            articles = self.pgvector_service.search_similar_articles(
                query, limit=max_articles, similarity_threshold=0.3
            )
            
            if not articles:
                return f"❌ '{query}'와 관련된 뉴스를 찾을 수 없습니다."
            
            # 기사 정보 텍스트로 변환
            articles_text = ""
            for i, article in enumerate(articles, 1):
                title = article.get('title', '제목 없음')
                summary = article.get('summary', article.get('content', ''))[:200]
                source = article.get('source', '알 수 없음')
                
                articles_text += f"{i}. {title} ({source})\n"
                articles_text += f"   {summary}...\n\n"
            
            # 빠른 요약 생성
            prompt = self.quick_prompt.format(articles=articles_text, topic=query)
            response = self.llm.invoke(prompt)
            
            quick_summary = response.content.strip()
            quick_summary += f"\n\n📊 분석 기사: {len(articles)}개"
            
            logger.info("✅ 빠른 요약 완료")
            return quick_summary
            
        except Exception as e:
            logger.error(f"빠른 요약 오류: {e}")
            return f"❌ 빠른 요약 중 오류 발생: {str(e)}"