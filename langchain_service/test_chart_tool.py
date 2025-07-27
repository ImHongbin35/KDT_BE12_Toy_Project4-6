"""
차트 도구 테스트 스크립트
"""

import sys
from pathlib import Path
import logging

# 프로젝트 루트를 Python path에 추가
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from tools.chart_tools import ChartVisualizationTool

# 로깅 설정
logging.basicConfig(level=logging.INFO)

def test_chart_tool():
    """차트 도구 테스트"""
    try:
        print("Chart tool test started...")
        
        # 차트 도구 초기화
        chart_tool = ChartVisualizationTool()
        
        # 비트코인 차트 테스트
        test_query = "비트코인 7일 차트 이동평균선 포함"
        
        print(f"Test query: {test_query}")
        result = chart_tool._run(test_query)
        
        print("Chart generation result:")
        print(result)
        
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_chart_tool()