#!/usr/bin/env python3
"""
뉴스 데이터 삭제 스크립트
두 데이터베이스의 뉴스 테이블을 모두 비웁니다.
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from langchain_service.services.dual_db_service import DualDatabaseService
import logging

def setup_logging():
    """로깅 설정"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

def clear_all_news_data():
    """모든 뉴스 데이터 삭제"""
    setup_logging()
    logger = logging.getLogger(__name__)
    
    try:
        # OpenAI API 키 임시 설정 (삭제 작업에는 불필요)
        os.environ['OPENAI_API_KEY'] = 'dummy_key_for_deletion'
        
        # 데이터베이스 서비스 초기화
        db_service = DualDatabaseService()
        
        print("⚠️  경고: 모든 뉴스 데이터를 삭제합니다!")
        print("계속하려면 'yes'를 입력하세요: ", end="")
        
        confirm = input().strip().lower()
        if confirm != 'yes':
            print("❌ 취소되었습니다.")
            return
        
        # PostgreSQL 테이블 삭제
        print("\n🗑️  PostgreSQL 뉴스 본문 데이터 삭제 중...")
        try:
            with db_service.get_postgres_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM crypto_news_content")
                    content_count = cur.fetchone()[0]
                    
                    cur.execute("DELETE FROM crypto_news_content")
                    conn.commit()
                    
                    logger.info(f"PostgreSQL에서 {content_count}개 기사 삭제 완료")
                    print(f"✅ PostgreSQL: {content_count}개 기사 삭제 완료")
        except Exception as e:
            logger.error(f"PostgreSQL 삭제 실패: {e}")
            print(f"❌ PostgreSQL 삭제 실패: {e}")
        
        # PgVector 테이블 삭제
        print("\n🗑️  PgVector 뉴스 요약 데이터 삭제 중...")
        try:
            with db_service.get_pgvector_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM crypto_news_summary")
                    summary_count = cur.fetchone()[0]
                    
                    cur.execute("DELETE FROM crypto_news_summary")
                    conn.commit()
                    
                    logger.info(f"PgVector에서 {summary_count}개 요약 삭제 완료")
                    print(f"✅ PgVector: {summary_count}개 요약 삭제 완료")
        except Exception as e:
            logger.error(f"PgVector 삭제 실패: {e}")
            print(f"❌ PgVector 삭제 실패: {e}")
        
        print("\n🎉 모든 뉴스 데이터 삭제 완료!")
        print("새로운 크롤링을 시작할 수 있습니다.")
        
    except Exception as e:
        logger.error(f"데이터 삭제 중 오류: {e}")
        print(f"❌ 오류 발생: {e}")
        return 1
    
    return 0

def clear_content_only():
    """본문 데이터만 삭제 (PostgreSQL)"""
    setup_logging()
    logger = logging.getLogger(__name__)
    
    try:
        # OpenAI API 키 임시 설정
        os.environ['OPENAI_API_KEY'] = 'dummy_key_for_deletion'
        db_service = DualDatabaseService()
        
        print("⚠️  PostgreSQL 본문 데이터만 삭제합니다.")
        print("계속하려면 'yes'를 입력하세요: ", end="")
        
        confirm = input().strip().lower()
        if confirm != 'yes':
            print("❌ 취소되었습니다.")
            return
        
        with db_service.get_postgres_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_content")
                count = cur.fetchone()[0]
                
                cur.execute("DELETE FROM crypto_news_content")
                conn.commit()
                
                print(f"✅ PostgreSQL: {count}개 기사 삭제 완료")
                
    except Exception as e:
        logger.error(f"본문 데이터 삭제 실패: {e}")
        print(f"❌ 오류 발생: {e}")

def clear_summary_only():
    """요약 데이터만 삭제 (PgVector)"""
    setup_logging()
    logger = logging.getLogger(__name__)
    
    try:
        # OpenAI API 키 임시 설정
        os.environ['OPENAI_API_KEY'] = 'dummy_key_for_deletion'
        db_service = DualDatabaseService()
        
        print("⚠️  PgVector 요약 데이터만 삭제합니다.")
        print("계속하려면 'yes'를 입력하세요: ", end="")
        
        confirm = input().strip().lower()
        if confirm != 'yes':
            print("❌ 취소되었습니다.")
            return
        
        with db_service.get_pgvector_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM crypto_news_summary")
                count = cur.fetchone()[0]
                
                cur.execute("DELETE FROM crypto_news_summary")
                conn.commit()
                
                print(f"✅ PgVector: {count}개 요약 삭제 완료")
                
    except Exception as e:
        logger.error(f"요약 데이터 삭제 실패: {e}")
        print(f"❌ 오류 발생: {e}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='뉴스 데이터 삭제 스크립트')
    parser.add_argument('--all', action='store_true', help='모든 데이터 삭제')
    parser.add_argument('--content', action='store_true', help='본문 데이터만 삭제')
    parser.add_argument('--summary', action='store_true', help='요약 데이터만 삭제')
    
    args = parser.parse_args()
    
    if args.content:
        clear_content_only()
    elif args.summary:
        clear_summary_only()
    elif args.all:
        sys.exit(clear_all_news_data())
    else:
        print("사용법:")
        print("  python clear_news_data.py --all      # 모든 데이터 삭제")
        print("  python clear_news_data.py --content  # 본문만 삭제")
        print("  python clear_news_data.py --summary  # 요약만 삭제")