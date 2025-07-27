#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import requests
import json

def test_news_api():
    url = "http://localhost:8001/chat"
    data = {"message": "비트코인 최근 뉴스 검색해줘", "session_id": "test-session"}
    
    try:
        response = requests.post(url, json=data)
        print(f"Status: {response.status_code}")
        print(f"Response length: {len(response.text)}")
        
        if response.status_code == 200:
            result = response.json()
            print(f"Full response keys: {list(result.keys())}")
            for key, value in result.items():
                print(f"{key}: {len(str(value)) if value else 0} chars")
                if key == 'response' and value and len(str(value)) > 100:
                    print(f"First 200 chars: {str(value)[:200]}")
            
            # Check for summary content
            response_text = result.get('response', '') or str(result)
            if '뉴스 요약:' in response_text:
                print("✅ Found news summary section")
            if '전체 기사 보기' in response_text:
                print("✅ Found article links")
            if len(response_text) > 500:
                print("✅ Response is detailed (>500 chars)")
        else:
            print(f"Error: {response.text}")
    
    except Exception as e:
        print(f"Request failed: {e}")

if __name__ == "__main__":
    test_news_api()