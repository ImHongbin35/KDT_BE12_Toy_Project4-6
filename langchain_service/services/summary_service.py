"""
요약 처리 전용 서비스 클래스
RDB에서 본문을 읽어서 요약을 생성하고 PgVector에 저장
"""

import logging
import sys
import os
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta

# .env 파일 로드
from dotenv import load_dotenv
load_dotenv()

# Windows 콘솔 UTF-8 설정
if sys.platform == "win32":
    os.environ['PYTHONIOENCODING'] = 'utf-8'

from .dual_db_service import DualDatabaseService
from .news_preprocessor import NewsPreprocessor

class SummaryService:
    def __init__(self, 
                 # PgVector (요약 저장용)
                 pgvector_host: str = "localhost", 
                 pgvector_port: int = 5433,
                 pgvector_database: str = "mydb",
                 pgvector_user: str = "myuser", 
                 pgvector_password: str = "mypassword",
                 # PostgreSQL (본문 저장용)
                 postgres_host: str = "localhost",
                 postgres_port: int = 5432,
                 postgres_database: str = "postgres",
                 postgres_user: str = "postgres",
                 postgres_password: str = "admin",
                 # OpenAI API 키
                 openai_api_key: str = None):
        """요약 서비스 초기화"""
        
        self.logger = logging.getLogger(__name__)
        
        # 데이터베이스 서비스 초기화
        self.dual_db_service = DualDatabaseService(
            pgvector_host=pgvector_host,
            pgvector_port=pgvector_port, 
            pgvector_database=pgvector_database,
            pgvector_user=pgvector_user,
            pgvector_password=pgvector_password,
            postgres_host=postgres_host,
            postgres_port=postgres_port,
            postgres_database=postgres_database,
            postgres_user=postgres_user,
            postgres_password=postgres_password
        )
        
        # 전처리기 초기화 (요약 생성용)
        self.preprocessor = NewsPreprocessor(openai_api_key=openai_api_key)
        
        self.logger.info("SummaryService initialized successfully")
    
    def process_single_article(self, url: str) -> bool:
        """단일 기사의 요약 처리"""
        try:
            # 1. RDB에서 본문 조회
            content_data = self.dual_db_service.get_article_content(url)
            if not content_data:
                self.logger.error(f"Content not found for URL: {url}")
                return False
            
            # 2. 요약 생성
            summary_data = self.preprocessor.generate_summary_from_content(
                content_data.get('content', ''),
                content_data.get('title', '')
            )
            
            # 3. PgVector에 요약 저장
            success = self.dual_db_service.insert_summary_with_embedding(url, summary_data)
            
            if success:
                self.logger.info(f"Summary processed successfully: {content_data.get('title', '')[:50]}...")
            else:
                self.logger.error(f"Failed to process summary: {content_data.get('title', '')[:50]}...")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Error processing summary for {url}: {e}")
            return False
    
    def process_unsummarized_articles(self, limit: int = 100) -> Dict[str, Any]:
        """요약이 없는 기사들을 일괄 처리"""
        start_time = datetime.now()
        results = {
            'start_time': start_time.isoformat(),
            'processed_count': 0,
            'success_count': 0,
            'failed_count': 0,
            'errors': [],
            'duration_seconds': 0
        }
        
        try:
            self.logger.info("요약이 없는 기사들 처리 시작")
            
            # 요약이 없는 기사 URL들 조회
            unsummarized_urls = self.get_unsummarized_article_urls(limit)
            results['processed_count'] = len(unsummarized_urls)
            
            if not unsummarized_urls:
                self.logger.info("요약이 필요한 기사가 없습니다")
                return results
            
            self.logger.info(f"총 {len(unsummarized_urls)}개 기사의 요약 처리 시작")
            
            # 각 기사 처리
            success_count = 0
            for i, url in enumerate(unsummarized_urls):
                try:
                    if self.process_single_article(url):
                        success_count += 1
                    else:
                        results['errors'].append(f"Failed to process: {url}")
                    
                    if (i + 1) % 10 == 0:
                        self.logger.info(f"요약 처리 진행률: {i + 1}/{len(unsummarized_urls)}")
                        
                except Exception as e:
                    error_msg = f"Error processing {url}: {e}"
                    self.logger.error(error_msg)
                    results['errors'].append(error_msg)
                    continue
            
            results['success_count'] = success_count
            results['failed_count'] = len(unsummarized_urls) - success_count
            
            # 완료 처리
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            results['duration_seconds'] = duration
            results['end_time'] = end_time.isoformat()
            
            self.logger.info("=" * 50)
            self.logger.info("요약 처리 완료")
            self.logger.info(f"실행 시간: {duration:.2f}초")
            self.logger.info(f"처리 대상: {results['processed_count']}개")
            self.logger.info(f"성공: {results['success_count']}개")
            self.logger.info(f"실패: {results['failed_count']}개")
            if results['errors']:
                self.logger.info(f"오류: {len(results['errors'])}개")
            self.logger.info("=" * 50)
            
        except Exception as e:
            error_msg = f"요약 처리 중 오류 발생: {e}"
            self.logger.error(error_msg)
            results['errors'].append(error_msg)
            raise
        
        return results
    
    def get_unsummarized_article_urls(self, limit: int = 100) -> List[str]:
        """요약이 없는 기사 URL들 조회"""
        try:
            # PostgreSQL에는 있지만 PgVector에는 없는 기사들 찾기
            with self.dual_db_service.get_postgres_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT DISTINCT c.url
                        FROM crypto_news_content c
                        LEFT JOIN (
                            SELECT url FROM crypto_news_summary
                        ) s ON c.url = s.url
                        WHERE s.url IS NULL
                        ORDER BY c.created_at DESC
                        LIMIT %s
                    """, (limit,))
                    
                    results = cur.fetchall()
                    urls = [row[0] for row in results]
                    
                    self.logger.info(f"Found {len(urls)} articles without summaries")
                    return urls
                    
        except Exception as e:
            # PostgreSQL 연결 실패시 백업 DB 사용
            self.logger.warning(f"PostgreSQL 조회 실패, 백업 DB 사용: {e}")
            try:
                import psycopg2
                backup_conn = psycopg2.connect(**self.dual_db_service.backup_postgres_params)
                with backup_conn:
                    with backup_conn.cursor() as cur:
                        cur.execute("""
                            SELECT DISTINCT c.url
                            FROM crypto_news_content c
                            LEFT JOIN (
                                SELECT url FROM crypto_news_summary
                            ) s ON c.url = s.url
                            WHERE s.url IS NULL
                            ORDER BY c.created_at DESC
                            LIMIT %s
                        """, (limit,))
                        
                        results = cur.fetchall()
                        urls = [row[0] for row in results]
                        
                        self.logger.info(f"Found {len(urls)} articles without summaries (backup DB)")
                        return urls
                backup_conn.close()
                        
            except Exception as backup_error:
                self.logger.error(f"백업 DB 조회도 실패: {backup_error}")
                return []
    
    def process_recent_articles(self, hours: int = 24) -> Dict[str, Any]:
        """최근 N시간 내 기사들의 요약 처리"""
        self.logger.info(f"최근 {hours}시간 내 기사들의 요약 처리 시작")
        
        try:
            # 최근 기사 URL들 조회
            cutoff_time = datetime.now() - timedelta(hours=hours)
            
            with self.dual_db_service.get_postgres_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("""
                        SELECT DISTINCT c.url
                        FROM crypto_news_content c
                        LEFT JOIN crypto_news_summary s ON c.url = s.url
                        WHERE c.created_at >= %s AND s.url IS NULL
                        ORDER BY c.created_at DESC
                    """, (cutoff_time,))
                    
                    results = cur.fetchall()
                    recent_urls = [row[0] for row in results]
            
            if not recent_urls:
                return {
                    'processed_count': 0,
                    'success_count': 0,
                    'failed_count': 0,
                    'message': f'최근 {hours}시간 내 요약이 필요한 기사가 없습니다'
                }
            
            # 처리 실행
            results = {'processed_count': len(recent_urls), 'success_count': 0, 'failed_count': 0, 'errors': []}
            
            for url in recent_urls:
                if self.process_single_article(url):
                    results['success_count'] += 1
                else:
                    results['failed_count'] += 1
            
            return results
            
        except Exception as e:
            self.logger.error(f"최근 기사 요약 처리 중 오류: {e}")
            return {'error': str(e)}
    
    def get_summary_statistics(self) -> Dict[str, Any]:
        """요약 처리 통계 조회"""
        try:
            stats = self.dual_db_service.get_statistics()
            
            # 요약이 없는 기사 수 계산
            unsummarized_count = len(self.get_unsummarized_article_urls(1000))
            
            stats['unsummarized_count'] = unsummarized_count
            stats['summary_coverage'] = (
                stats.get('summary_count', 0) / max(stats.get('content_count', 1), 1) * 100
            )
            
            return stats
            
        except Exception as e:
            self.logger.error(f"통계 조회 실패: {e}")
            return {'error': str(e)}

# 사용 예시
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='요약 처리 서비스')
    parser.add_argument('--process-all', action='store_true', help='모든 미요약 기사 처리')
    parser.add_argument('--recent', type=int, help='최근 N시간 기사 처리')
    parser.add_argument('--url', type=str, help='특정 URL 기사 처리')
    parser.add_argument('--stats', action='store_true', help='통계 조회')
    parser.add_argument('--limit', type=int, default=100, help='처리할 기사 수 제한')
    
    args = parser.parse_args()
    
    # 로깅 설정
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    try:
        service = SummaryService()
        
        if args.stats:
            stats = service.get_summary_statistics()
            print("요약 처리 통계:")
            for key, value in stats.items():
                print(f"  {key}: {value}")
                
        elif args.url:
            success = service.process_single_article(args.url)
            print(f"URL 처리 결과: {'성공' if success else '실패'}")
            
        elif args.recent:
            results = service.process_recent_articles(args.recent)
            print(f"최근 {args.recent}시간 기사 처리 결과:")
            print(f"  처리: {results.get('processed_count', 0)}개")
            print(f"  성공: {results.get('success_count', 0)}개")
            print(f"  실패: {results.get('failed_count', 0)}개")
            
        elif args.process_all:
            results = service.process_unsummarized_articles(args.limit)
            print("전체 미요약 기사 처리 완료")
            
        else:
            print("처리할 작업을 선택해주세요. --help로 옵션을 확인하세요.")
            
    except KeyboardInterrupt:
        print("\n처리가 사용자에 의해 중단되었습니다.")
    except Exception as e:
        print(f"처리 중 오류 발생: {e}")