"""
비트코인 챗봇 LangChain 서비스
Spring Boot 백엔드와 연동되는 RAG 기반 챗봇 서비스

주요 기능:
- RAG (Retrieval-Augmented Generation) 파이프라인
- 실시간 비트코인 가격 조회
- 크립토 뉴스 벡터 검색
- LangChain Tools 기반 멀티모달 처리
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional, List
import os
import sys
from pathlib import Path
import logging
from datetime import datetime
import asyncio

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# 로깅 설정 - multiprocessing 환경에서 안전한 로깅 구성
import multiprocessing as mp

def setup_logging():
    """멀티프로세싱 환경에서 안전한 로깅 설정"""
    # 기존 핸들러 제거
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
    
    # 스트림 핸들러 설정 (콘솔 출력)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    console_handler.setFormatter(console_formatter)
    
    # 파일 핸들러 설정 (로그 파일 저장)
    try:
        file_handler = logging.FileHandler('langchain_service.log', encoding='utf-8')
        file_handler.setLevel(logging.INFO)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(process)d - %(thread)d - %(message)s'
        )
        file_handler.setFormatter(file_formatter)
        
        # 루트 로거에 핸들러 추가 (WARNING 레벨로 변경)
        logging.root.setLevel(logging.WARNING)
        logging.root.addHandler(console_handler)
        logging.root.addHandler(file_handler)
    except Exception as e:
        # 파일 핸들러 생성 실패 시 콘솔 핸들러만 사용
        logging.root.setLevel(logging.WARNING)
        logging.root.addHandler(console_handler)
        print(f"Warning: 파일 로깅 설정 실패, 콘솔 로깅만 사용: {e}")

# 로깅 초기화
setup_logging()
logger = logging.getLogger(__name__)

# 중요한 로거만 INFO 레벨 유지 (속도 향상)
logging.getLogger('main').setLevel(logging.INFO)
logging.getLogger('services.chatbot_agent').setLevel(logging.INFO)

# 고급 RAG 서비스 import
try:
    from services.advanced_rag_service import get_advanced_rag_service, initialize_advanced_rag
    ADVANCED_RAG_AVAILABLE = True
except ImportError as e:
    logger.warning(f"고급 RAG 서비스를 로드할 수 없습니다: {e}")
    ADVANCED_RAG_AVAILABLE = False

# FastAPI 앱 초기화
app = FastAPI(
    title="Crypto Chatbot LangChain Service",
    description="LangChain + RAG를 활용한 비트코인 챗봇 AI 서비스",
    version="1.0.0"
)

# CORS 미들웨어 설정
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 모든 도메인 허용
    allow_credentials=True,
    allow_methods=["*"],  # 모든 HTTP 메서드 허용
    allow_headers=["*"],  # 모든 헤더 허용
)

# 정적 파일 서빙 (차트 이미지)
from pathlib import Path
charts_dir = Path("charts")
charts_dir.mkdir(exist_ok=True)
app.mount("/charts", StaticFiles(directory="charts"), name="charts")

# 요청/응답 모델 정의
class ChatRequest(BaseModel):
    """채팅 요청 모델"""
    message: str
    session_id: str
    use_rag: bool = True

class ChatResponse(BaseModel):
    """채팅 응답 모델"""
    message: str
    session_id: str
    data_sources: Optional[List[str]] = None
    confidence_score: Optional[float] = None
    error: Optional[str] = None

class PipelineRequest(BaseModel):
    """파이프라인 요청 모델"""
    hours_back: int = 24

class SearchRequest(BaseModel):
    """뉴스 검색 요청 모델"""
    query: str
    limit: int = 10

# 전역 변수들
chatbot_agent = None
vector_db = None
news_pipeline = None

@app.on_event("startup")
async def startup_event():
    """서비스 시작 시 초기화"""
    global chatbot_agent, vector_db, news_pipeline
    
    # 로깅 재초기화 (워커 프로세스에서 안전한 로깅 보장)
    setup_logging()
    
    logger.info("🚀 LangChain 서비스 초기화 중...")
    
    try:
        # 환경 변수 로드
        from dotenv import load_dotenv
        load_dotenv()
        
        # Google Gemini API 키 확인
        if not os.getenv('GEMINI_API_KEY'):
            logger.error("❌ GEMINI_API_KEY가 설정되지 않았습니다!")
            raise ValueError("Google Gemini API 키가 필요합니다.")
        
        logger.info("✅ 환경변수 확인 완료")
        
        # 벡터 DB 초기화
        logger.info("🔧 벡터 서비스 초기화 중...")
        from langchain_service.services.vector_service import VectorService
        vector_db = VectorService()
        try:
            await vector_db.initialize()
            logger.info("✅ 벡터 서비스 초기화 완료")
        except Exception as e:
            logger.warning(f"⚠️ 벡터 서비스 초기화 실패하지만 계속 진행: {e}")
            vector_db = None
        
        # 챗봇 에이전트 초기화
        logger.info("🤖 챗봇 에이전트 초기화 중...")
        from langchain_service.services.simple_chatbot_agent import SimpleCryptoChatbot
        chatbot_agent = SimpleCryptoChatbot(vector_db)
        await chatbot_agent.initialize()
        logger.info("✅ 챗봇 에이전트 초기화 완료")
        
        # 뉴스 파이프라인 초기화
        try:
            logger.info("📰 뉴스 파이프라인 초기화 중...")
            from news_pipeline import NewsPipeline
            news_pipeline = NewsPipeline()
            logger.info("✅ 뉴스 파이프라인 초기화 완료")
        except Exception as pipeline_error:
            logger.warning(f"⚠️ 뉴스 파이프라인 초기화 실패 (일부 기능 제한): {pipeline_error}")
        
        logger.info("🎉 LangChain 서비스 초기화 완료!")
        
    except Exception as e:
        logger.error(f"💥 서비스 초기화 실패: {e}")
        logger.error("서비스가 정상적으로 작동하지 않을 수 있습니다.")
        # 완전히 중단하지 않고 계속 실행 (일부 기능은 제한됨)

@app.get("/health")
async def health_check():
    """서비스 상태 확인"""
    try:
        # 기본 상태
        status = {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "service": "LangChain Crypto Chatbot",
            "version": "1.0.0"
        }
        
        # 벡터 DB 상태 확인
        if vector_db:
            try:
                db_status = await vector_db.health_check()
                status["vector_db"] = "healthy" if db_status else "unhealthy"
                
                # 데이터베이스 통계 추가
                stats = await vector_db.get_database_stats()
                if stats:
                    status["database_stats"] = stats
            except Exception as e:
                status["vector_db"] = f"error: {str(e)}"
        else:
            status["vector_db"] = "not_initialized"
            
        # 챗봇 에이전트 상태 확인
        if chatbot_agent:
            try:
                agent_status = await chatbot_agent.health_check()
                status["chatbot_agent"] = "healthy" if agent_status else "unhealthy"
            except Exception as e:
                status["chatbot_agent"] = f"error: {str(e)}"
        else:
            status["chatbot_agent"] = "not_initialized"
        
        # 전체 상태 평가
        if (status.get("vector_db") == "healthy" and 
            status.get("chatbot_agent") == "healthy"):
            status["overall_status"] = "fully_operational"
        elif (status.get("vector_db") != "not_initialized" or 
              status.get("chatbot_agent") != "not_initialized"):
            status["overall_status"] = "partially_operational"
        else:
            status["overall_status"] = "limited_functionality"
            
        logger.debug(f"🏥 상태 확인: {status['overall_status']}")
        return status
        
    except Exception as e:
        logger.error(f"❌ 상태 확인 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

def should_use_chart_tool(message: str) -> bool:
    """차트 도구를 사용해야 하는지 판단 (메인 레벨)"""
    chart_keywords = [
        "차트", "chart", "캔들스틱", "candlestick", "캔들",
        "이동평균선", "moving average", "ma", "이동평균",
        "rsi", "macd", "볼린저", "bollinger", 
        "그래프", "graph", "시각화", "visualization",
        "20일", "5일", "60일", "지표", "보여줘", "보여주세요"
    ]
    
    message_lower = message.lower()
    return any(keyword in message_lower for keyword in chart_keywords)

def should_use_technical_analysis(message: str) -> bool:
    """기술적 분석 도구를 사용해야 하는지 판단 (메인 레벨)"""
    tech_keywords = [
        "기술적 분석", "technical analysis", "추세 분석", "trend analysis",
        "모멘텀", "momentum", "변동성", "volatility",
        "분석해줘", "분석", "analysis"
    ]
    
    message_lower = message.lower()
    return any(keyword in message_lower for keyword in tech_keywords)

@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    """채팅 처리 엔드포인트"""
    try:
        logger.info(f"💬 채팅 요청 수신: {request.message[:50]}...")
        
        # 🎯 PRIORITY: 차트 관련 요청 최우선 처리
        if should_use_chart_tool(request.message):
            logger.info("🎯 차트 도구 직접 호출 (메인 레벨)")
            try:
                from tools.chart_tools import ChartVisualizationTool
                chart_tool = ChartVisualizationTool()
                response_text = chart_tool._run(request.message)
                
                return ChatResponse(
                    message=response_text,
                    session_id=request.session_id,
                    data_sources=["upbit_api", "chart_tool"],
                    confidence_score=0.95
                )
            except Exception as chart_error:
                logger.error(f"차트 도구 오류: {chart_error}")
                # 차트 생성 실패 시에도 명확한 메시지 제공
                return ChatResponse(
                    message=f"차트 생성 중 오류가 발생했습니다: {str(chart_error)}",
                    session_id=request.session_id,
                    error=str(chart_error)
                )
        
        # 🎯 기술적 분석 요청 처리
        elif should_use_technical_analysis(request.message):
            logger.info("🎯 기술적 분석 도구 직접 호출 (메인 레벨)")
            try:
                from tools.chart_tools import TechnicalAnalysisTool
                tech_tool = TechnicalAnalysisTool()
                response_text = tech_tool._run(request.message)
                
                return ChatResponse(
                    message=response_text,
                    session_id=request.session_id,
                    data_sources=["upbit_api", "technical_analysis"],
                    confidence_score=0.95
                )
            except Exception as tech_error:
                logger.error(f"기술적 분석 도구 오류: {tech_error}")
                return ChatResponse(
                    message=f"기술적 분석 중 오류가 발생했습니다: {str(tech_error)}",
                    session_id=request.session_id,
                    error=str(tech_error)
                )
        
        # 챗봇 에이전트가 초기화되지 않은 경우
        if not chatbot_agent:
            # 기본 응답 제공 (제한된 기능)
            return ChatResponse(
                message="현재 AI 에이전트가 초기화되지 않아 기본 응답만 제공할 수 있습니다. 서버 관리자에게 문의해주세요.",
                session_id=request.session_id,
                data_sources=["fallback"],
                error="Agent not initialized"
            )
        
        # 일반 메시지는 기존 에이전트로 처리
        response_data = await chatbot_agent.process_message(
            message=request.message,
            session_id=request.session_id,
            use_rag=request.use_rag
        )
        
        # 딕셔너리에서 ChatResponse 객체로 변환
        if isinstance(response_data, dict):
            response = ChatResponse(
                message=response_data.get('message', '응답을 생성할 수 없습니다.'),
                session_id=response_data.get('session_id', request.session_id),
                data_sources=response_data.get('data_sources'),
                confidence_score=response_data.get('confidence_score'),
                error=response_data.get('error')
            )
        else:
            # 이미 ChatResponse 객체인 경우
            response = response_data
        
        logger.info(f"✅ 채팅 응답 생성 완료: {len(response.message)}자")
        return response
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"💥 채팅 처리 중 오류: {e}")
        
        # 오류 응답 생성
        error_response = ChatResponse(
            message="죄송합니다. 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해주세요.",
            session_id=request.session_id,
            error=str(e)
        )
        return error_response

@app.get("/")
async def root():
    """루트 엔드포인트"""
    return {
        "message": "🤖 Crypto Chatbot LangChain Service",
        "version": "1.0.0",
        "status": "running",
        "description": "LangChain + RAG 기반 암호화폐 챗봇 서비스",
        "features": [
            "실시간 암호화폐 가격 조회",
            "벡터 기반 뉴스 검색",
            "Multi-Tool AI Agent",
            "세션별 대화 메모리"
        ],
        "endpoints": {
            "chat": "POST /chat",
            "health": "GET /health",
            "docs": "GET /docs"
        },
        "timestamp": datetime.now().isoformat()
    }

@app.get("/stats")
async def get_stats():
    """서비스 통계 정보"""
    try:
        stats = {
            "service": "LangChain Crypto Chatbot",
            "timestamp": datetime.now().isoformat()
        }
        
        # 벡터 DB 통계
        if vector_db:
            db_stats = await vector_db.get_database_stats()
            stats["database"] = db_stats
        
        # 챗봇 에이전트 정보
        if chatbot_agent:
            stats["agent"] = {
                "tools_count": len(chatbot_agent.tools) if chatbot_agent.tools else 0,
                "active_sessions": len(chatbot_agent.session_memories),
                "status": "operational"
            }
        else:
            stats["agent"] = {
                "status": "not_initialized"
            }
        
        return stats
        
    except Exception as e:
        logger.error(f"❌ 통계 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/tools")
async def get_available_tools():
    """사용 가능한 도구 목록"""
    try:
        if not chatbot_agent or not chatbot_agent.tools:
            return {
                "status": "no_tools_available",
                "message": "챗봇 에이전트가 초기화되지 않았거나 도구가 없습니다."
            }
        
        tools_info = []
        for tool in chatbot_agent.tools:
            tools_info.append({
                "name": tool.name,
                "description": tool.description.strip()[:200] + "..." if len(tool.description) > 200 else tool.description.strip()
            })
        
        return {
            "tools_count": len(tools_info),
            "tools": tools_info,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ 도구 목록 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ===== 뉴스 파이프라인 관련 엔드포인트 =====

@app.post("/pipeline/run")
async def run_news_pipeline(request: PipelineRequest):
    """뉴스 파이프라인 실행"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        logger.info(f"📰 뉴스 파이프라인 실행 시작 (최근 {request.hours_back}시간)")
        
        result = news_pipeline.run_pipeline(hours_back=request.hours_back, use_cache=False)
        
        logger.info(f"✅ 뉴스 파이프라인 실행 완료: 수집={result.get('collected_count', 0)}, 처리={result.get('processed_count', 0)}, 저장={result.get('saved_count', 0)}")
        
        return {
            "success": True,
            "message": "뉴스 파이프라인 실행 완료",
            **result
        }
        
    except Exception as e:
        logger.error(f"❌ 뉴스 파이프라인 실행 실패: {e}")
        raise HTTPException(status_code=500, detail=f"파이프라인 실행 실패: {str(e)}")

