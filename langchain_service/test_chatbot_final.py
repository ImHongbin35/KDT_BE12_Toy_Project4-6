#!/usr/bin/env python3
"""
챗봇 최종 테스트
"""

import os
import logging
import asyncio
from dotenv import load_dotenv
from services.pgvector_service import PgVectorService
from services.chatbot_agent import CryptoChatbotAgent

# .env 파일 로드
load_dotenv()

# 로깅 설정
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def test_chatbot_final():
    """챗봇 최종 테스트"""
    
    try:
        print("=== 챗봇 최종 테스트 ===")
        
        # API 키 확인
        openai_key = os.environ.get('OPENAI_API_KEY')
        print(f"OpenAI API 키: {openai_key[:10] if openai_key else 'None'}...")
        
        if not openai_key:
            print("❌ OpenAI API 키가 설정되지 않았습니다.")
            return False
        
        # 벡터 서비스 초기화
        print("벡터 서비스 초기화 중...")
        vector_service = PgVectorService()
        
        # 챗봇 에이전트 초기화
        print("챗봇 에이전트 초기화 중...")
        agent = CryptoChatbotAgent(vector_service)
        
        # 초기화 시도
        print("에이전트 초기화 중...")
        await agent.initialize()
        
        print("✅ 챗봇 에이전트 초기화 성공!")
        
        # 비트코인 뉴스 질문 테스트
        test_messages = [
            "비트코인 최신 뉴스",
            "bitcoin news",
            "암호화폐 뉴스"
        ]
        
        for message in test_messages:
            try:
                print(f"\n--- '{message}' 테스트 ---")
                response = await agent.process_message(message)
                
                if "찾을 수 없습니다" in response or "검색해보세요" in response:
                    print(f"❌ '{message}': 검색 실패")
                    print(f"응답: {response[:100]}...")
                else:
                    print(f"✅ '{message}': 검색 성공!")
                    print(f"응답 길이: {len(response)} 문자")
                    print(f"응답 미리보기: {response[:100]}...")
                    
            except Exception as e:
                print(f"❌ '{message}': 오류 - {e}")
        
        return True
        
    except Exception as e:
        print(f"❌ 챗봇 테스트 실패: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    result = asyncio.run(test_chatbot_final())
    
    if result:
        print("\n🎉 챗봇 테스트 완료!")
    else:
        print("\n❌ 챗봇 테스트 실패")