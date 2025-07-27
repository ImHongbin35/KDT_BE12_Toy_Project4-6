"""
벡터 데이터베이스 서비스
기존 vector_db.py와 crypto_test.py 코드를 활용하여 구현
"""

import os
import asyncio
import logging
from typing import List, Dict, Optional
import psycopg2
from psycopg2.extras import RealDictCursor
import google.generativeai as genai

logger = logging.getLogger(__name__)

class VectorService:
    """벡터 데이터베이스 서비스 클래스"""
    
    def __init__(self):
        """초기화"""
        self.db_config = {
            'host': os.getenv('DB_HOST', 'localhost'),
            'port': int(os.getenv('DB_PORT', 5433)),
            'user': os.getenv('DB_USER', 'myuser'),
            'password': os.getenv('DB_PASSWORD', 'mypassword'),
            'dbname': os.getenv('DB_NAME', 'mydb'),
            'client_encoding': 'UTF8',
            'options': '-c client_encoding=UTF8'
        }
        
        # Google Gemini 클라이언트 초기화
        self.gemini_client = None
        if os.getenv('GEMINI_API_KEY'):
            import google.generativeai as genai
            genai.configure(api_key=os.getenv('GEMINI_API_KEY'))
            self.gemini_client = genai.GenerativeModel('gemini-pro')
            logger.info("✅ Google Gemini 클라이언트 초기화 완료")
        else:
            logger.error("❌ GEMINI_API_KEY가 설정되지 않았습니다")
    
    async def initialize(self):
        """서비스 초기화"""
        try:
            logger.info("🔧 벡터 서비스 초기화 중...")
            
            # 데이터베이스 연결 테스트
            await self._test_db_connection()
            
            # pgvector 확장 확인
            await self._check_pgvector_extension()
            
            logger.info("✅ 벡터 서비스 초기화 완료")
            
        except Exception as e:
            logger.error(f"❌ 벡터 서비스 초기화 실패: {e}")
            raise
    
    async def _test_db_connection(self):
        """데이터베이스 연결 테스트"""
        try:
            conn = psycopg2.connect(**self.db_config)
            conn.set_client_encoding('UTF8')
            cur = conn.cursor()
            cur.execute("SELECT 1;")  # 간단한 쿼리로 변경
            result = cur.fetchone()[0]
            cur.close()
            conn.close()
            
            logger.info(f"🐘 PostgreSQL 연결 성공: DB 응답 {result}")
            
        except Exception as e:
            logger.error(f"❌ 데이터베이스 연결 실패: {e}")
            raise
    
    async def _check_pgvector_extension(self):
        """pgvector 확장 확인"""
        try:
            conn = psycopg2.connect(**self.db_config)
            conn.set_client_encoding('UTF8')
            cur = conn.cursor()
            
            # pgvector 확장 확인
            cur.execute("SELECT * FROM pg_extension WHERE extname='vector';")
            result = cur.fetchone()
            
            if result:
                logger.info("✅ pgvector 확장 확인됨")
            else:
                logger.warning("⚠️ pgvector 확장이 설치되지 않았습니다")
            
            cur.close()
            conn.close()
            
        except Exception as e:
            logger.error(f"❌ pgvector 확장 확인 실패: {e}")
            raise
    
    async def vector_search(self, query: str, limit: int = 5) -> List[Dict]:
        """
        벡터 유사도 검색 (기존 crypto_test.py 코드 활용)
        
        Args:
            query: 검색 쿼리
            limit: 결과 개수 제한
            
        Returns:
            검색 결과 리스트
        """
        try:
            logger.debug(f"🔍 벡터 검색 실행: {query}")
            
            if not self.openai_client:
                raise ValueError("OpenAI 클라이언트가 초기화되지 않았습니다")
            
            # 쿼리 임베딩 생성
            response = self.openai_client.embeddings.create(
                model="text-embedding-ada-002",
                input=query
            )
            query_embedding = response.data[0].embedding
            
            # 임베딩을 문자열로 변환
            embedding_str = '[' + ','.join(map(str, query_embedding)) + ']'
            
            # 데이터베이스에서 유사도 검색
            conn = psycopg2.connect(**self.db_config)
            cur = conn.cursor(cursor_factory=RealDictCursor)
            
            cur.execute("""
                SELECT id, title, content, source, published_date,
                       1 - (embedding <=> %s::vector) as similarity
                FROM crypto_news 
                WHERE embedding IS NOT NULL
                ORDER BY embedding <=> %s::vector
                LIMIT %s;
            """, (embedding_str, embedding_str, limit))
            
            results = cur.fetchall()
            cur.close()
            conn.close()
            
            # 결과를 딕셔너리 리스트로 변환
            search_results = []
            for result in results:
                search_results.append({
                    'id': result['id'],
                    'title': result['title'],
                    'content': result['content'],
                    'source': result['source'],
                    'published_date': result['published_date'].isoformat() if result['published_date'] else None,
                    'similarity': float(result['similarity'])
                })
            
            logger.debug(f"✅ 벡터 검색 완료: {len(search_results)}개 결과")
            return search_results
            
        except Exception as e:
            logger.error(f"❌ 벡터 검색 실패: {e}")
            return []
    
    async def get_latest_news(self, limit: int = 10) -> List[Dict]:
        """
        최신 뉴스 조회
        
        Args:
            limit: 결과 개수 제한
            
        Returns:
            최신 뉴스 리스트
        """
        try:
            logger.debug(f"📰 최신 뉴스 조회: {limit}개")
            
            conn = psycopg2.connect(**self.db_config)
            cur = conn.cursor(cursor_factory=RealDictCursor)
            
            cur.execute("""
                SELECT id, title, content, source, published_date, created_at
                FROM crypto_news 
                ORDER BY created_at DESC
                LIMIT %s;
            """, (limit,))
            
            results = cur.fetchall()
            cur.close()
            conn.close()
            
            # 결과를 딕셔너리 리스트로 변환
            news_results = []
            for result in results:
                news_results.append({
                    'id': result['id'],
                    'title': result['title'],
                    'content': result['content'],
                    'source': result['source'],
                    'published_date': result['published_date'].isoformat() if result['published_date'] else None,
                    'created_at': result['created_at'].isoformat() if result['created_at'] else None
                })
            
            logger.debug(f"✅ 최신 뉴스 조회 완료: {len(news_results)}개")
            return news_results
            
        except Exception as e:
            logger.error(f"❌ 최신 뉴스 조회 실패: {e}")
            return []
    
    async def get_database_stats(self) -> Dict:
        """
        데이터베이스 통계 정보 조회
        
        Returns:
            데이터베이스 통계 딕셔너리
        """
        try:
            conn = psycopg2.connect(**self.db_config)
            cur = conn.cursor(cursor_factory=RealDictCursor)
            
            # 전체 뉴스 개수와 임베딩 통계
            cur.execute("""
                SELECT 
                    COUNT(*) as total_news,
                    COUNT(embedding) as news_with_embedding,
                    COUNT(*) - COUNT(embedding) as news_without_embedding
                FROM crypto_news;
            """)
            stats = cur.fetchone()
            
            cur.close()
            conn.close()
            
            result = {
                'total_news': stats['total_news'],
                'news_with_embedding': stats['news_with_embedding'],
                'news_without_embedding': stats['news_without_embedding'],
                'embedding_coverage': round(stats['news_with_embedding'] / max(stats['total_news'], 1) * 100, 2)
            }
            
            logger.debug(f"📊 데이터베이스 통계: {result}")
            return result
            
        except Exception as e:
            logger.error(f"❌ 데이터베이스 통계 조회 실패: {e}")
            return {}
    
    async def health_check(self) -> bool:
        """
        서비스 상태 확인
        
        Returns:
            서비스 정상 여부
        """
        try:
            # 데이터베이스 연결 확인
            conn = psycopg2.connect(**self.db_config)
            conn.set_client_encoding('UTF8')
            cur = conn.cursor()
            cur.execute("SELECT 1;")
            cur.fetchone()
            cur.close()
            conn.close()
            
            # OpenAI 클라이언트 확인
            if not self.openai_client:
                return False
            
            logger.debug("✅ 벡터 서비스 상태 정상")
            return True
            
        except Exception as e:
            logger.error(f"❌ 벡터 서비스 상태 확인 실패: {e}")
            return False
