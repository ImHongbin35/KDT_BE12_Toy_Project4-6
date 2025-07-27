#!/usr/bin/env python3
"""
NewsData API 직접 테스트
"""

import requests
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_newsdata_api():
    """NewsData API 직접 테스트"""
    
    api_key = "pub_c87f109d79cf4053bfa48c3cd47e8f6a"
    base_url = "https://newsdata.io/api/1/news"
    
    # 가장 간단한 파라미터로 테스트
    params = {
        'apikey': api_key,
        'q': 'bitcoin',
        'language': 'en',
        'size': 10
    }
    
    try:
        logger.info(f"API 테스트: {params}")
        response = requests.get(base_url, params=params)
        
        logger.info(f"응답 상태: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            logger.info(f"API 응답 상태: {data.get('status')}")
            logger.info(f"결과 개수: {len(data.get('results', []))}")
            
            # 첫 번째 기사 제목 출력
            results = data.get('results', [])
            if results:
                logger.info(f"첫 번째 기사: {results[0].get('title', '제목없음')}")
                return True
        else:
            logger.error(f"API 오류: {response.status_code}")
            logger.error(f"응답 내용: {response.text}")
            return False
            
    except Exception as e:
        logger.error(f"API 테스트 실패: {e}")
        return False

if __name__ == "__main__":
    success = test_newsdata_api()
    print("API 테스트 결과:", "성공" if success else "실패")