"""
간단한 뉴스 도구들 (토이 프로젝트용)
"""

import logging
from typing import Any
from langchain.tools import BaseTool
from pydantic import Field

logger = logging.getLogger(__name__)

class SimpleNewsSearchTool(BaseTool):
    """간단한 뉴스 검색 도구"""
    
    name: str = "simple_news_search"
    description: str = "암호화폐 뉴스를 검색합니다"
    
    vector_service: Any = Field(description="벡터 서비스")
    
    def _run(self, query: str) -> str:
        try:
            # PgVector 서비스로 검색
            from services.pgvector_service import PgVectorService
            pgvector = PgVectorService()
            results = pgvector.search_similar_articles(query, limit=3)
            
            if not results:
                return "뉴스를 찾을 수 없습니다."
            
            # 간단한 형식으로 출력
            output = f"📰 {query} 관련 뉴스:\n\n"
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')[:80]
                source = result.get('source', '출처 미상')
                url = result.get('url', '')
                
                output += f"{i}. **{title}**\n"
                output += f"📰 {source}"
                if url:
                    output += f" | [원문]({url})"
                output += "\n\n"
            
            return output + "💡 상세 내용이 필요하면 '본문도 보여줘'라고 요청하세요!"
            
        except Exception as e:
            return f"뉴스 검색 실패: {str(e)}"

class SimpleLatestNewsTool(BaseTool):
    """간단한 최신 뉴스 도구"""
    
    name: str = "simple_latest_news"
    description: str = "최신 암호화폐 뉴스를 조회합니다"
    
    vector_service: Any = Field(description="벡터 서비스")
    
    def _run(self, query: str = "최신") -> str:
        try:
            from services.pgvector_service import PgVectorService
            pgvector = PgVectorService()
            results = pgvector.get_recent_articles(hours=24, limit=3)
            
            if not results:
                results = pgvector.get_recent_articles(hours=72, limit=3)
            
            if not results:
                return "최신 뉴스가 없습니다."
            
            output = "📰 최신 암호화폐 뉴스:\n\n"
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')[:80]
                source = result.get('source', '출처 미상')
                url = result.get('url', '')
                
                output += f"{i}. **{title}**\n"
                output += f"📰 {source}"
                if url:
                    output += f" | [원문]({url})"
                output += "\n\n"
            
            return output + "💡 상세 내용이 필요하면 '본문도 보여줘'라고 요청하세요!"
            
        except Exception as e:
            return f"최신 뉴스 조회 실패: {str(e)}"

class SimpleDetailedNewsTool(BaseTool):
    """간단한 상세 뉴스 도구"""
    
    name: str = "simple_detailed_news"
    description: str = "뉴스 상세 내용을 조회합니다"
    
    vector_service: Any = Field(description="벡터 서비스")
    
    def _run(self, query: str = "본문") -> str:
        try:
            from services.pgvector_service import PgVectorService
            pgvector = PgVectorService()
            results = pgvector.get_recent_articles(hours=24, limit=2)
            
            if not results:
                return "상세 뉴스가 없습니다."
            
            output = "📰 뉴스 상세 내용:\n\n"
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                content = result.get('content', '')
                summary = result.get('summary', '')
                source = result.get('source', '출처 미상')
                url = result.get('url', '')
                
                output += f"## {i}. {title}\n\n"
                output += f"**출처**: {source}\n\n"
                
                if summary:
                    output += f"**요약**: {summary}\n\n"
                elif content:
                    content_preview = content[:400] + "..." if len(content) > 400 else content
                    output += f"**내용**: {content_preview}\n\n"
                
                if url:
                    output += f"[전체 기사 보기]({url})\n\n"
                
                output += "---\n\n"
            
            return output
            
        except Exception as e:
            return f"상세 뉴스 조회 실패: {str(e)}"