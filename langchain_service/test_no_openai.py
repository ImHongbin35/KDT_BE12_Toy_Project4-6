"""
OpenAI API 없이 테스트
"""

import sys
from pathlib import Path
import logging
import asyncio
import os

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.chatbot_agent import CryptoChatbotAgent

# 로깅 설정
logging.basicConfig(level=logging.INFO)

# OpenAI API KEY 제거 (테스트용)
if 'OPENAI_API_KEY' in os.environ:
    del os.environ['OPENAI_API_KEY']

async def test_no_openai():
    """OpenAI API 없이 테스트"""
    try:
        print("OpenAI API 없이 테스트 시작...")
        
        # 더미 벡터 서비스
        class DummyVectorService:
            pass
        
        # 챗봇 에이전트 초기화
        agent = CryptoChatbotAgent(DummyVectorService())
        await agent.initialize()
        
        # 테스트 메시지들
        test_messages = [
            "안녕하세요",
            "도움말",
            "비트코인 가격",
            "비트코인 차트",
            "최신 뉴스"
        ]
        
        for message in test_messages:
            print(f"\n입력: {message}")
            result = await agent.process_message(message, "test_session")
            print(f"응답: {result.get('message', 'No response')}")
        
        print("\n테스트 완료!")
        
    except Exception as e:
        print(f"테스트 실패: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_no_openai())