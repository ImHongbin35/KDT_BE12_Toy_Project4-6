"""
간단한 크립토 챗봇 에이전트 (토이 프로젝트용)
"""

import os
import logging
from dotenv import load_dotenv
from langchain.agents import AgentType, initialize_agent
from langchain.memory import ConversationBufferMemory
from langchain_google_genai import ChatGoogleGenerativeAI

# 도구들 import
from tools.simple_news_tools import SimpleNewsSearchTool, SimpleLatestNewsTool, SimpleDetailedNewsTool
from tools.price_tools import CryptoPriceChecker, MultiCoinPriceChecker
from tools.chart_tools import ChartVisualizationTool, TechnicalAnalysisTool

logger = logging.getLogger(__name__)

class SimpleCryptoChatbot:
    """간단한 크립토 챗봇"""

    def __init__(self, vector_service):
        load_dotenv()
        self.vector_service = vector_service
        self.llm = None
        self.agent = None
        self.memory = None
        self.tools = []

    async def initialize(self):
        """초기화"""
        # Google Gemini LLM 설정
        api_key = os.getenv('GEMINI_API_KEY')
        if api_key:
            from langchain_google_genai import ChatGoogleGenerativeAI
            self.llm = ChatGoogleGenerativeAI(
                model="gemini-pro",
                temperature=0.3,
                max_output_tokens=300,
                google_api_key=api_key
            )

        # 도구들 설정
        self.tools = [
            SimpleNewsSearchTool(vector_service=self.vector_service),
            SimpleLatestNewsTool(vector_service=self.vector_service),
            SimpleDetailedNewsTool(vector_service=self.vector_service),
            CryptoPriceChecker(),
            MultiCoinPriceChecker(),
            ChartVisualizationTool(),
            TechnicalAnalysisTool()
        ]

        # 에이전트 설정 (LLM 있을 때만)
        if self.llm:
            self.memory = ConversationBufferMemory(
                memory_key="chat_history",
                return_messages=True
            )
            
            self.agent = initialize_agent(
                tools=self.tools,
                llm=self.llm,
                agent=AgentType.STRUCTURED_CHAT_ZERO_SHOT_REACT_DESCRIPTION,
                memory=self.memory,
                verbose=False,
                max_iterations=3,
                max_execution_time=30
            )

    async def process_message(self, message: str, session_id: str) -> dict:
        """메시지 처리"""
        try:
            # 직접 라우팅으로 도구 호출
            response = await self._route_to_tool(message)
            
            return {
                'message': response,
                'session_id': session_id,
                'data_sources': ['direct_routing']
            }
        except Exception as e:
            return {
                'message': f"처리 중 오류: {str(e)}",
                'session_id': session_id,
                'error': str(e)
            }

    async def _route_to_tool(self, message: str) -> str:
        """간단한 키워드 기반 라우팅"""
        msg = message.lower()
        
        # 차트
        if any(word in msg for word in ["차트", "chart", "캔들", "이동평균", "rsi", "macd"]):
            return ChartVisualizationTool()._run(message)
        
        # 기술분석
        if any(word in msg for word in ["기술적", "분석", "추세", "momentum"]):
            return TechnicalAnalysisTool()._run(message)
            
        # 가격
        if any(word in msg for word in ["가격", "price", "현재가", "시세"]):
            return CryptoPriceChecker()._run(message)
            
        # 뉴스 상세
        if "본문" in msg or "상세" in msg:
            return SimpleDetailedNewsTool(vector_service=self.vector_service)._run(message)
            
        # 최신 뉴스
        if any(word in msg for word in ["최신", "latest", "오늘"]) and "뉴스" in msg:
            return SimpleLatestNewsTool(vector_service=self.vector_service)._run(message)
            
        # 뉴스 검색
        if any(word in msg for word in ["뉴스", "news", "소식"]):
            return SimpleNewsSearchTool(vector_service=self.vector_service)._run(message)
        
        # 인사
        if any(word in msg for word in ["안녕", "hello", "hi"]):
            return "안녕하세요! 암호화폐 정보를 도와드리는 챗봇입니다. 가격, 차트, 뉴스를 조회할 수 있어요."
            
        # 도움말
        if any(word in msg for word in ["도움", "help", "기능"]):
            return """🤖 사용 가능한 기능:
📊 차트: "비트코인 차트"
💰 가격: "비트코인 가격"  
📰 뉴스: "비트코인 뉴스"
📈 분석: "비트코인 기술적 분석"
원하는 기능을 말씀해주세요!"""
        
        # 기본 응답
        return "잘 모르겠어요. '도움말'이라고 입력해보세요!"

    async def health_check(self) -> bool:
        """상태 확인"""
        return len(self.tools) > 0