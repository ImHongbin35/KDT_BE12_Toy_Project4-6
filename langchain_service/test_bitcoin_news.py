"""
비트코인 최신 뉴스 검색 테스트 (OpenAI API 없이)
"""

import sys
import os
from pathlib import Path

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

def test_bitcoin_news():
    """비트코인 최신 뉴스 검색 테스트"""
    try:
        print("비트코인 최신 뉴스 검색 테스트 시작...")
        
        from tools.news_tools import LatestNewsLookupTool, CryptoNewsSearchTool
        from services.pgvector_service import PgVectorService
        
        # 벡터 서비스 초기화
        vector_service = PgVectorService()
        print("벡터 서비스 초기화 성공")
        
        # 최신 뉴스 도구 초기화
        latest_news_tool = LatestNewsLookupTool(vector_service=vector_service)
        search_tool = CryptoNewsSearchTool(vector_service=vector_service)
        print("뉴스 도구 초기화 성공")
        
        # 테스트 쿼리들
        queries = [
            "비트코인 최신 뉴스",
            "bitcoin latest news",
            "비트코인 가격 상승",
            "cryptocurrency market"
        ]
        
        for query in queries:
            print(f"\n검색 쿼리: {query}")
            print("=" * 50)
            
            # 최신 뉴스 검색
            try:
                result = latest_news_tool._run(query)
                print("최신 뉴스 결과:")
                print(result[:300] + "..." if len(result) > 300 else result)
            except Exception as e:
                print(f"최신 뉴스 검색 실패: {e}")
            
            print("\n" + "-" * 30)
            
            # 벡터 검색
            try:
                result = search_tool._run(query)
                print("벡터 검색 결과:")
                print(result[:300] + "..." if len(result) > 300 else result)
            except Exception as e:
                print(f"벡터 검색 실패: {e}")
            
            print("\n" + "=" * 50)
        
        print("\n테스트 완료!")
        
    except Exception as e:
        print(f"테스트 실패: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_bitcoin_news()