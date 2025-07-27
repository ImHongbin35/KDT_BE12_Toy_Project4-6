"""
뉴스 크롤링 스케줄러
오전 10시, 오후 6시에 각각 10개씩 뉴스 수집
"""

import schedule
import time
import logging
import sys
import os
from datetime import datetime, timedelta
from typing import Optional
import threading
import signal
from pathlib import Path

# 프로젝트 루트 경로 추가
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

from services.news_collector import NewsCollector
from services.pgvector_service import PgVectorService

class NewsScheduler:
    def __init__(self, 
                 newsdata_api_key: Optional[str] = None,
                 max_articles_per_run: int = 10,
                 cleanup_months: int = 6):
        """
        뉴스 스케줄러 초기화
        
        Args:
            newsdata_api_key: NewsData.io API 키
            max_articles_per_run: 한 번에 수집할 최대 뉴스 개수
            cleanup_months: 데이터 보관 기간 (개월)
        """
        self.logger = self._setup_logging()
        self.max_articles = max_articles_per_run
        self.cleanup_months = cleanup_months
        self.running = False
        self.scheduler_thread = None
        
        # 뉴스 수집기 초기화
        try:
            self.news_collector = NewsCollector(newsdata_api_key=newsdata_api_key)
            self.pgvector_service = PgVectorService()
            self.logger.info("뉴스 스케줄러 초기화 완료")
        except Exception as e:
            self.logger.error(f"뉴스 스케줄러 초기화 실패: {e}")
            raise
        
        # 스케줄 설정
        self._setup_schedule()
        
    def _setup_logging(self) -> logging.Logger:
        """로깅 설정"""
        logger = logging.getLogger('news_scheduler')
        logger.setLevel(logging.INFO)
        
        if not logger.handlers:
            # 파일 핸들러
            log_dir = Path(__file__).parent.parent / 'logs'
            log_dir.mkdir(exist_ok=True)
            
            file_handler = logging.FileHandler(
                log_dir / 'news_scheduler.log', 
                encoding='utf-8'
            )
            file_handler.setLevel(logging.INFO)
            
            # 콘솔 핸들러
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            
            # 포맷터
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            file_handler.setFormatter(formatter)
            console_handler.setFormatter(formatter)
            
            logger.addHandler(file_handler)
            logger.addHandler(console_handler)
        
        return logger
    
    def _setup_schedule(self):
        """스케줄 설정"""
        # 오전 10시에 뉴스 수집
        schedule.every().day.at("10:00").do(
            self._collect_news_job, 
            session_name="morning"
        )
        
        # 오후 6시에 뉴스 수집
        schedule.every().day.at("18:00").do(
            self._collect_news_job, 
            session_name="evening"
        )
        
        # 매일 새벽 2시에 오래된 데이터 정리
        schedule.every().day.at("02:00").do(self._cleanup_old_data)
        
        self.logger.info("스케줄 설정 완료: 오전 10시, 오후 6시 뉴스 수집, 새벽 2시 데이터 정리")
    
    def _collect_news_job(self, session_name: str):
        """스케줄된 뉴스 수집 작업"""
        try:
            self.logger.info(f"📰 {session_name} 뉴스 수집 시작")
            
            # API 연결 테스트
            api_status = self.news_collector.test_apis()
            if not api_status.get('newsdata_io', False):
                self.logger.error("NewsData.io API 연결 실패, 수집 건너뜀")
                return
            
            # 뉴스 수집 (지난 12시간 내 뉴스)
            articles = self.news_collector.collect_crypto_news(
                limit=self.max_articles,
                hours_back=12,  # 12시간 내 뉴스
                languages=['en']
            )
            
            if not articles:
                self.logger.warning(f"{session_name} 세션에서 수집된 뉴스 없음")
                return
            
            # 데이터베이스에 저장
            saved_count = 0
            for article in articles:
                try:
                    # ProcessedArticle을 딕셔너리로 변환
                    article_dict = {
                        'title': article.title,
                        'content': article.content,
                        'summary': article.summary,
                        'url': article.url,
                        'source': article.source,
                        'published_date': article.published_date,
                        'keywords': article.keywords,
                        'sentiment': article.sentiment,
                        'raw_data': article.raw_data or {}
                    }
                    
                    success = self.pgvector_service.insert_article(**article_dict)
                    if success:
                        saved_count += 1
                        
                except Exception as e:
                    self.logger.error(f"기사 저장 실패: {e}")
                    continue
            
            # 수집 통계
            stats = self.news_collector.get_collection_stats()
            
            self.logger.info(
                f"✅ {session_name} 뉴스 수집 완료 - "
                f"수집: {len(articles)}개, 저장: {saved_count}개, "
                f"중복 제거: {stats.get('duplicates_filtered', 0)}개"
            )
            
        except Exception as e:
            self.logger.error(f"❌ {session_name} 뉴스 수집 실패: {e}")
    
    def _cleanup_old_data(self):
        """오래된 데이터 정리 (6개월 이상)"""
        try:
            self.logger.info("🗑️ 오래된 데이터 정리 시작")
            
            # 6개월 전 날짜 계산
            cutoff_date = datetime.now() - timedelta(days=self.cleanup_months * 30)
            
            with self.pgvector_service.get_connection() as conn:
                with conn.cursor() as cur:
                    # 삭제할 데이터 개수 확인
                    cur.execute("""
                        SELECT COUNT(*) FROM crypto_news 
                        WHERE created_at < %s
                    """, (cutoff_date,))
                    
                    old_count = cur.fetchone()[0]
                    
                    if old_count > 0:
                        # 오래된 데이터 삭제
                        cur.execute("""
                            DELETE FROM crypto_news 
                            WHERE created_at < %s
                        """, (cutoff_date,))
                        
                        conn.commit()
                        self.logger.info(f"✅ {old_count}개의 오래된 뉴스 삭제 완료 ({cutoff_date.date()} 이전)")
                    else:
                        self.logger.info("삭제할 오래된 데이터 없음")
                        
        except Exception as e:
            self.logger.error(f"❌ 데이터 정리 실패: {e}")
    
    def start(self):
        """스케줄러 시작"""
        if self.running:
            self.logger.warning("스케줄러가 이미 실행 중입니다")
            return
        
        self.running = True
        
        def run_scheduler():
            self.logger.info("🚀 뉴스 스케줄러 시작")
            while self.running:
                try:
                    schedule.run_pending()
                    time.sleep(60)  # 1분마다 체크
                except Exception as e:
                    self.logger.error(f"스케줄러 실행 오류: {e}")
                    time.sleep(60)
        
        self.scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
        self.scheduler_thread.start()
        
        self.logger.info("뉴스 스케줄러가 백그라운드에서 시작되었습니다")
    
    def stop(self):
        """스케줄러 중지"""
        if not self.running:
            return
        
        self.running = False
        if self.scheduler_thread:
            self.scheduler_thread.join(timeout=5)
        
        self.logger.info("🛑 뉴스 스케줄러 중지")
    
    def run_manual_collection(self, session_name: str = "manual"):
        """수동 뉴스 수집 실행"""
        self.logger.info(f"수동 뉴스 수집 실행: {session_name}")
        self._collect_news_job(session_name)
    
    def get_next_run_times(self):
        """다음 실행 시간들 조회"""
        jobs = schedule.jobs
        next_runs = []
        
        for job in jobs:
            next_run = job.next_run
            if next_run:
                next_runs.append({
                    'job': str(job.job_func.__name__),
                    'next_run': next_run.isoformat(),
                    'tags': list(job.tags) if hasattr(job, 'tags') else []
                })
        
        return sorted(next_runs, key=lambda x: x['next_run'])
    
    def get_collection_statistics(self):
        """수집 통계 조회"""
        try:
            with self.pgvector_service.get_connection() as conn:
                with conn.cursor() as cur:
                    # 전체 뉴스 개수
                    cur.execute("SELECT COUNT(*) FROM crypto_news")
                    total_count = cur.fetchone()[0]
                    
                    # 오늘 수집된 뉴스
                    cur.execute("""
                        SELECT COUNT(*) FROM crypto_news 
                        WHERE DATE(created_at) = CURRENT_DATE
                    """)
                    today_count = cur.fetchone()[0]
                    
                    # 이번 주 수집된 뉴스
                    cur.execute("""
                        SELECT COUNT(*) FROM crypto_news 
                        WHERE created_at >= DATE_TRUNC('week', CURRENT_DATE)
                    """)
                    week_count = cur.fetchone()[0]
                    
                    # 가장 오래된/최신 뉴스 날짜
                    cur.execute("""
                        SELECT 
                            MIN(created_at) as oldest,
                            MAX(created_at) as newest
                        FROM crypto_news
                    """)
                    date_range = cur.fetchone()
                    
                    return {
                        'total_articles': total_count,
                        'today_articles': today_count,
                        'week_articles': week_count,
                        'oldest_article': date_range[0].isoformat() if date_range[0] else None,
                        'newest_article': date_range[1].isoformat() if date_range[1] else None,
                        'retention_months': self.cleanup_months
                    }
                    
        except Exception as e:
            self.logger.error(f"통계 조회 실패: {e}")
            return {}

