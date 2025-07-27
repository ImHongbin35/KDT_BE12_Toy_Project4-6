#!/usr/bin/env python3
"""
한글 뉴스 검색 테스트
"""

import logging
from tools.news_tools import CryptoNewsSearchTool
from services.pgvector_service import PgVectorService

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_korean_search():
    """한글 뉴스 검색 테스트"""
    
    try:
        # 벡터 서비스 초기화
        vector_service = PgVectorService()
        
        # 뉴스 검색 도구 초기화
        crypto_search_tool = CryptoNewsSearchTool(vector_service=vector_service)
        
        # 한글 키워드 테스트
        test_queries = [
            "비트코인 최신 뉴스",
            "암호화폐 시장 동향", 
            "이더리움 가격"
        ]
        
        for query in test_queries:
            print(f"\n=== '{query}' 검색 테스트 ===")
            try:
                result = crypto_search_tool._run(query)
                
                # 결과 있는지 확인
                if "검색된 뉴스가 없습니다" in result or "뉴스를 찾을 수 없습니다" in result:
                    print(f"❌ '{query}': 검색 결과 없음")
                else:
                    print(f"✅ '{query}': 검색 성공!")
                    # 첫 100자만 출력 (인코딩 문제 방지)
                    try:
                        print(result[:100].encode('utf-8', errors='ignore').decode('utf-8') + "...")
                    except:
                        print("결과가 있지만 인코딩 문제로 출력 불가")
                
            except Exception as e:
                print(f"❌ '{query}': 오류 발생 - {e}")
        
        return True
        
    except Exception as e:
        logger.error(f"한글 검색 테스트 실패: {e}")
        return False

if __name__ == "__main__":
    success = test_korean_search()
    
    if success:
        print("\n한글 뉴스 검색 테스트 완료!")
    else:
        print("\n한글 뉴스 검색 테스트 실패")