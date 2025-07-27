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
            logger.info(f"뉴스 검색 실행: {query}")
            
            # 한글 키워드를 영어로 확장
            korean_to_english = {
                '비트코인': 'bitcoin',
                '암호화폐': 'cryptocurrency crypto',
                '이더리움': 'ethereum',
                '블록체인': 'blockchain',
                '가격': 'price',
                '시장': 'market',
                '거래': 'trading'
            }
            
            # 한글 키워드가 포함된 경우 영어도 함께 검색
            search_queries = [query]
            for korean, english in korean_to_english.items():
                if korean in query:
                    search_queries.append(english)
                    break
            
            # PgVector 서비스를 통한 검색 (캐시된 인스턴스 사용)
            all_results = []
            try:
                if not hasattr(self, '_pgvector_service'):
                    from services.pgvector_service import PgVectorService
                    self._pgvector_service = PgVectorService()
                
                # 첫 번째 쿼리만 사용 (속도 향상)
                results = self._pgvector_service.search_similar_articles(
                    query=search_queries[0], 
                    limit=5,
                    similarity_threshold=0.01  # 낮은 임계값으로 더 많은 결과
                )
                all_results.extend(results)
                
                # 검색 결과가 없으면 모든 뉴스 반환
                if not results:
                    results = self._pgvector_service.get_recent_articles(limit=5)
                    all_results.extend(results)
                
                # 중복 제거 생략 (이미 limit=5로 제한)
                results = all_results
            except Exception as import_error:
                logger.error(f"PgVector 서비스 import 실패: {import_error}")
                # 기존 벡터 서비스 사용 (백업)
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
                # 뉴스가 없을 때는 일반적인 암호화폐 정보 제공
                return f"""📰 **{query} 관련 뉴스**

현재 데이터베이스에 저장된 최신 뉴스가 제한적입니다. 

## 대신 제공할 수 있는 정보:

🔥 **실시간 시장 정보**:
- 현재 가격 조회: "비트코인 가격"
- 차트 분석: "비트코인 차트" 또는 "이더리움 차트"
- 기술적 분석: "RSI" 또는 "이동평균" 포함하여 요청

📊 **분석 기능**:
- 캔들스틱 차트
- 이동평균선 (MA5, MA20, MA60)
- RSI, MACD 지표
- 골든크로스/데드크로스 분석

💡 **사용 예시**:
- "비트코인 30일 차트 RSI 포함"
- "이더리움 가격과 차트"
- "BTC 최근 동향"

다른 정보가 필요하시면 언제든 말씀해주세요!"""
            
            # 결과 포맷팅 (새로운 이모지 형식)
            formatted_results = f"🌍 **뉴스 수집**\n"
            formatted_results += f"↓\n"
            formatted_results += f"📝 **전처리 & 요약 생성** (OpenAI GPT-3.5)\n"
            formatted_results += f"↓\n"
            formatted_results += f"🔄 **이중 저장**\n"
            formatted_results += f"├── 📖 본문 → 로컬 PostgreSQL (5432)\n"
            formatted_results += f"└── 🎯 요약+벡터 → Docker pgvector (5433)\n"
            formatted_results += f"↓\n"
            formatted_results += f"🤖 **챗봇 검색 시**\n"
            formatted_results += f"├── 🔍 Dense 검색 (벡터 유사도)\n"
            formatted_results += f"├── 🔎 Sparse 검색 (BM25 키워드)\n"
            formatted_results += f"├── 🧠 HyDE 검색 (가상 문서)\n"
            formatted_results += f"└── 🔄 RRF 통합 (최적 결과 조합)\n"
            formatted_results += f"↓\n"
            formatted_results += f"📋 **한글 응답 생성**\n\n"
            formatted_results += f"📰 **{query} 관련 뉴스 {len(results)}건**\n\n"
            
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                source = result.get('source', '출처 미상')
                published_date = result.get('published_date', '')
                url = result.get('url', '')
                
                # 제목 정리 (더 짧게)
                if len(title) > 80:
                    title = title[:80] + "..."
                
                # 날짜 포맷팅
                date_str = ""
                if published_date and isinstance(published_date, str):
                    try:
                        if 'T' in published_date:
                            date_part = published_date.split('T')[0]
                            date_str = f" ({date_part})"
                    except:
                        pass
                
                # 짧은 형식으로 표시
                formatted_results += f"**{i}. {title}**{date_str}\n"
                formatted_results += f"📰 {source}"
                
                # 링크
                if url:
                    formatted_results += f" | 🔗 [원문보기]({url})\n\n"
                else:
                    formatted_results += f"\n\n"
            
            # 하단에 안내 메시지 추가
            formatted_results += f"💡 **총 {len(results)}개 뉴스 찾음** | 상세 내용이 필요하면 '뉴스 본문도 보여줘' 라고 요청해주세요."
            
            logger.info(f"뉴스 검색 완료: {len(results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"뉴스 검색 실패: {e}")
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
            logger.info(f"최신 뉴스 조회 실행: {query}")
            
            # PgVector 서비스를 통한 최신 뉴스 조회
            actual_time_range = "24시간"
            try:
                from services.pgvector_service import PgVectorService
                pgvector_service = PgVectorService()
                # 먼저 24시간 내 뉴스를 찾고, 없으면 점진적으로 범위를 늘림
                results = pgvector_service.get_recent_articles(hours=24, limit=5)
                if not results:
                    logger.info("24시간 내 뉴스 없음, 48시간으로 확장")
                    results = pgvector_service.get_recent_articles(hours=48, limit=5)
                    actual_time_range = "48시간"
                if not results:
                    logger.info("48시간 내 뉴스 없음, 72시간으로 확장")
                    results = pgvector_service.get_recent_articles(hours=72, limit=5)  # 3일
                    actual_time_range = "3일"
                if not results:
                    logger.info("72시간 내 뉴스 없음, 7일로 확장")
                    results = pgvector_service.get_recent_articles(hours=168, limit=5)  # 7일
                    actual_time_range = "7일"
            except Exception as import_error:
                logger.error(f"PgVector 서비스 import 실패: {import_error}")
                # 기존 벡터 서비스 사용 (백업)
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
            
            # 결과 포맷팅 (새로운 이모지 형식)
            formatted_results = f"🌍 **뉴스 수집**\n"
            formatted_results += f"↓\n"
            formatted_results += f"📝 **전처리 & 요약 생성** (OpenAI GPT-3.5)\n"
            formatted_results += f"↓\n"
            formatted_results += f"🔄 **이중 저장**\n"
            formatted_results += f"├── 📖 본문 → 로컬 PostgreSQL (5432)\n"
            formatted_results += f"└── 🎯 요약+벡터 → Docker pgvector (5433)\n"
            formatted_results += f"↓\n"
            formatted_results += f"🤖 **챗봇 검색 시**\n"
            formatted_results += f"├── 🔍 Dense 검색 (벡터 유사도)\n"
            formatted_results += f"├── 🔎 Sparse 검색 (BM25 키워드)\n"
            formatted_results += f"├── 🧠 HyDE 검색 (가상 문서)\n"
            formatted_results += f"└── 🔄 RRF 통합 (최적 결과 조합)\n"
            formatted_results += f"↓\n"
            formatted_results += f"📋 **한글 응답 생성**\n\n"
            formatted_results += f"📰 **최신 암호화폐 뉴스** (최근 {actual_time_range})\n\n"
            
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                source = result.get('source', '출처 미상')
                published_date = result.get('published_date', '')
                url = result.get('url', '')
                
                # 제목 정리 (더 짧게)
                if len(title) > 80:
                    title = title[:80] + "..."
                
                # 날짜 포맷팅
                date_str = ""
                if published_date and isinstance(published_date, str):
                    try:
                        if 'T' in published_date:
                            date_part = published_date.split('T')[0]
                            date_str = f" ({date_part})"
                    except:
                        pass
                
                # 짧은 형식으로 표시
                formatted_results += f"**{i}. {title}**{date_str}\n"
                formatted_results += f"📰 {source}"
                
                # 링크
                if url:
                    formatted_results += f" | 🔗 [원문보기]({url})\n\n"
                else:
                    formatted_results += f"\n\n"
            
            # 하단에 안내 메시지 추가
            formatted_results += f"💡 **총 {len(results)}개 최신 뉴스 찾음** | 상세 내용이 필요하면 '뉴스 본문도 보여줘' 라고 요청해주세요."
            
            logger.info(f"최신 뉴스 조회 완료: {len(results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"최신 뉴스 조회 실패: {e}")
            return f"최신 뉴스 조회 중 오류가 발생했습니다: {str(e)}. 데이터베이스에 뉴스 데이터가 있는지 확인해주세요."
    
    async def _arun(self, query: str = "최신") -> str:
        """비동기 최신 뉴스 조회 실행"""
        return self._run(query)


class DetailedNewsContentTool(BaseTool):
    """상세 뉴스 내용 조회 도구"""
    
    name: str = "detailed_news_content"
    description: str = """
    뉴스의 상세 내용(본문)을 조회합니다.
    
    사용 예시:
    - "뉴스 본문도 보여줘"
    - "상세 내용"
    - "뉴스 전체 내용"
    
    입력: "본문" 또는 "상세" 등의 키워드
    출력: 최근 검색된 뉴스들의 상세 내용
    """
    
    vector_service: Any = Field(description="벡터 서비스 인스턴스")
    
    def _run(self, query: str = "본문") -> str:
        """상세 뉴스 내용 조회 실행"""
        try:
            logger.info(f"상세 뉴스 내용 조회 실행: {query}")
            
            # PgVector 서비스를 통한 최신 뉴스 조회
            try:
                from services.pgvector_service import PgVectorService
                pgvector_service = PgVectorService()
                results = pgvector_service.get_recent_articles(hours=24, limit=3)  # 3개만 상세 표시
                if not results:
                    results = pgvector_service.get_recent_articles(hours=72, limit=3)
            except Exception as import_error:
                logger.error(f"PgVector 서비스 import 실패: {import_error}")
                return "상세 뉴스 내용을 가져올 수 없습니다."
            
            if not results:
                return "표시할 상세 뉴스가 없습니다."
            
            # 결과 포맷팅 (상세 내용 포함)
            formatted_results = f"📰 **뉴스 상세 내용** ({len(results)}개)\n\n"
            
            for i, result in enumerate(results, 1):
                title = result.get('title', '제목 없음')
                content = result.get('content', '')
                summary = result.get('summary', '')
                source = result.get('source', '출처 미상')
                published_date = result.get('published_date', '')
                url = result.get('url', '')
                
                # 날짜 포맷팅
                date_str = ""
                if published_date and isinstance(published_date, str):
                    try:
                        if 'T' in published_date:
                            date_part = published_date.split('T')[0]
                            date_str = f" ({date_part})"
                    except:
                        pass
                
                formatted_results += f"## {i}. {title}{date_str}\n\n"
                formatted_results += f"**📰 출처**: {source}\n\n"
                
                # 본문 내용 (요약이 있으면 요약, 없으면 content 일부)
                if summary and summary.strip():
                    formatted_results += f"**📄 요약**:\n{summary}\n\n"
                elif content and content.strip():
                    # 본문이 너무 길면 적절히 자르기
                    if len(content) > 500:
                        content_preview = content[:500] + "..."
                    else:
                        content_preview = content
                    formatted_results += f"**📄 내용**:\n{content_preview}\n\n"
                else:
                    formatted_results += f"**📄 내용**: 본문 내용을 확인할 수 없습니다.\n\n"
                
                # 링크
                if url:
                    formatted_results += f"🔗 [**전체 기사 원문 보기**]({url})\n\n"
                
                formatted_results += "---\n\n"
            
            formatted_results += f"💡 **{len(results)}개 뉴스 상세 내용 표시 완료**"
            
            logger.info(f"상세 뉴스 내용 조회 완료: {len(results)}개 결과")
            return formatted_results
            
        except Exception as e:
            logger.error(f"상세 뉴스 내용 조회 실패: {e}")
            return f"상세 뉴스 내용 조회 중 오류가 발생했습니다: {str(e)}"
    
    async def _arun(self, query: str = "본문") -> str:
        """비동기 상세 뉴스 내용 조회 실행"""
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