@app.post("/pipeline/incremental")
async def run_incremental_update(request: PipelineRequest):
    """증분 뉴스 업데이트"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        logger.info(f"🔄 증분 뉴스 업데이트 시작 (최근 {request.hours_back}시간)")
        
        result = news_pipeline.run_incremental_update(hours_back=request.hours_back)
        
        logger.info(f"✅ 증분 업데이트 완료: 수집={result.get('collected_count', 0)}, 처리={result.get('processed_count', 0)}, 저장={result.get('saved_count', 0)}")
        
        return {
            "success": True,
            "message": "증분 업데이트 완료",
            **result
        }
        
    except Exception as e:
        logger.error(f"❌ 증분 업데이트 실패: {e}")
        raise HTTPException(status_code=500, detail=f"증분 업데이트 실패: {str(e)}")

@app.get("/pipeline/status")
async def get_pipeline_status():
    """뉴스 파이프라인 상태 조회"""
    try:
        if not news_pipeline:
            return {
                "success": False,
                "message": "뉴스 파이프라인이 초기화되지 않았습니다.",
                "services_initialized": False
            }
        
        status = news_pipeline.get_pipeline_status()
        
        return {
            "success": True,
            "message": "파이프라인 상태 조회 완료",
            **status
        }
        
    except Exception as e:
        logger.error(f"❌ 파이프라인 상태 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"상태 조회 실패: {str(e)}")

# ===== 고급 RAG 엔드포인트들 =====

class AdvancedRAGRequest(BaseModel):
    """고급 RAG 요청 모델"""
    query: str
    limit: int = 10
    summary_type: str = "comprehensive"
    max_articles: int = 10

@app.post("/rag/hyde")
async def hyde_search(request: AdvancedRAGRequest):
    """HyDE 기반 검색"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            raise HTTPException(status_code=503, detail="고급 RAG 기능을 사용할 수 없습니다.")
        
        rag_service = get_advanced_rag_service()
        if not rag_service.is_initialized:
            raise HTTPException(status_code=503, detail="고급 RAG 서비스가 초기화되지 않았습니다.")
        
        result = rag_service.search_with_hyde(request.query, num_documents=3)
        
        return {
            "success": True,
            "search_type": "HyDE",
            "query": request.query,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ HyDE 검색 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/bm25")
async def bm25_search(request: AdvancedRAGRequest):
    """BM25 키워드 검색"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            raise HTTPException(status_code=503, detail="고급 RAG 기능을 사용할 수 없습니다.")
        
        rag_service = get_advanced_rag_service()
        if not rag_service.is_initialized:
            raise HTTPException(status_code=503, detail="고급 RAG 서비스가 초기화되지 않았습니다.")
        
        result = rag_service.search_with_bm25(request.query, request.limit)
        
        return {
            "success": True,
            "search_type": "BM25",
            "query": request.query,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ BM25 검색 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/hybrid")
async def hybrid_search(request: AdvancedRAGRequest):
    """하이브리드 통합 검색"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            raise HTTPException(status_code=503, detail="고급 RAG 기능을 사용할 수 없습니다.")
        
        rag_service = get_advanced_rag_service()
        if not rag_service.is_initialized:
            raise HTTPException(status_code=503, detail="고급 RAG 서비스가 초기화되지 않았습니다.")
        
        result = rag_service.search_hybrid(request.query, k=60, limit=request.limit)
        
        return {
            "success": True,
            "search_type": "Hybrid (RRF)",
            "query": request.query,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ 하이브리드 검색 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/summarize")
async def summarize_news(request: AdvancedRAGRequest):
    """Map-Reduce 뉴스 요약"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            raise HTTPException(status_code=503, detail="고급 RAG 기능을 사용할 수 없습니다.")
        
        rag_service = get_advanced_rag_service()
        if not rag_service.is_initialized:
            raise HTTPException(status_code=503, detail="고급 RAG 서비스가 초기화되지 않았습니다.")
        
        result = rag_service.summarize_news(
            request.query, 
            max_articles=request.max_articles,
            summary_type=request.summary_type
        )
        
        return {
            "success": True,
            "operation": "News Summary (Map-Reduce)",
            "query": request.query,
            "summary_type": request.summary_type,
            "max_articles": request.max_articles,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ 뉴스 요약 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/quick-summary")
async def quick_summary(request: AdvancedRAGRequest):
    """빠른 뉴스 요약"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            raise HTTPException(status_code=503, detail="고급 RAG 기능을 사용할 수 없습니다.")
        
        rag_service = get_advanced_rag_service()
        if not rag_service.is_initialized:
            raise HTTPException(status_code=503, detail="고급 RAG 서비스가 초기화되지 않았습니다.")
        
        result = rag_service.quick_summarize(request.query, max_articles=5)
        
        return {
            "success": True,
            "operation": "Quick Summary",
            "query": request.query,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ 빠른 요약 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/rag/status")
async def rag_status():
    """고급 RAG 서비스 상태"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            return {
                "available": False,
                "message": "고급 RAG 기능을 사용할 수 없습니다.",
                "timestamp": datetime.now().isoformat()
            }
        
        rag_service = get_advanced_rag_service()
        status = rag_service.get_service_status()
        
        return {
            "available": True,
            "status": status,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ RAG 상태 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/comparison")
async def search_comparison(request: AdvancedRAGRequest):
    """검색 방법별 결과 비교"""
    try:
        if not ADVANCED_RAG_AVAILABLE:
            raise HTTPException(status_code=503, detail="고급 RAG 기능을 사용할 수 없습니다.")
        
        rag_service = get_advanced_rag_service()
        if not rag_service.is_initialized:
            raise HTTPException(status_code=503, detail="고급 RAG 서비스가 초기화되지 않았습니다.")
        
        result = rag_service.search_comparison(request.query, limit=request.limit)
        
        return {
            "success": True,
            "operation": "Search Methods Comparison",
            "query": request.query,
            "result": result,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ 검색 비교 실패: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/news/search")
async def search_news(request: SearchRequest):
    """뉴스 검색 (벡터 유사도 기반)"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        logger.info(f"🔍 뉴스 검색: '{request.query}' (limit={request.limit})")
        
        results = news_pipeline.pgvector_service.search_similar_articles(
            query=request.query,
            limit=request.limit,
            similarity_threshold=0.2
        )
        
        logger.info(f"✅ 뉴스 검색 완료: {len(results)}개 결과")
        
        return {
            "success": True,
            "message": f"'{request.query}' 검색 완료",
            "query": request.query,
            "count": len(results),
            "results": results
        }
        
    except Exception as e:
        logger.error(f"❌ 뉴스 검색 실패: {e}")
        raise HTTPException(status_code=500, detail=f"뉴스 검색 실패: {str(e)}")

@app.get("/news/statistics")
async def get_news_statistics():
    """뉴스 통계 조회"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        stats = news_pipeline.pgvector_service.get_statistics()
        
        return {
            "success": True,
            "message": "뉴스 통계 조회 완료",
            **stats
        }
        
    except Exception as e:
        logger.error(f"❌ 뉴스 통계 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"통계 조회 실패: {str(e)}")

@app.get("/news/recent")
async def get_recent_news(hours: int = 24, limit: int = 50):
    """최근 뉴스 조회"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        results = news_pipeline.pgvector_service.get_recent_articles(hours=hours, limit=limit)
        
        return {
            "success": True,
            "message": f"최근 {hours}시간 뉴스 조회 완료",
            "count": len(results),
            "results": results
        }
        
    except Exception as e:
        logger.error(f"❌ 최근 뉴스 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"최근 뉴스 조회 실패: {str(e)}")

@app.get("/news/article/{article_id}")
async def get_article_content(article_id: int):
    """특정 기사의 전체 본문 내용 조회"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        logger.info(f"📄 기사 본문 조회: ID {article_id}")
        
        with news_pipeline.pgvector_service.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT id, title, content, summary, url, source, 
                           published_date, created_at, keywords, sentiment
                    FROM crypto_news 
                    WHERE id = %s
                """, (article_id,))
                
                result = cur.fetchone()
                
                if not result:
                    raise HTTPException(status_code=404, detail=f"ID {article_id}인 기사를 찾을 수 없습니다.")
                
                # 결과 포맷팅
                article = {
                    "id": result[0],
                    "title": result[1],
                    "content": result[2],
                    "summary": result[3],
                    "url": result[4],
                    "source": result[5],
                    "published_date": result[6].isoformat() if result[6] else None,
                    "created_at": result[7].isoformat() if result[7] else None,
                    "keywords": result[8] or [],
                    "sentiment": result[9],
                    "content_length": len(result[2]) if result[2] else 0,
                    "word_count": len(result[2].split()) if result[2] else 0
                }
                
                logger.info(f"✅ 기사 본문 조회 완료: {article['title'][:50]}...")
                
                return {
                    "success": True,
                    "message": "기사 본문 조회 완료",
                    "article": article
                }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 기사 본문 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"기사 본문 조회 실패: {str(e)}")

@app.get("/news/articles")
async def get_articles_list(
    page: int = 1, 
    limit: int = 20,
    source: str = None,
    sentiment: str = None,
    days_back: int = 30
):
    """기사 목록 조회 (페이징, 필터링 지원)"""
    try:
        if not news_pipeline:
            raise HTTPException(status_code=503, detail="뉴스 파이프라인이 초기화되지 않았습니다.")
        
        offset = (page - 1) * limit
        
        # WHERE 조건 구성
        where_conditions = ["published_date >= NOW() - INTERVAL '%s days'"]
        params = [days_back]
        
        if source:
            where_conditions.append("source ILIKE %s")
            params.append(f"%{source}%")
            
        if sentiment:
            where_conditions.append("sentiment = %s")
            params.append(sentiment)
        
        where_clause = " AND ".join(where_conditions)
        
        logger.info(f"📋 기사 목록 조회: 페이지 {page}, 제한 {limit}")
        
        with news_pipeline.pgvector_service.get_connection() as conn:
            with conn.cursor() as cur:
                # 총 개수 조회
                count_query = f"""
                    SELECT COUNT(*) FROM crypto_news 
                    WHERE {where_clause}
                """
                cur.execute(count_query, params)
                total_count = cur.fetchone()[0]
                
                # 기사 목록 조회
                articles_query = f"""
                    SELECT id, title, summary, url, source, 
                           published_date, sentiment, keywords
                    FROM crypto_news 
                    WHERE {where_clause}
                    ORDER BY published_date DESC
                    LIMIT %s OFFSET %s
                """
                cur.execute(articles_query, params + [limit, offset])
                
                results = cur.fetchall()
                
                # 결과 포맷팅
                articles = []
                for row in results:
                    articles.append({
                        "id": row[0],
                        "title": row[1],
                        "summary": row[2][:200] + "..." if row[2] and len(row[2]) > 200 else row[2],
                        "url": row[3],
                        "source": row[4],
                        "published_date": row[5].isoformat() if row[5] else None,
                        "sentiment": row[6],
                        "keywords": row[7][:5] if row[7] else [],  # 처음 5개만
                        "has_content": bool(row[2])  # 본문 존재 여부
                    })
                
                total_pages = (total_count + limit - 1) // limit
                
                logger.info(f"✅ 기사 목록 조회 완료: {len(articles)}개 (전체 {total_count}개)")
                
                return {
                    "success": True,
                    "message": "기사 목록 조회 완료",
                    "articles": articles,
                    "pagination": {
                        "current_page": page,
                        "total_pages": total_pages,
                        "total_count": total_count,
                        "has_next": page < total_pages,
                        "has_prev": page > 1
                    },
                    "filters": {
                        "source": source,
                        "sentiment": sentiment,
                        "days_back": days_back
                    }
                }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 기사 목록 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"기사 목록 조회 실패: {str(e)}")

# ===== 상세 로깅 관련 엔드포인트 =====

@app.get("/logging/sessions/recent")
async def get_recent_sessions(limit: int = 20):
    """최근 세션 로그 조회"""
    try:
        from services.detailed_logger import get_detailed_logger
        
        detailed_logger = get_detailed_logger()
        sessions = detailed_logger.get_recent_sessions(limit=limit)
        
        # 세션 요약 정보로 변환
        session_summaries = []
        for session in sessions:
            summary = detailed_logger.get_session_summary(session.session_id)
            session_summaries.append(summary)
        
        return {
            "success": True,
            "message": f"최근 {len(session_summaries)}개 세션 조회 완료",
            "sessions": session_summaries
        }
        
    except Exception as e:
        logger.error(f"❌ 최근 세션 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"최근 세션 조회 실패: {str(e)}")

@app.get("/logging/sessions/active")
async def get_active_sessions():
    """활성 세션 로그 조회"""
    try:
        from services.detailed_logger import get_detailed_logger
        
        detailed_logger = get_detailed_logger()
        sessions = detailed_logger.get_active_sessions()
        
        # 세션 요약 정보로 변환
        session_summaries = []
        for session in sessions:
            summary = detailed_logger.get_session_summary(session.session_id)
            session_summaries.append(summary)
        
        return {
            "success": True,
            "message": f"활성 {len(session_summaries)}개 세션 조회 완료",
            "sessions": session_summaries
        }
        
    except Exception as e:
        logger.error(f"❌ 활성 세션 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"활성 세션 조회 실패: {str(e)}")

@app.get("/logging/session/{session_id}")
async def get_session_detail(session_id: str):
    """특정 세션의 상세 로그 조회"""
    try:
        from services.detailed_logger import get_detailed_logger
        
        detailed_logger = get_detailed_logger()
        session_log = detailed_logger.get_session_log(session_id)
        
        if not session_log:
            raise HTTPException(status_code=404, detail=f"세션 {session_id}를 찾을 수 없습니다.")
        
        # SessionLog를 딕셔너리로 변환
        from dataclasses import asdict
        session_dict = asdict(session_log)
        
        # Enum 값들을 문자열로 변환
        session_dict['status'] = session_log.status.value
        for step_dict in session_dict['steps']:
            step_dict['status'] = step_dict['status'].value
            step_dict['level'] = step_dict['level'].value
        
        return {
            "success": True,
            "message": f"세션 {session_id} 상세 정보 조회 완료",
            "session": session_dict
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 세션 상세 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"세션 상세 조회 실패: {str(e)}")

@app.get("/logging/session/{session_id}/summary")
async def get_session_summary(session_id: str):
    """특정 세션의 요약 정보 조회"""
    try:
        from services.detailed_logger import get_detailed_logger
        
        detailed_logger = get_detailed_logger()
        summary = detailed_logger.get_session_summary(session_id)
        
        if not summary:
            raise HTTPException(status_code=404, detail=f"세션 {session_id}를 찾을 수 없습니다.")
        
        return {
            "success": True,
            "message": f"세션 {session_id} 요약 조회 완료",
            "summary": summary
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ 세션 요약 조회 실패: {e}")
        raise HTTPException(status_code=500, detail=f"세션 요약 조회 실패: {str(e)}")

# 차트 이미지 정적 파일 서빙
charts_dir = Path("charts")
charts_dir.mkdir(exist_ok=True)
app.mount("/charts", StaticFiles(directory=str(charts_dir)), name="charts")

if __name__ == "__main__":
    import uvicorn
    
    # multiprocessing 안전 설정
    try:
        mp.set_start_method('spawn', force=True)
    except RuntimeError:
        # 이미 설정된 경우 무시
        pass
    
    # Windows에서 multiprocessing 안전성을 위한 추가 설정
    if sys.platform.startswith('win'):
        mp.freeze_support()
    
    logger.info("LangChain 서비스 시작...")
    
    # 포트 설정
    port = int(os.getenv('LANGCHAIN_SERVICE_PORT', 8002))
    
    # Windows 콘솔 인코딩 문제 해결
    try:
        print("=" * 60)
        print("Crypto Chatbot LangChain Service")
        print(f"서버 주소: http://localhost:{port}")
        print(f"API 문서: http://localhost:{port}/docs")
        print(f"서비스 상태: http://localhost:{port}/health")
        print(f"통계 정보: http://localhost:{port}/stats")
        print(f"도구 목록: http://localhost:{port}/tools")
        print("=" * 60)
    except UnicodeEncodeError:
        # 유니코드 출력 실패 시 기본 메시지만 출력
        print("=" * 60)
        print("Crypto Chatbot LangChain Service")
        print(f"Server: http://localhost:{port}")
        print(f"Docs: http://localhost:{port}/docs")
        print("=" * 60)
    
    # .env에서 포트 읽기
    from dotenv import load_dotenv
    load_dotenv()
    
    print(f"서버 포트: {port}")
    
    try:
        uvicorn.run(
            "main:app",
            host="0.0.0.0",
            port=port,
            reload=True,
            log_level="info",
            workers=1,  # 단일 워커로 설정하여 "underlying buffer has been detached" 에러 방지
            access_log=True,
            use_colors=True,
            loop="asyncio",
            # 추가 안전 설정
            reload_excludes=["*.log", "*.pyc", "__pycache__/*"]
        )
    except KeyboardInterrupt:
        try:
            print("\n서비스가 사용자에 의해 중단되었습니다.")
        except UnicodeEncodeError:
            print("\nService interrupted by user.")
    except Exception as e:
        try:
            print(f"서버 시작 실패: {e}")
        except UnicodeEncodeError:
            print(f"Server startup failed: {e}")
        logger.error(f"서버 시작 실패: {e}")
