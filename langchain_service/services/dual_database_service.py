"""
이중 데이터베이스 서비스
본문 데이터: 로컬 PostgreSQL (5432)
벡터 데이터: Docker pgvector (5433)
"""

import psycopg2
from psycopg2.extras import RealDictCursor
import logging
import sys
import os
from typing import List, Dict, Any, Optional
import json
from datetime import datetime
import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

class DualDatabaseService:
    """이중 데이터베이스 관리 서비스"""
    
    def __init__(self):
        """이중 데이터베이스 서비스 초기화"""
        
        # 로컬 PostgreSQL 연결 설정 (본문 데이터용)
        self.local_db_params = {
            'host': 'localhost',
            'port': 5432,
            'database': 'postgres',  # 기본 데이터베이스
            'user': 'postgres',      # 기본 사용자
            'password': 'admin',     # 마이그레이션에서 사용한 비밀번호
            'client_encoding': 'utf8'
        }
        
        # Docker pgvector 연결 설정 (벡터 데이터용)
        self.vector_db_params = {
            'host': 'localhost',
            'port': 5433,
            'database': 'mydb',
            'user': 'myuser',
            'password': 'mypassword',
            'client_encoding': 'utf8'
        }
        
        # 임베딩 모델 초기화
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
        self.embedding_dimension = 384
        
        self.logger = logging.getLogger(__name__)
        
        # 데이터베이스 초기화
        self.init_databases()
    
    def get_local_connection(self):
        """로컬 PostgreSQL 연결"""
        try:
            conn = psycopg2.connect(**self.local_db_params)
            conn.set_client_encoding('UTF8')
            return conn
        except Exception as e:
            self.logger.error(f"Local PostgreSQL connection failed: {e}")
            raise
    
    def get_vector_connection(self):
        """Docker pgvector 연결"""
        try:
            conn = psycopg2.connect(**self.vector_db_params)
            conn.set_client_encoding('UTF8')
            return conn
        except Exception as e:
            self.logger.error(f"Vector PostgreSQL connection failed: {e}")
            raise
    
    def init_databases(self):
        """데이터베이스 초기화"""
        try:
            # 1. 로컬 PostgreSQL 초기화 (본문 데이터)
            self._init_local_database()
            
            # 2. Docker pgvector 초기화 (벡터 데이터)
            self._init_vector_database()
            
            self.logger.info("✅ 이중 데이터베이스 초기화 완료")
            
        except Exception as e:
            self.logger.error(f"❌ 이중 데이터베이스 초기화 실패: {e}")
            raise
    
    def _init_local_database(self):
        """로컬 PostgreSQL 초기화 (본문 데이터)"""
        with self.get_local_connection() as conn:
            with conn.cursor() as cur:
                # crypto_news_raw 테이블 생성 (본문 데이터)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_raw (
                        id SERIAL PRIMARY KEY,
                        title TEXT NOT NULL,
                        content TEXT NOT NULL,
                        url TEXT UNIQUE NOT NULL,
                        source TEXT,
                        published_date TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        keywords TEXT[],
                        sentiment VARCHAR(20),
                        raw_data JSONB
                    );
                """)
                
                # 인덱스 생성
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_content_url ON crypto_news_content (url);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_content_published_date ON crypto_news_content (published_date DESC);")
                
                conn.commit()
                self.logger.info("✅ 로컬 PostgreSQL 초기화 완료 (본문 데이터)")
    
    def _init_vector_database(self):
        """Docker pgvector 초기화 (벡터 데이터)"""
        with self.get_vector_connection() as conn:
            with conn.cursor() as cur:
                # pgvector 확장 활성화
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                
                # crypto_news_vectors 테이블 생성 (벡터 데이터)
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS crypto_news_vectors (
                        id SERIAL PRIMARY KEY,
                        content_id INTEGER NOT NULL,  -- crypto_news_content.id 참조
                        title TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        url TEXT NOT NULL,
                        source TEXT,
                        published_date TIMESTAMP,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        keywords TEXT[],
                        sentiment VARCHAR(20),
                        embedding vector(384)
                    );
                """)
                
                # 벡터 인덱스 생성
                cur.execute("""
                    CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_embedding 
                    ON crypto_news_vectors USING ivfflat (embedding vector_cosine_ops) 
                    WITH (lists = 100);
                """)
                
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_content_id ON crypto_news_vectors (content_id);")
                cur.execute("CREATE INDEX IF NOT EXISTS idx_crypto_news_vectors_published_date ON crypto_news_vectors (published_date DESC);")
                
                conn.commit()
                self.logger.info("✅ Docker pgvector 초기화 완료 (벡터 데이터)")
    
    def insert_news_article(self, article_data: Dict[str, Any]) -> bool:
        """뉴스 기사 이중 저장"""
        try:
            # 1. 로컬 PostgreSQL에 본문 데이터 저장
            content_id = self._insert_content_data(article_data)
            if not content_id:
                return False
            
            # 2. Docker pgvector에 벡터 데이터 저장
            return self._insert_vector_data(article_data, content_id)
            
        except Exception as e:
            self.logger.error(f"뉴스 기사 저장 실패: {e}")
            return False
    
    def _insert_content_data(self, article_data: Dict[str, Any]) -> Optional[int]:
        """로컬 PostgreSQL에 본문 데이터 저장"""
        try:
            with self.get_local_connection() as conn:
                with conn.cursor() as cur:
                    # 중복 확인
                    cur.execute("SELECT id FROM crypto_news_raw WHERE url = %s", (article_data['url'],))
                    existing = cur.fetchone()
                    if existing:
                        return existing[0]  # 기존 ID 반환
                    
                    # 날짜 처리
                    published_date = article_data.get('published_date')
                    if isinstance(published_date, str):
                        try:
                            published_date = datetime.fromisoformat(published_date.replace('Z', '+00:00'))
                        except:
                            published_date = datetime.now()
                    elif published_date is None:
                        published_date = datetime.now()
                    
                    # 본문 데이터 삽입
                    cur.execute("""
                        INSERT INTO crypto_news_raw 
                        (title, content, url, source, published_date, keywords, sentiment, raw_data)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING id
                    """, (
                        article_data.get('title', ''),
                        article_data.get('content', ''),
                        article_data['url'],
                        article_data.get('source', ''),
                        published_date,
                        article_data.get('keywords', []),
                        article_data.get('sentiment', 'neutral'),
                        json.dumps(article_data.get('raw_data', {}))
                    ))
                    
                    content_id = cur.fetchone()[0]
                    conn.commit()
                    
                    self.logger.info(f"✅ 본문 데이터 저장 완료: ID {content_id}")
                    return content_id
                    
        except Exception as e:
            self.logger.error(f"본문 데이터 저장 실패: {e}")
            return None
    
    def _insert_vector_data(self, article_data: Dict[str, Any], content_id: int) -> bool:
        """Docker pgvector에 벡터 데이터 저장"""
        try:
            with self.get_vector_connection() as conn:
                with conn.cursor() as cur:
                    # 중복 확인
                    cur.execute("SELECT id FROM crypto_news_vectors WHERE content_id = %s", (content_id,))
                    if cur.fetchone():
                        self.logger.info(f"벡터 데이터 이미 존재: content_id {content_id}")
                        return True
                    
                    # 임베딩 생성 (제목 + 요약만)
                    embedding_text = f"{article_data.get('title', '')} {article_data.get('summary', '')}"
                    embedding = self.generate_embedding(embedding_text)
                    
                    # 날짜 처리
                    published_date = article_data.get('published_date')
                    if isinstance(published_date, str):
                        try:
                            published_date = datetime.fromisoformat(published_date.replace('Z', '+00:00'))
                        except:
                            published_date = datetime.now()
                    elif published_date is None:
                        published_date = datetime.now()
                    
                    # 벡터 데이터 삽입
                    cur.execute("""
                        INSERT INTO crypto_news_vectors 
                        (content_id, title, summary, url, source, published_date, 
                         keywords, sentiment, embedding)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (
                        content_id,
                        article_data.get('title', ''),
                        article_data.get('summary', ''),
                        article_data['url'],
                        article_data.get('source', ''),
                        published_date,
                        article_data.get('keywords', []),
                        article_data.get('sentiment', 'neutral'),
                        embedding
                    ))
                    
                    conn.commit()
                    self.logger.info(f"✅ 벡터 데이터 저장 완료: content_id {content_id}")
                    return True
                    
        except Exception as e:
            self.logger.error(f"벡터 데이터 저장 실패: {e}")
            return False
    
    def generate_embedding(self, text: str) -> List[float]:
        """텍스트 임베딩 생성"""
        try:
            if not text.strip():
                return [0.0] * self.embedding_dimension
            
            embedding = self.embedding_model.encode(text)
            return embedding.tolist()
            
        except Exception as e:
            self.logger.error(f"임베딩 생성 실패: {e}")
            return [0.0] * self.embedding_dimension
    
    def search_similar_articles(self, query: str, limit: int = 10, similarity_threshold: float = 0.3) -> List[Dict[str, Any]]:
        """유사한 기사 검색 (벡터 검색 + 본문 조회)"""
        try:
            # 쿼리 임베딩 생성
            query_embedding = self.generate_embedding(query)
            
            # 벡터 검색
            with self.get_vector_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    # 배열을 문자열로 변환
                    embedding_str = '[' + ','.join(map(str, query_embedding)) + ']'
                    
                    cur.execute("""
                        SELECT content_id, title, summary, url, source, published_date, 
                               keywords, sentiment, created_at,
                               1 - (embedding <=> %s::vector) as similarity
                        FROM crypto_news_vectors
                        WHERE 1 - (embedding <=> %s::vector) > %s
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s
                    """, (embedding_str, embedding_str, similarity_threshold, embedding_str, limit))
                    
                    vector_results = cur.fetchall()
            
            # 본문 데이터 조회 및 결합
            results = []
            if vector_results:
                content_ids = [row['content_id'] for row in vector_results]
                
                with self.get_local_connection() as conn:
                    with conn.cursor(cursor_factory=RealDictCursor) as cur:
                        cur.execute("""
                            SELECT id, content
                            FROM crypto_news_raw
                            WHERE id = ANY(%s)
                        """, (content_ids,))
                        
                        content_data = {row['id']: row['content'] for row in cur.fetchall()}
                
                # 결과 결합
                for vector_row in vector_results:
                    result = dict(vector_row)
                    content_id = vector_row['content_id']
                    result['content'] = content_data.get(content_id, '')
                    results.append(result)
            
            return results
            
        except Exception as e:
            self.logger.error(f"유사 기사 검색 실패: {e}")
            return []
    
    def search_by_embedding(self, embedding: List[float], limit: int = 10, similarity_threshold: float = 0.3) -> List[Dict[str, Any]]:
        """임베딩 벡터로 직접 검색 (벡터 검색 + 본문 조회)"""
        try:
            # 벡터 검색
            with self.get_vector_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    # 배열을 문자열로 변환
                    embedding_str = '[' + ','.join(map(str, embedding)) + ']'
                    
                    cur.execute("""
                        SELECT content_id, title, summary, url, source, published_date, 
                               keywords, sentiment, created_at,
                               1 - (embedding <=> %s::vector) as similarity
                        FROM crypto_news_vectors
                        WHERE 1 - (embedding <=> %s::vector) > %s
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s
                    """, (embedding_str, embedding_str, similarity_threshold, embedding_str, limit))
                    
                    vector_results = cur.fetchall()
            
            # 본문 데이터 조회 및 결합
            results = []
            if vector_results:
                content_ids = [row['content_id'] for row in vector_results]
                
                with self.get_local_connection() as conn:
                    with conn.cursor(cursor_factory=RealDictCursor) as cur:
                        cur.execute("""
                            SELECT id, content
                            FROM crypto_news_raw
                            WHERE id = ANY(%s)
                        """, (content_ids,))
                        
                        content_data = {row['id']: row['content'] for row in cur.fetchall()}
                
                # 결과 결합
                for vector_row in vector_results:
                    result = dict(vector_row)
                    content_id = vector_row['content_id']
                    result['content'] = content_data.get(content_id, '')
                    results.append(result)
            
            return results
            
        except Exception as e:
            self.logger.error(f"임베딩 검색 실패: {e}")
            return []
    
    def get_article_with_content(self, content_id: int) -> Optional[Dict[str, Any]]:
        """ID로 전체 기사 조회 (본문 + 벡터 데이터)"""
        try:
            # 벡터 데이터 조회
            with self.get_vector_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT content_id, title, summary, url, source, published_date, 
                               keywords, sentiment, created_at
                        FROM crypto_news_vectors
                        WHERE content_id = %s
                    """, (content_id,))
                    
                    vector_data = cur.fetchone()
            
            if not vector_data:
                return None
            
            # 본문 데이터 조회
            with self.get_local_connection() as conn:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT content, raw_data
                        FROM crypto_news_content
                        WHERE id = %s
                    """, (content_id,))
                    
                    content_data = cur.fetchone()
            
            # 결과 결합
            if content_data:
                result = dict(vector_data)
                result['content'] = content_data['content']
                result['raw_data'] = content_data['raw_data']
                return result
            
            return dict(vector_data)
            
        except Exception as e:
            self.logger.error(f"기사 조회 실패: {e}")
            return None
    
    def get_statistics(self) -> Dict[str, Any]:
        """통계 정보 조회"""
        try:
            stats = {}
            
            # 로컬 PostgreSQL 통계
            with self.get_local_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM crypto_news_raw")
                    stats['content_articles'] = cur.fetchone()[0]
            
            # Docker pgvector 통계
            with self.get_vector_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM crypto_news_vectors")
                    stats['vector_articles'] = cur.fetchone()[0]
            
            return stats
            
        except Exception as e:
            self.logger.error(f"통계 조회 실패: {e}")
            return {}
    
    def batch_insert_articles(self, articles: List[Dict[str, Any]]) -> int:
        """뉴스 기사 배치 이중 저장"""
        success_count = 0
        
        for article in articles:
            try:
                if self.insert_news_article(article):
                    success_count += 1
                    
            except Exception as e:
                self.logger.error(f"기사 저장 실패 ({article.get('url', 'unknown')}): {e}")
                continue
        
        self.logger.info(f"배치 저장 완료: {success_count}/{len(articles)}개")
        return success_count