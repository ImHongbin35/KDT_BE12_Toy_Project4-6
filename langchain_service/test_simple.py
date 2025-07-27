"""
간단한 챗봇 테스트
"""

import sys
from pathlib import Path
import logging
import asyncio
from dotenv import load_dotenv

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.simple_chatbot_agent import SimpleCryptoChatbot

# 로깅 설정
logging.basicConfig(level=logging.INFO)

async def test_simple_chatbot():
    """간단한 챗봇 테스트"""
    try:
        load_dotenv()
        print("Simple chatbot test started...")
        
        # 더미 벡터 서비스
        class DummyVectorService:
            pass
        
        # 챗봇 초기화
        chatbot = SimpleCryptoChatbot(DummyVectorService())
        await chatbot.initialize()
        
        # 테스트 메시지들
        test_messages = [
            "안녕하세요",
            "도움말",
            "비트코인 가격"
        ]
        
        for message in test_messages:
            print(f"\n입력: {message}")
            result = await chatbot.process_message(message, "test_session")
            print(f"응답: {result.get('message', 'No response')}")
        
        print("\nTest completed!")
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_simple_chatbot())