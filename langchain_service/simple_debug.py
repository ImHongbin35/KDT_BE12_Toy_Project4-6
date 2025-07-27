#!/usr/bin/env python3
"""
간단한 디버깅
"""

import logging
from services.pgvector_service import PgVectorService
from tools.news_tools import CryptoNewsSearchTool

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def simple_debug():
    """간단한 디버깅"""
    
    print("=== 단계별 디버깅 ===")
    
    try:
        # 1. 벡터 서비스 테스트
        print("1. 벡터 서비스 직접 테스트")
        vector_service = PgVectorService()
        direct_results = vector_service.search_similar_articles("bitcoin", limit=3, similarity_threshold=0.1)
        print(f"   직접 검색 결과: {len(direct_results)}개")
        
        # 2. 뉴스 도구 테스트
        print("2. 뉴스 검색 도구 테스트")
        news_tool = CryptoNewsSearchTool(vector_service=vector_service)
        tool_result = news_tool._run("bitcoin")
        print(f"   도구 결과 길이: {len(tool_result)} 문자")
        
        # 3. 결과 분석
        print("3. 결과 분석")
        
        if len(direct_results) > 0:
            print("   벡터 검색: 성공")
            for i, result in enumerate(direct_results, 1):
                title = result.get('title', '제목없음')[:40]
                similarity = result.get('similarity', 0)
                print(f"   {i}. {title}... ({similarity:.3f})")
        else:
            print("   벡터 검색: 실패")
        
        if "검색 결과가 없습니다" in tool_result or "찾을 수 없습니다" in tool_result:
            print("   뉴스 도구: 실패")
            print("   도구 결과:", tool_result[:100])
        else:
            print("   뉴스 도구: 성공")
            print("   도구 결과 미리보기:", tool_result[:100])
        
        # 4. 챗봇 관련 확인
        print("4. 챗봇 환경 확인")
        
        import os
        openai_key = os.environ.get('OPENAI_API_KEY')
        if openai_key:
            print("   OpenAI API 키: 설정됨")
        else:
            print("   OpenAI API 키: 설정 안됨 (이것이 주요 원인일 수 있음!)")
        
        print("\n=== 결론 ===")
        if len(direct_results) > 0 and "검색 결과가 없습니다" not in tool_result:
            print("뉴스 검색 기능은 정상 작동합니다!")
            print("문제는 OpenAI API 키가 없어서 챗봇이 작동하지 않는 것입니다.")
            print("OpenAI API 키를 설정하면 해결됩니다!")
        elif len(direct_results) == 0:
            print("벡터 검색 자체에 문제가 있습니다.")
        else:
            print("뉴스 도구에 문제가 있습니다.")
            
        return True
        
    except Exception as e:
        print(f"디버깅 오류: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    simple_debug()