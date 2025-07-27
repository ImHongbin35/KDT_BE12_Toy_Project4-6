#!/usr/bin/env python3
"""
챗봇 뉴스 검색 실패 원인 디버깅
"""

import os
import logging
import asyncio
from services.pgvector_service import PgVectorService
from services.chatbot_agent import CryptoChatbotAgent

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def debug_chatbot_search():
    """챗봇 뉴스 검색 디버깅"""
    
    print("=" * 60)
    print("🔍 챗봇 뉴스 검색 실패 원인 디버깅")
    print("=" * 60)
    
    try:
        # 1. 벡터 서비스 직접 테스트
        print("\n1️⃣ 벡터 서비스 직접 테스트...")
        vector_service = PgVectorService()
        
        direct_results = vector_service.search_similar_articles("bitcoin", limit=3, similarity_threshold=0.1)
        print(f"   직접 검색 결과: {len(direct_results)}개")
        
        if direct_results:
            for i, result in enumerate(direct_results, 1):
                title = result.get('title', '제목없음')[:50]
                similarity = result.get('similarity', 0)
                print(f"   {i}. {title}... (유사도: {similarity:.3f})")
        
        # 2. 뉴스 도구 직접 테스트
        print("\n2️⃣ 뉴스 검색 도구 직접 테스트...")
        from tools.news_tools import CryptoNewsSearchTool
        
        news_tool = CryptoNewsSearchTool(vector_service=vector_service)
        tool_result = news_tool._run("bitcoin")
        
        print(f"   도구 결과 길이: {len(tool_result)} 문자")
        
        if "검색 결과가 없습니다" in tool_result or "찾을 수 없습니다" in tool_result:
            print("   ❌ 도구에서도 검색 실패")
        else:
            print("   ✅ 도구 검색 성공")
            # 결과 일부 출력 (안전하게)
            try:
                safe_result = tool_result.encode('utf-8', errors='ignore').decode('utf-8')
                print(f"   결과 미리보기: {safe_result[:100]}...")
            except:
                print("   결과 출력 실패 (인코딩 문제)")
        
        # 3. 챗봇 에이전트 없이 도구만 테스트 (OpenAI 없이)
        print("\n3️⃣ 도구 리스트 확인...")
        
        # 챗봇 에이전트 초기화 시도
        print("   챗봇 에이전트 초기화 시도...")
        
        # OpenAI 키가 없어도 도구는 확인 가능
        try:
            agent = CryptoChatbotAgent(vector_service)
            # 초기화는 OpenAI 키 때문에 실패하겠지만, 이전 단계까지는 확인 가능
        except Exception as e:
            if "OpenAI API" in str(e):
                print("   ✅ OpenAI 키 없음은 예상된 오류 (도구는 정상)")
            else:
                print(f"   ❌ 챗봇 초기화 다른 오류: {e}")
        
        # 4. 실제 문제점 분석
        print("\n4️⃣ 문제점 분석...")
        
        if len(direct_results) > 0:
            print("   ✅ 벡터 검색: 정상 작동")
        else:
            print("   ❌ 벡터 검색: 실패")
            
        if "검색 결과가 없습니다" not in tool_result:
            print("   ✅ 뉴스 도구: 정상 작동")
        else:
            print("   ❌ 뉴스 도구: 실패")
            
        # 5. 해결 방안 제시
        print("\n" + "=" * 60)
        print("💡 문제 해결 방안")
        print("=" * 60)
        
        if len(direct_results) == 0:
            print("🔧 벡터 검색이 실패하고 있습니다.")
            print("   - 임계값을 더 낮춰보세요 (0.05)")
            print("   - 벡터 데이터 재확인 필요")
        elif "검색 결과가 없습니다" in tool_result:
            print("🔧 도구 레벨에서 실패하고 있습니다.")
            print("   - 도구 코드의 예외 처리 확인")
            print("   - 결과 포맷팅 오류 가능성")
        else:
            print("🔧 챗봇 에이전트 레벨 문제일 수 있습니다.")
            print("   - OpenAI API 키 설정 확인")
            print("   - 도구 선택 로직 확인")
            
        return True
        
    except Exception as e:
        logger.error(f"디버깅 실패: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = asyncio.run(debug_chatbot_search())
    
    if result:
        print("\n디버깅 완료!")
    else:
        print("\n디버깅 실패!")