"""
간단한 뉴스 검색 테스트 (유니코드 이슈 해결)
"""

import sys
import os
from pathlib import Path

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def test_news_simple():
    """간단한 뉴스 검색 테스트"""
    try:
        print("뉴스 검색 테스트 시작...")
        
        from services.pgvector_service import PgVectorService
        
        # 벡터 서비스 초기화
        vector_service = PgVectorService()
        print("벡터 서비스 초기화 완료")
        
        # 직접 DB 검색
        results = vector_service.search_similar_articles("bitcoin", limit=3)
        print(f"검색 결과 개수: {len(results)}")
        
        if results:
            for i, article in enumerate(results, 1):
                print(f"\n=== 뉴스 {i} ===")
                print(f"제목: {article.get('title', 'N/A')}")
                print(f"내용: {article.get('content', 'N/A')[:100]}...")
                print(f"출처: {article.get('source', 'N/A')}")
                print(f"날짜: {article.get('published_at', 'N/A')}")
        else:
            print("검색 결과가 없습니다.")
            
        # 최근 뉴스도 확인
        recent_news = vector_service.get_recent_articles(limit=3)
        print(f"\n최근 뉴스 개수: {len(recent_news)}")
        
        if recent_news:
            for i, article in enumerate(recent_news, 1):
                print(f"\n=== 최근 뉴스 {i} ===")
                print(f"제목: {article.get('title', 'N/A')}")
                print(f"날짜: {article.get('published_at', 'N/A')}")
        
        print("\n테스트 완료!")
        
    except Exception as e:
        print(f"테스트 실패: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_news_simple()