"""
사용자 질문별 상세 로깅 시스템
각 단계별 처리 상태를 추적하고 실시간으로 모니터링할 수 있도록 함
"""

import logging
import time
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from enum import Enum
import uuid
import redis
from contextlib import contextmanager

class LogStatus(Enum):
    """로그 상태"""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"  
    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"

class LogLevel(Enum):
    """로그 레벨"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    SUCCESS = "success"

@dataclass
class LogStep:
    """개별 처리 단계"""
    step_id: str
    name: str
    description: str
    status: LogStatus
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    duration_ms: Optional[int] = None
    details: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    level: LogLevel = LogLevel.INFO

@dataclass
class SessionLog:
    """사용자 세션별 전체 로그"""
    session_id: str
    user_question: str
    start_time: str
    end_time: Optional[str] = None
    total_duration_ms: Optional[int] = None
    status: LogStatus = LogStatus.PENDING
    steps: List[LogStep] = None
    metadata: Optional[Dict[str, Any]] = None
    final_response: Optional[str] = None

    def __post_init__(self):
        if self.steps is None:
            self.steps = []

class DetailedLogger:
    """상세 로깅 시스템"""
    
    def __init__(self, redis_host: str = "localhost", redis_port: int = 6379):
        """
        상세 로거 초기화
        
        Args:
            redis_host: Redis 서버 호스트
            redis_port: Redis 서버 포트
        """
        self.logger = logging.getLogger(__name__)
        
        # Redis 연결 (로그 저장용)
        try:
            self.redis_client = redis.Redis(
                host=redis_host, 
                port=redis_port, 
                decode_responses=True,
                socket_timeout=5
            )
            self.redis_client.ping()
            self.logger.info("상세 로거 Redis 연결 성공")
        except Exception as e:
            self.logger.error(f"상세 로거 Redis 연결 실패: {e}")
            self.redis_client = None
        
        # 로그 저장 키 패턴
        self.session_key_pattern = "detailed_log:session:{}"
        self.active_sessions_key = "detailed_log:active_sessions"
        self.session_list_key = "detailed_log:sessions"
        
        # 기본 처리 단계들 정의
        self.default_steps = [
            ("user_input", "사용자 입력 수신", "사용자 질문을 받아서 분석 준비"),
            ("question_analysis", "질문 분석", "질문 유형과 의도를 파악"),
            ("embedding", "질문 임베딩", "질문을 벡터로 변환"),
            ("prompt_preparation", "프롬프트 준비", "LLM 프롬프트 구성 및 확인"),
            ("vector_search", "벡터 DB 검색", "관련 뉴스 기사 검색"),
            ("tool_execution", "도구 실행", "뉴스 도구 또는 가격 도구 실행"),
            ("llm_processing", "LLM 처리", "AI 모델로 응답 생성"),
            ("response_formatting", "응답 포맷팅", "최종 응답 형식 정리"),
            ("response_delivery", "응답 전달", "사용자에게 응답 전송")
        ]
    
    def create_session(self, session_id: str, user_question: str, metadata: Dict[str, Any] = None) -> SessionLog:
        """새로운 세션 로그 생성"""
        session_log = SessionLog(
            session_id=session_id,
            user_question=user_question,
            start_time=datetime.now().isoformat(),
            metadata=metadata or {},
            steps=[]
        )
        
        # 기본 단계들 초기화
        for step_id, name, description in self.default_steps:
            step = LogStep(
                step_id=step_id,
                name=name,
                description=description,
                status=LogStatus.PENDING
            )
            session_log.steps.append(step)
        
        # Redis에 저장
        self._save_session_log(session_log)
        
        # 활성 세션 목록에 추가
        if self.redis_client:
            self.redis_client.sadd(self.active_sessions_key, session_id)
            self.redis_client.lpush(self.session_list_key, session_id)
            # 최근 100개 세션만 유지
            self.redis_client.ltrim(self.session_list_key, 0, 99)
        
        self.logger.info(f"새 세션 로그 생성: {session_id} - {user_question[:50]}...")
        return session_log
    
    def start_step(self, session_id: str, step_id: str, details: Dict[str, Any] = None) -> bool:
        """단계 시작"""
        session_log = self.get_session_log(session_id)
        if not session_log:
            return False
        
        # 해당 단계 찾기
        step = self._find_step(session_log, step_id)
        if not step:
            return False
        
        step.status = LogStatus.IN_PROGRESS
        step.start_time = datetime.now().isoformat()
        step.details = details or {}
        
        self._save_session_log(session_log)
        self.logger.info(f"단계 시작: {session_id} - {step_id}")
        return True
    
    def complete_step(self, session_id: str, step_id: str, 
                     status: LogStatus = LogStatus.PASS,
                     details: Dict[str, Any] = None,
                     error_message: str = None) -> bool:
        """단계 완료"""
        session_log = self.get_session_log(session_id)
        if not session_log:
            return False
        
        step = self._find_step(session_log, step_id)
        if not step:
            return False
        
        now = datetime.now()
        step.status = status
        step.end_time = now.isoformat()
        step.error_message = error_message
        step.level = LogLevel.ERROR if status == LogStatus.FAIL else LogLevel.SUCCESS
        
        if details:
            step.details.update(details)
        
        # 실행 시간 계산
        if step.start_time:
            start_dt = datetime.fromisoformat(step.start_time)
            step.duration_ms = int((now - start_dt).total_seconds() * 1000)
        
        self._save_session_log(session_log)
        self.logger.info(f"단계 완료: {session_id} - {step_id} ({status.value})")
        return True
    
    def update_step_details(self, session_id: str, step_id: str, details: Dict[str, Any]) -> bool:
        """단계 상세 정보 업데이트"""
        session_log = self.get_session_log(session_id)
        if not session_log:
            return False
        
        step = self._find_step(session_log, step_id)
        if not step:
            return False
        
        if not step.details:
            step.details = {}
        step.details.update(details)
        
        self._save_session_log(session_log)
        return True
    
    def complete_session(self, session_id: str, 
                        final_response: str = None,
                        status: LogStatus = LogStatus.PASS) -> bool:
        """세션 완료"""
        session_log = self.get_session_log(session_id)
        if not session_log:
            return False
        
        now = datetime.now()
        session_log.end_time = now.isoformat()
        session_log.status = status
        session_log.final_response = final_response
        
        # 전체 실행 시간 계산
        if session_log.start_time:
            start_dt = datetime.fromisoformat(session_log.start_time)
            session_log.total_duration_ms = int((now - start_dt).total_seconds() * 1000)
        
        self._save_session_log(session_log)
        
        # 활성 세션에서 제거
        if self.redis_client:
            self.redis_client.srem(self.active_sessions_key, session_id)
        
        self.logger.info(f"세션 완료: {session_id} ({status.value})")
        return True
    
    def get_session_log(self, session_id: str) -> Optional[SessionLog]:
        """세션 로그 조회"""
        if not self.redis_client:
            return None
        
        try:
            key = self.session_key_pattern.format(session_id)
            data = self.redis_client.get(key)
            
            if data:
                session_dict = json.loads(data)
                # LogStep 객체들 복원
                steps = []
                for step_dict in session_dict.get('steps', []):
                    step_dict['status'] = LogStatus(step_dict['status'])
                    step_dict['level'] = LogLevel(step_dict['level'])
                    steps.append(LogStep(**step_dict))
                
                session_dict['steps'] = steps
                session_dict['status'] = LogStatus(session_dict['status'])
                
                return SessionLog(**session_dict)
        except Exception as e:
            self.logger.error(f"세션 로그 조회 실패: {e}")
        
        return None
    
    def get_recent_sessions(self, limit: int = 20) -> List[SessionLog]:
        """최근 세션들 조회"""
        if not self.redis_client:
            return []
        
        try:
            session_ids = self.redis_client.lrange(self.session_list_key, 0, limit - 1)
            sessions = []
            
            for session_id in session_ids:
                session_log = self.get_session_log(session_id)
                if session_log:
                    sessions.append(session_log)
            
            return sessions
        except Exception as e:
            self.logger.error(f"최근 세션 조회 실패: {e}")
            return []
    
    def get_active_sessions(self) -> List[SessionLog]:
        """활성 세션들 조회"""
        if not self.redis_client:
            return []
        
        try:
            session_ids = self.redis_client.smembers(self.active_sessions_key)
            sessions = []
            
            for session_id in session_ids:
                session_log = self.get_session_log(session_id)
                if session_log:
                    sessions.append(session_log)
            
            return sessions
        except Exception as e:
            self.logger.error(f"활성 세션 조회 실패: {e}")
            return []
    
    def _find_step(self, session_log: SessionLog, step_id: str) -> Optional[LogStep]:
        """세션 로그에서 특정 단계 찾기"""
        for step in session_log.steps:
            if step.step_id == step_id:
                return step
        return None
    
    def _save_session_log(self, session_log: SessionLog):
        """세션 로그를 Redis에 저장"""
        if not self.redis_client:
            return
        
        try:
            key = self.session_key_pattern.format(session_log.session_id)
            
            # Enum을 문자열로 변환하여 직렬화
            session_dict = asdict(session_log)
            session_dict['status'] = session_log.status.value
            
            for step_dict in session_dict['steps']:
                step_dict['status'] = step_dict['status'].value
                step_dict['level'] = step_dict['level'].value
            
            data = json.dumps(session_dict, ensure_ascii=False, default=str)
            
            # 24시간 후 만료
            self.redis_client.setex(key, 86400, data)
            
        except Exception as e:
            self.logger.error(f"세션 로그 저장 실패: {e}")
    
    @contextmanager
    def step_context(self, session_id: str, step_id: str, auto_complete: bool = True):
        """단계 실행 컨텍스트 매니저"""
        self.start_step(session_id, step_id)
        
        try:
            yield
            if auto_complete:
                self.complete_step(session_id, step_id, LogStatus.PASS)
        except Exception as e:
            self.complete_step(
                session_id, step_id, 
                LogStatus.FAIL, 
                error_message=str(e)
            )
            raise
    
    def get_session_summary(self, session_id: str) -> Dict[str, Any]:
        """세션 요약 정보"""
        session_log = self.get_session_log(session_id)
        if not session_log:
            return {}
        
        # 단계별 통계
        step_stats = {
            "total": len(session_log.steps),
            "pass": sum(1 for step in session_log.steps if step.status == LogStatus.PASS),
            "fail": sum(1 for step in session_log.steps if step.status == LogStatus.FAIL),
            "pending": sum(1 for step in session_log.steps if step.status == LogStatus.PENDING),
            "in_progress": sum(1 for step in session_log.steps if step.status == LogStatus.IN_PROGRESS)
        }
        
        return {
            "session_id": session_log.session_id,
            "user_question": session_log.user_question,
            "status": session_log.status.value,
            "start_time": session_log.start_time,
            "end_time": session_log.end_time,
            "duration_ms": session_log.total_duration_ms,
            "step_stats": step_stats,
            "has_response": bool(session_log.final_response)
        }

# 전역 인스턴스 (싱글톤 패턴)
_detailed_logger = None

def get_detailed_logger() -> DetailedLogger:
    """상세 로거 인스턴스 가져오기"""
    global _detailed_logger
    if _detailed_logger is None:
        _detailed_logger = DetailedLogger()
    return _detailed_logger

if __name__ == "__main__":
    # 테스트 코드
    logger = DetailedLogger()
    
    # 테스트 세션 생성
    session_id = "test_" + str(int(time.time()))
    session = logger.create_session(
        session_id, 
        "비트코인 가격이 얼마야?", 
        {"user_id": "test_user", "ip": "127.0.0.1"}
    )
    
    print(f"✅ 테스트 세션 생성: {session_id}")
    
    # 단계별 실행 시뮬레이션
    steps_to_test = [
        ("user_input", {"method": "POST", "endpoint": "/chat"}),
        ("question_analysis", {"type": "price_query", "coin": "bitcoin"}),
        ("embedding", {"vector_dim": 384, "model": "all-MiniLM-L6-v2"}),
        ("prompt_preparation", {"template": "price_query", "tokens": 150}),
        ("tool_execution", {"tool": "price_lookup", "result": "success"})
    ]
    
    for step_id, details in steps_to_test:
        logger.start_step(session_id, step_id, details)
        time.sleep(0.1)  # 처리 시간 시뮬레이션
        logger.complete_step(session_id, step_id, LogStatus.PASS)
        print(f"  ✅ {step_id} 완료")
    
    # 세션 완료
    logger.complete_session(session_id, "비트코인 현재 가격은 $45,000입니다.", LogStatus.PASS)
    
    # 결과 확인
    summary = logger.get_session_summary(session_id)
    print(f"\n📊 세션 요약: {summary}")
    
    recent_sessions = logger.get_recent_sessions(5)
    print(f"\n📋 최근 세션 수: {len(recent_sessions)}")