def signal_handler(signum, frame):
    """시그널 핸들러 (Ctrl+C 처리)"""
    print("\n프로그램을 종료합니다...")
    if 'scheduler' in globals():
        scheduler.stop()
    sys.exit(0)

if __name__ == "__main__":
    # 환경변수에서 API 키 가져오기
    api_key = os.getenv('NEWSDATA_API_KEY')
    
    if not api_key:
        print("❌ NEWSDATA_API_KEY 환경변수를 설정해주세요")
        print("export NEWSDATA_API_KEY=\"your-api-key-here\"")
        sys.exit(1)
    
    # 시그널 핸들러 등록
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # 스케줄러 시작
        scheduler = NewsScheduler(
            newsdata_api_key=api_key,
            max_articles_per_run=10,
            cleanup_months=6
        )
        
        # 초기 상태 출력
        print("📊 뉴스 스케줄러 상태:")
        stats = scheduler.get_collection_statistics()
        for key, value in stats.items():
            print(f"  {key}: {value}")
        
        print("\n⏰ 다음 실행 일정:")
        next_runs = scheduler.get_next_run_times()
        for run in next_runs:
            print(f"  {run['job']}: {run['next_run']}")
        
        scheduler.start()
        
        print("\n🔄 스케줄러가 실행 중입니다...")
        print("- 오전 10시: 뉴스 10개 수집")
        print("- 오후 6시: 뉴스 10개 수집") 
        print("- 새벽 2시: 오래된 데이터 정리")
        print("Ctrl+C로 종료")
        
        # 메인 스레드 유지
        while True:
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n사용자에 의해 중단되었습니다")
    except Exception as e:
        print(f"❌ 오류: {e}")
    finally:
        if 'scheduler' in locals():
            scheduler.stop()