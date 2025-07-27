"""
검색 시스템 가중치 설정
"""

# RRF 검색 가중치 설정 (변경 가능)
SEARCH_WEIGHTS = {
    'dense': 0.4,      # Dense 벡터 검색 비율
    'sparse': 0.3,     # Sparse BM25 검색 비율  
    'hyde': 0.3        # HyDE 가상 문서 검색 비율
}

# RRF 상수 (일반적으로 60)
RRF_K = 60

# 검색 결과 수 제한
DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50

# 유사도 임계값
DEFAULT_SIMILARITY_THRESHOLD = 0.1
MIN_SIMILARITY_THRESHOLD = 0.01

def get_search_weights():
    """검색 가중치 반환"""
    total = sum(SEARCH_WEIGHTS.values())
    if abs(total - 1.0) > 0.01:
        # 합이 1이 아닌 경우 정규화
        normalized = {k: v/total for k, v in SEARCH_WEIGHTS.items()}
        return normalized
    return SEARCH_WEIGHTS.copy()

def validate_weights():
    """가중치 유효성 검사"""
    weights = get_search_weights()
    total = sum(weights.values())
    
    if not (0.99 <= total <= 1.01):
        raise ValueError(f"가중치 합이 1.0이 아닙니다: {total}")
    
    for method, weight in weights.items():
        if not (0.0 <= weight <= 1.0):
            raise ValueError(f"{method} 가중치가 범위를 벗어났습니다: {weight}")
    
    return True

# 시스템 시작 시 검증
if __name__ == "__main__":
    try:
        validate_weights()
        print("가중치 검증 완료:", get_search_weights())
    except ValueError as e:
        print(f"가중치 오류: {e}")