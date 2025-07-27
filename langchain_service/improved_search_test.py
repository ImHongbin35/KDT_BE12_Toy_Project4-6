#!/usr/bin/env python3
"""
개선된 검색 테스트
"""

from services.dual_database_service import DualDatabaseService

def improved_bitcoin_search():
    """개선된 비트코인 검색"""
    
    dual_db = DualDatabaseService()
    
    # 한글 키워드를 영어로도 확장하여 검색
    korean_to_english = {
        '비트코인': 'bitcoin',
        '암호화폐': 'cryptocurrency',
        '이더리움': 'ethereum',
        '블록체인': 'blockchain'
    }
    
    query = '비트코인'
    
    # 1. 한글로 검색
    print(f"한글 '{query}' 검색 (임계값 0.1):")
    korean_results = dual_db.search_similar_articles(query, limit=3, similarity_threshold=0.1)
    
    if korean_results:
        for i, result in enumerate(korean_results, 1):
            title = result.get('title', '제목없음')
            similarity = result.get('similarity', 0)
            print(f"{i}. {title}")
            print(f"   유사도: {similarity:.3f}")
    else:
        print("한글 검색 결과 없음")
    
    print()
    
    # 2. 영어로 검색
    english_query = korean_to_english.get(query, query)
    print(f"영어 '{english_query}' 검색 (임계값 0.1):")
    english_results = dual_db.search_similar_articles(english_query, limit=3, similarity_threshold=0.1)
    
    if english_results:
        for i, result in enumerate(english_results, 1):
            title = result.get('title', '제목없음')
            similarity = result.get('similarity', 0)
            print(f"{i}. {title}")
            print(f"   유사도: {similarity:.3f}")
    else:
        print("영어 검색 결과 없음")
    
    # 검색 성공 여부 반환
    return len(korean_results) > 0 or len(english_results) > 0

if __name__ == "__main__":
    try:
        success = improved_bitcoin_search()
        if success:
            print("\n결론: 비트코인 뉴스 검색 가능!")
        else:
            print("\n결론: 검색 결과 없음")
    except Exception as e:
        print(f"오류: {e}")