#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tools.news_tools import CryptoNewsSearchTool

def test_search():
    print("Testing news search tool...")
    
    tool = CryptoNewsSearchTool(vector_service=None)
    result = tool._run("bitcoin")
    
    print(f"Result length: {len(result)}")
    print(f"First 200 chars: {result[:200]}")
    
    # Check if we have proper summary formatting
    if "뉴스 요약:" in result:
        print("SUCCESS: Found news summary section")
    else:
        print("INFO: No news summary found, showing fallback")

if __name__ == "__main__":
    test_search()