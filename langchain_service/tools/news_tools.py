"""
크립토 뉴스 검색 Tool
기존 벡터 검색 기능을 LangChain Tool로 래핑
"""

import logging
import asyncio
from typing import Any, Dict
from langchain.tools import BaseTool
from pydantic import Field

logger = logging.getLogger(__name__)

class CryptoNewsSearchTool(BaseTool):
    """크립토 뉴스 벡터 검색 도구"""
    
    name: str = "crypto_news_search"
    description: str = """
    암호화폐 관련 뉴스를 벡터 유사도 기반으로 검색합니다.
    
    사용 예시:
    - "비트코인 최근 뉴스"
    - "이더리움 가격 상승 소식"
    - "암호화폐 규제 뉴스"
    
    입력: 검색하고 싶은 키워드나 질문
    출력: 관련 뉴스 목록과 요약
    """
    
    vector_service: Any = Field(description="벡터 서비스 인스턴스")
    
    def _run(self, query: str) -> str:
        """뉴스 검색 실행"""
        try:
            logger.info(f"📰 뉴스 검색 실행: {query}")
            
            # DualDatabaseService를 통한 검색
            try:
                from services.dual_db_service import DualDatabaseService
                dual_db_service = DualDatabaseService()
                results = dual_db_service.search_similar_articles(
                    query=query, 
                    limit=10,
                    similarity_threshold=0.3
                )
            except Exception as import_error:
                logger.error(f"DualDatabaseService import 실패: {import_error}")
                # PgVector 서비스 백업
                try:
                    from services.pgvector_service import PgVectorService
                    pgvector_service = PgVectorService()
                    results = pgvector_service.search_similar_articles(
                        query=query, 
                        limit=3,
                        similarity_threshold=0.1
                    )
                except Exception as backup_error:
                    logger.error(f"백업 서비스 실패: {backup_error}")
                    # 기존 벡터 서비스 사용 (최종 백업)
                    if hasattr(self.vector_service, 'vector_search'):
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                        try:
                            results = loop.run_until_complete(
                                self.vector_service.vector_search(query, limit=3)
                            )
                        finally:
                            loop.close()
                    else:
                        results = []
            
            if not results:
                # 기존 테이블에서 검색 시도 (백업)
                try:
                    from services.dual_db_service import DualDatabaseService
                    dual_db_service = DualDatabaseService()
                    with dual_db_service.get_pgvector_connection() as conn:
                        with conn.cursor(cursor_factory=RealDictCursor) as cur:
                            cur.execute("""
                                SELECT id, title, summary, url, source, published_date 
                                FROM crypto_news 
                                WHERE title ILIKE %s OR summary ILIKE %s 
                                ORDER BY published_date DESC 
                                LIMIT 3
                            """, (f'%{query}%', f'%{query}%'))
                            
                            fallback_results = cur.fetchall()
                            if fallback_results:
                                formatted_results = "📰 관련 뉴스 검색 결과 (기존 데이터):\n\n"
                                for i, result in enumerate(fallback_results, 1):
                                    title = result['title'][:80] + "..." if len(result['title']) > 80 else result['title']
                                    summary = result.get('summary', '')[:150] + "..." if result.get('summary') and len(result.get('summary', '')) > 150 else result.get('summary', '내용 없음')
                                    
                                    formatted_results += f"{i}. **{title}**\n"
                                    formatted_results += f"   📖 {summary}\n"
                                    formatted_results += f"   🔗 출처: {result.get('source', '출처 미상')}\n\n"
                                
                                formatted_results += f"💡 총 {len(fallback_results)}개의 관련 뉴스를 찾았습니다."
                                return formatted_results
                except Exception as e:
                    logger.error(f"기존 테이블 검색 실패: {e}")
                
                return f"'{query}'와 관련된 뉴스를 찾을 수 없습니다. 다른 키워드로 검색해보세요."
            
            # 결과 포맷팅
            formatted_results = "📰 관련 뉴스 검색 결과:\n\n"
            
            for i, result in enumerate(results, 1):
                # PgVector 서비스의 결과 형식에 맞춤
                similarity_score = result.get('similarity', 0)
                title = result.get('title', '제목 없음')
                summary = result.get('summary') or result.get('content', '')
                source = result.get('source', '출처 미상')
                url = result.get('url', '')
                published_date = result.get('published_date', '')
                
                # 제목 정리
                if len(title) > 80:
                    title = title[:80] + "..."
                
                # 요약 내용 정리
                if summary:
                    if len(summary) > 150:
                        summary = summary[:150] + "..."
                else:
                    summary = "내용을 확인할 수 없습니다."
                
                # 유사도를 별점으로 표현
                star_rating = "⭐" * min(max(int(similarity_score * 5), 1), 5)
                
                # 날짜 포맷팅
                if published_date and isinstance(published_date, str):
                    try:
                        # ISO 형식 날짜를 간단하게 변환
                        if 'T' in published_date:
                            date_part = published_date.split('T')[0]
                            published_date = date_part
                    except:
                        pass
                
                formatted_results += f"{i}. **{title}**\n"
                formatted_results += f"   {star_rating} 관련도: {similarity_score:.2f}\n"
                if published_date:
                    formatted_results += f"   📅 {published_date}\n"
                formatted_results += f"   📖 {summary}\n"
                formatted_results += f"   🔗 출처: {source}\n"
                if url:
                    formatted_results += f"   🌐 링크: {url}\n"
                formatted_results += "\n"
            
            formatted_results += f"💡 총 {len(results)}개의 관련 뉴스를 찾았습니다."
            
            logger.info(f"✅ 뉴스 검색 완료: {len(results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"❌ 뉴스 검색 실패: {e}")
            return f"뉴스 검색 중 오류가 발생했습니다: {str(e)}"
    
    async def _arun(self, query: str) -> str:
        """비동기 뉴스 검색 실행"""
        return self._run(query)


class LatestNewsLookupTool(BaseTool):
    """최신 뉴스 조회 도구"""
    
    name: str = "latest_news_lookup"
    description: str = """
    암호화폐 관련 최신 뉴스를 시간순으로 조회합니다.
    
    사용 예시:
    - "최신 뉴스"
    - "오늘 암호화폐 소식"
    - "최근 업데이트"
    
    입력: "최신" 또는 "recent" 등의 키워드
    출력: 시간순으로 정렬된 최신 뉴스 목록
    """
    
    vector_service: Any = Field(description="벡터 서비스 인스턴스")
    
    def _run(self, query: str = "최신") -> str:
        """최신 뉴스 조회 실행"""
        try:
            logger.info(f"📅 최신 뉴스 조회 실행: {query}")
            
            # DualDatabaseService를 통한 최신 뉴스 조회
            try:
                from services.dual_db_service import DualDatabaseService
                dual_db_service = DualDatabaseService()
                results = dual_db_service.get_recent_articles(hours=24, limit=5)
            except Exception as import_error:
                logger.error(f"DualDatabaseService import 실패: {import_error}")
                # PgVector 서비스 백업
                try:
                    from services.pgvector_service import PgVectorService
                    pgvector_service = PgVectorService()
                    results = pgvector_service.get_recent_articles(hours=24, limit=5)
                except Exception as backup_error:
                    logger.error(f"백업 서비스 실패: {backup_error}")
                    # 기존 벡터 서비스 사용 (최종 백업)
                    if hasattr(self.vector_service, 'get_latest_news'):
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)
                        try:
                            results = loop.run_until_complete(
                                self.vector_service.get_latest_news(limit=5)
                            )
                        finally:
                            loop.close()
                    else:
                        results = []
            
            if not results:
                return "최신 뉴스를 찾을 수 없습니다. 데이터베이스에 뉴스가 없거나 연결에 문제가 있을 수 있습니다."
            
            # 결과 포맷팅
            formatted_results = "📅 최신 암호화폐 뉴스 (최근 24시간):\n\n"
            
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                summary = result.get('summary') or result.get('content', '')
                source = result.get('source', '출처 미상')
                url = result.get('url', '')
                published_date = result.get('published_date', '')
                
                # 제목 정리
                if len(title) > 70:
                    title = title[:70] + "..."
                
                # 요약 내용 정리
                if summary:
                    if len(summary) > 120:
                        summary = summary[:120] + "..."
                else:
                    summary = "내용을 확인할 수 없습니다."
                
                # 날짜 포맷팅
                if published_date and isinstance(published_date, str):
                    try:
                        if 'T' in published_date:
                            date_part = published_date.split('T')[0]
                            published_date = date_part
                    except:
                        pass
                
                formatted_results += f"{i}. **{title}**\n"
                if published_date:
                    formatted_results += f"   📅 {published_date}\n"
                formatted_results += f"   📖 {summary}\n"
                formatted_results += f"   🔗 출처: {source}\n"
                if url:
                    formatted_results += f"   🌐 링크: {url}\n"
                formatted_results += "\n"
            
            formatted_results += f"💡 총 {len(results)}개의 최신 뉴스를 찾았습니다."
            
            logger.info(f"✅ 최신 뉴스 조회 완료: {len(results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"❌ 최신 뉴스 조회 실패: {e}")
            return f"최신 뉴스 조회 중 오류가 발생했습니다: {str(e)}. 데이터베이스에 뉴스 데이터가 있는지 확인해주세요."
    
    async def _arun(self, query: str = "최신") -> str:
        """비동기 최신 뉴스 조회 실행"""
        return self._run(query)


class NewsLinkTool(BaseTool):
    """뉴스 기사 링크 조회 도구"""
    
    name: str = "news_link_lookup"
    description: str = """
    암호화폐 관련 뉴스의 원문 링크를 제공합니다.
    
    사용 예시:
    - "기사 링크 줘"
    - "뉴스 원문 링크"
    - "기사 본문 링크"
    
    입력: "링크" 또는 "원문" 등의 키워드
    출력: 최신 뉴스들의 원문 링크 목록
    """
    
    vector_service: Any = Field(description="벡터 서비스 인스턴스")
    
    def _run(self, query: str = "링크") -> str:
        """뉴스 링크 조회 실행"""
        try:
            logger.info(f"🔗 뉴스 링크 조회 실행: {query}")
            
            # DualDatabaseService를 통한 최신 뉴스 조회 (더 많은 개수)
            try:
                from services.dual_db_service import DualDatabaseService
                dual_db_service = DualDatabaseService()
                results = dual_db_service.get_recent_articles(hours=48, limit=15)
            except Exception as import_error:
                logger.error(f"DualDatabaseService import 실패: {import_error}")
                results = []
            
            if not results:
                return "최신 뉴스 링크를 찾을 수 없습니다. 데이터베이스에 뉴스가 없거나 연결에 문제가 있을 수 있습니다."
            
            # 링크가 있는 기사들만 필터링
            articles_with_links = [r for r in results if r.get('url')]
            
            if not articles_with_links:
                return "링크 정보가 있는 뉴스를 찾을 수 없습니다."
            
            # 결과 포맷팅 (링크 중심)
            formatted_results = "🔗 최신 암호화폐 뉴스 링크 (최근 48시간):\n\n"
            
            for i, result in enumerate(articles_with_links[:10], 1):
                title = result.get('title', '제목 없음')
                url = result.get('url', '')
                source = result.get('source', '출처 미상')
                published_date = result.get('published_date', '')
                
                # 제목 정리 (더 짧게)
                if len(title) > 60:
                    title = title[:60] + "..."
                
                # 날짜 포맷팅
                if published_date and isinstance(published_date, str):
                    try:
                        if 'T' in published_date:
                            date_part = published_date.split('T')[0]
                            published_date = date_part
                    except:
                        pass
                
                formatted_results += f"{i}. **{title}**\n"
                if published_date:
                    formatted_results += f"   📅 {published_date}\n"
                formatted_results += f"   🔗 출처: {source}\n"
                formatted_results += f"   🌐 **링크**: {url}\n\n"
            
            formatted_results += f"💡 총 {len(articles_with_links[:10])}개의 뉴스 링크를 찾았습니다."
            
            logger.info(f"✅ 뉴스 링크 조회 완료: {len(articles_with_links[:10])}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"❌ 뉴스 링크 조회 실패: {e}")
            return f"뉴스 링크 조회 중 오류가 발생했습니다: {str(e)}"
    
    async def _arun(self, query: str = "링크") -> str:
        """비동기 뉴스 링크 조회 실행"""
        return self._run(query)


class DatabaseStatsTool(BaseTool):
    """데이터베이스 통계 조회 도구"""
    
    name: str = "database_stats"
    description: str = """
    현재 데이터베이스의 뉴스 통계 정보를 조회합니다.
    
    사용 예시:
    - "데이터베이스 상태"
    - "뉴스 개수"
    - "통계 정보"
    
    입력: "stats" 또는 "통계" 등의 키워드
    출력: 전체 뉴스 개수, 임베딩 처리 현황 등의 통계
    """
    
    vector_service: Any = Field(description="벡터 서비스 인스턴스")
    
    def _run(self, query: str = "통계") -> str:
        """데이터베이스 통계 조회 실행"""
        try:
            logger.info(f"📊 데이터베이스 통계 조회 실행: {query}")
            
            # 비동기 함수를 동기적으로 실행
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                # 통계 정보 조회
                stats = loop.run_until_complete(
                    self.vector_service.get_database_stats()
                )
            finally:
                loop.close()
            
            if not stats:
                return "데이터베이스 통계 정보를 조회할 수 없습니다."
            
            # 결과 포맷팅
            total_news = stats.get('total_news', 0)
            news_with_embedding = stats.get('news_with_embedding', 0)
            news_without_embedding = stats.get('news_without_embedding', 0)
            embedding_coverage = stats.get('embedding_coverage', 0)
            
            formatted_stats = "📊 데이터베이스 통계 정보:\n\n"
            formatted_stats += f"📰 **전체 뉴스 개수**: {total_news:,}개\n"
            formatted_stats += f"✅ **임베딩 처리 완료**: {news_with_embedding:,}개\n"
            formatted_stats += f"⏳ **임베딩 처리 대기**: {news_without_embedding:,}개\n"
            formatted_stats += f"📈 **처리 완료율**: {embedding_coverage:.1f}%\n\n"
            
            # 상태 평가
            if embedding_coverage >= 90:
                status = "🟢 우수한 상태입니다!"
            elif embedding_coverage >= 70:
                status = "🟡 양호한 상태입니다."
            else:
                status = "🔴 임베딩 처리가 더 필요합니다."
            
            formatted_stats += f"💡 **상태 평가**: {status}\n"
            
            logger.info(f"✅ 데이터베이스 통계 조회 완료")
            return formatted_stats
            
        except Exception as e:
            logger.error(f"❌ 데이터베이스 통계 조회 실패: {e}")
            return f"데이터베이스 통계 조회 중 오류가 발생했습니다: {str(e)}"
    
    async def _arun(self, query: str = "통계") -> str:
        """비동기 데이터베이스 통계 조회 실행"""
        return self._run(query)
