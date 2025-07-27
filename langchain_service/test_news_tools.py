#!/usr/bin/env python3
"""
뉴스 검색 도구 직접 테스트
"""

import logging
from tools.news_tools import CryptoNewsSearchTool, LatestNewsLookupTool
from services.pgvector_service import PgVectorService

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_news_tools():
    """뉴스 검색 도구들 테스트"""
    
    try:
        # 벡터 서비스 초기화
        logger.info("벡터 서비스 초기화 중...")
        vector_service = PgVectorService()
        
        # 1. CryptoNewsSearchTool 테스트
        logger.info("=== CryptoNewsSearchTool 테스트 ===")
        crypto_search_tool = CryptoNewsSearchTool(vector_service=vector_service)
        
        # 비트코인 검색 테스트
        bitcoin_result = crypto_search_tool._run("bitcoin")
        print("비트코인 검색 결과:")
        print(bitcoin_result[:500] + "..." if len(bitcoin_result) > 500 else bitcoin_result)
        print()
        
        # 2. LatestNewsLookupTool 테스트
        logger.info("=== LatestNewsLookupTool 테스트 ===")
        latest_news_tool = LatestNewsLookupTool(vector_service=vector_service)
        
        # 최신 뉴스 조회 테스트
        latest_result = latest_news_tool._run("최신")
        print("최신 뉴스 조회 결과:")
        print(latest_result[:500] + "..." if len(latest_result) > 500 else latest_result)
        print()
        
        # 3. 한글 키워드 테스트
        logger.info("=== 한글 키워드 테스트 ===")
        korean_result = crypto_search_tool._run("비트코인")
        print("한글 '비트코인' 검색 결과:")
        print(korean_result[:500] + "..." if len(korean_result) > 500 else korean_result)
        
        return True
        
    except Exception as e:
        logger.error(f"뉴스 도구 테스트 실패: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_news_tools()
    
    if success:
        print("\n✅ 뉴스 검색 도구들이 정상 작동합니다!")
    else:
        print("\n❌ 뉴스 검색 도구 테스트 실패")