"""
차트 분석 및 시각화 도구
업비트 API를 활용한 가격 데이터 시각화 및 기술적 분석
"""

import logging
import requests
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import ta
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from typing import Type
import os
from pathlib import Path
import json

logger = logging.getLogger(__name__)

class ChartAnalysisInput(BaseModel):
    """차트 분석 입력 모델"""
    query: str = Field(description="User request for cryptocurrency chart visualization including coin name and desired features like candlestick, moving averages, RSI, MACD")

class ChartVisualizationTool(BaseTool):
    """암호화폐 차트 시각화 도구"""
    
    name: str = "crypto_chart_visualization"
    description: str = """ALWAYS use this tool when users mention: chart, 차트, candlestick, 캔들스틱, moving average, 이동평균선, visualization, 시각화, graph, 그래프.
    
    Create cryptocurrency price charts with advanced technical analysis:
    - Candlestick charts with Korean cryptocurrency data from Upbit
    - Line charts for price trends
    - Multiple moving averages (MA5, MA10, MA20, MA60, MA100, MA200) with enhanced styling
    - Golden Cross/Dead Cross detection and marking
    - Technical indicators: RSI, MACD, Bollinger Bands
    - Price analysis and trend interpretation with cross-over signals
    
    KEYWORDS that trigger this tool:
    - 차트, chart, 캔들스틱, candlestick
    - 이동평균선, moving average, MA, 평균선
    - 골든크로스, 데드크로스, golden cross, dead cross
    - 시각화, visualization, 그래프, graph
    - RSI, MACD, 볼린저밴드, bollinger
    
    Input: Natural language query about charts (supports specific MA periods like MA10, MA100, MA200)
    Output: Chart image with analysis and URL for viewing, includes crossover signals
    """
    args_schema: Type[BaseModel] = ChartAnalysisInput
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
    @property
    def charts_dir(self) -> Path:
        """차트 저장 디렉토리"""
        charts_dir = Path("charts")
        charts_dir.mkdir(exist_ok=True)
        return charts_dir
    
    def _run(self, query: str) -> str:
        """차트 생성 및 분석 실행"""
        try:
            logger.info(f"🎯 차트 분석 요청: {query}")
            
            # 쿼리에서 정보 추출
            symbol, period, chart_type, indicators = self._parse_query(query)
            
            if not symbol:
                return "❌ 암호화폐 심볼을 찾을 수 없습니다. (예: 비트코인, BTC, 이더리움, ETH)"
            
            logger.info(f"🎯 차트 분석 시작: {symbol}, 기간: {period}, 타입: {chart_type}")
            
            # 1. 데이터 수집
            df = self._fetch_price_data(symbol, period)
            if df.empty:
                return f"❌ {symbol}의 가격 데이터를 가져올 수 없습니다."
            
            # 2. 기술적 지표 계산
            df = self._calculate_indicators(df, indicators)
            
            # 3. 차트 생성 (항상 파일로 저장)
            chart_path = self._create_chart(df, symbol, period, chart_type, indicators)
            
            # 4. 분석 결과 생성
            analysis = self._analyze_price_data(df, symbol, indicators)
            
            return f"""📊 **{symbol} 차트 분석 완료**

{analysis}

📈 **차트 보기**: [클릭하여 차트 확인](http://localhost:8001/charts/{chart_path.name})

💡 차트 설명: {symbol}의 {period} 기간 가격 추이와 기술적 지표를 보여줍니다.
"""
            
        except Exception as e:
            logger.error(f"차트 생성 중 오류: {e}")
            return f"❌ 차트 생성 중 오류가 발생했습니다: {str(e)}"
    
    def _parse_query(self, query: str) -> Tuple[str, str, str, List[str]]:
        """쿼리에서 심볼, 기간, 차트 타입, 지표 추출"""
        query_lower = query.lower()
        
        # 심볼 매핑
        symbol_map = {
            "비트코인": "KRW-BTC", "btc": "KRW-BTC", "bitcoin": "KRW-BTC",
            "이더리움": "KRW-ETH", "eth": "KRW-ETH", "ethereum": "KRW-ETH",
            "리플": "KRW-XRP", "xrp": "KRW-XRP", "ripple": "KRW-XRP",
            "에이다": "KRW-ADA", "ada": "KRW-ADA", "cardano": "KRW-ADA",
            "폴리곤": "KRW-MATIC", "matic": "KRW-MATIC", "polygon": "KRW-MATIC",
            "솔라나": "KRW-SOL", "sol": "KRW-SOL", "solana": "KRW-SOL"
        }
        
        symbol = None
        for name, krw_symbol in symbol_map.items():
            if name in query_lower:
                symbol = krw_symbol
                break
        
        # 기간 추출
        period = "30d"  # 기본값
        if "1일" in query or "1d" in query_lower:
            period = "1d"
        elif "7일" in query or "일주일" in query or "7d" in query_lower:
            period = "7d"
        elif "90일" in query or "3개월" in query or "90d" in query_lower:
            period = "90d"
        elif "1년" in query or "1y" in query_lower:
            period = "1y"
        
        # 차트 타입
        chart_type = "candlestick"
        if "라인" in query or "line" in query_lower:
            chart_type = "line"
        
        # 지표 추출
        indicators = []
        if "이동평균" in query or "ma" in query_lower or "평균선" in query:
            indicators.extend(["ma5", "ma20", "ma60"])
            # 추가 이동평균선 옵션
            if "ma10" in query_lower or "10일" in query:
                indicators.append("ma10")
            if "ma100" in query_lower or "100일" in query:
                indicators.append("ma100")
            if "ma200" in query_lower or "200일" in query:
                indicators.append("ma200")
        if "rsi" in query_lower:
            indicators.append("rsi")
        if "macd" in query_lower:
            indicators.append("macd")
        if "볼린저" in query or "bollinger" in query_lower:
            indicators.append("bb")
        
        return symbol, period, chart_type, indicators
    
    def _fetch_price_data(self, symbol: str, period: str) -> pd.DataFrame:
        """업비트 API에서 가격 데이터 수집"""
        try:
            # 기간별 캔들 수 설정
            period_map = {
                "1d": 24,
                "7d": 168,
                "30d": 720,
                "90d": 2160,
                "1y": 8760
            }
            
            count = period_map.get(period, 720)
            
            # 업비트 API 호출
            url = "https://api.upbit.com/v1/candles/minutes/60"
            params = {
                "market": symbol,
                "count": count
            }
            
            response = requests.get(url, params=params)
            response.raise_for_status()
            
            data = response.json()
            if not data:
                return pd.DataFrame()
            
            # DataFrame 생성
            df = pd.DataFrame(data)
            df['datetime'] = pd.to_datetime(df['candle_date_time_kst'])
            df = df.sort_values('datetime').reset_index(drop=True)
            
            # 필요한 컬럼만 선택
            df = df[['datetime', 'opening_price', 'high_price', 'low_price', 'trade_price', 'candle_acc_trade_volume']]
            df.columns = ['datetime', 'open', 'high', 'low', 'close', 'volume']
            
            return df
            
        except Exception as e:
            logger.error(f"가격 데이터 수집 오류: {e}")
            return pd.DataFrame()
    
    def _calculate_indicators(self, df: pd.DataFrame, indicators: List[str]) -> pd.DataFrame:
        """기술적 지표 계산"""
        try:
            if df.empty:
                return df
            
            # 기본 이동평균선 계산
            if 'ma5' in indicators or 'ma' in indicators:
                df['ma5'] = ta.trend.sma_indicator(df['close'], window=5)
            if 'ma10' in indicators:
                df['ma10'] = ta.trend.sma_indicator(df['close'], window=10)
            if 'ma20' in indicators or 'ma' in indicators:
                df['ma20'] = ta.trend.sma_indicator(df['close'], window=20)
            if 'ma60' in indicators or 'ma' in indicators:
                df['ma60'] = ta.trend.sma_indicator(df['close'], window=60)
            if 'ma100' in indicators:
                df['ma100'] = ta.trend.sma_indicator(df['close'], window=100)
            if 'ma200' in indicators:
                df['ma200'] = ta.trend.sma_indicator(df['close'], window=200)
            
            # RSI 계산
            if 'rsi' in indicators:
                df['rsi'] = ta.momentum.rsi(df['close'], window=14)
            
            # MACD 계산
            if 'macd' in indicators:
                macd = ta.trend.MACD(df['close'])
                df['macd'] = macd.macd()
                df['macd_signal'] = macd.macd_signal()
                df['macd_histogram'] = macd.macd_diff()
            
            # 볼린저 밴드
            if 'bb' in indicators:
                bb = ta.volatility.BollingerBands(df['close'])
                df['bb_upper'] = bb.bollinger_hband()
                df['bb_middle'] = bb.bollinger_mavg()
                df['bb_lower'] = bb.bollinger_lband()
            
            return df
            
        except Exception as e:
            logger.error(f"지표 계산 오류: {e}")
            return df
    
    def _create_chart(self, df: pd.DataFrame, symbol: str, period: str, chart_type: str, indicators: List[str]) -> Path:
        """Plotly를 이용한 대화형 차트 생성"""
        try:
            # 서브플롯 개수 결정
            subplot_count = 1
            subplot_titles = [f'{symbol} 가격 차트 ({period})']
            
            if 'rsi' in indicators:
                subplot_count += 1
                subplot_titles.append('RSI')
            if 'macd' in indicators:
                subplot_count += 1
                subplot_titles.append('MACD')
            
            # 서브플롯 생성
            if subplot_count > 1:
                rows = subplot_count
                fig = make_subplots(
                    rows=rows, cols=1,
                    shared_xaxes=True,
                    subplot_titles=subplot_titles,
                    vertical_spacing=0.02,
                    row_heights=[0.6] + [0.2] * (subplot_count - 1)
                )
            else:
                fig = go.Figure()
            
            current_row = 1
            
            # 메인 차트 생성
            if chart_type == "candlestick":
                # 캔들스틱 차트
                candlestick_trace = go.Candlestick(
                    x=df['datetime'],
                    open=df['open'],
                    high=df['high'],
                    low=df['low'],
                    close=df['close'],
                    name='Price',
                    increasing_line_color='red',
                    decreasing_line_color='blue'
                )
                if subplot_count > 1:
                    fig.add_trace(candlestick_trace, row=current_row, col=1)
                else:
                    fig.add_trace(candlestick_trace)
            else:
                # 라인 차트
                line_trace = go.Scatter(
                    x=df['datetime'],
                    y=df['close'],
                    mode='lines',
                    name='Price',
                    line=dict(color='#1f77b4', width=2)
                )
                if subplot_count > 1:
                    fig.add_trace(line_trace, row=current_row, col=1)
                else:
                    fig.add_trace(line_trace)
            
            # 이동평균선 추가
            ma_colors = {
                'ma5': '#FF6B35',
                'ma10': '#F7931E',
                'ma20': '#DC143C',
                'ma60': '#8A2BE2',
                'ma100': '#4169E1',
                'ma200': '#228B22'
            }
            
            for ma_type, color in ma_colors.items():
                if ma_type in df.columns:
                    period_label = ma_type.upper()
                    ma_trace = go.Scatter(
                        x=df['datetime'],
                        y=df[ma_type],
                        mode='lines',
                        name=f'{period_label} ({df[ma_type].iloc[-1]:,.0f})',
                        line=dict(color=color, width=2),
                        opacity=0.8
                    )
                    if subplot_count > 1:
                        fig.add_trace(ma_trace, row=current_row, col=1)
                    else:
                        fig.add_trace(ma_trace)
            
            # 골든크로스/데드크로스 표시
            self._add_crossovers_plotly(fig, df, current_row, subplot_count > 1)
            
            # 볼린저 밴드
            if 'bb_upper' in df.columns:
                # 상단 밴드
                bb_upper_trace = go.Scatter(
                    x=df['datetime'],
                    y=df['bb_upper'],
                    mode='lines',
                    name='BB Upper',
                    line=dict(color='gray', width=1),
                    opacity=0.7
                )
                if subplot_count > 1:
                    fig.add_trace(bb_upper_trace, row=current_row, col=1)
                else:
                    fig.add_trace(bb_upper_trace)
                
                # 하단 밴드
                bb_lower_trace = go.Scatter(
                    x=df['datetime'],
                    y=df['bb_lower'],
                    mode='lines',
                    name='BB Lower',
                    line=dict(color='gray', width=1),
                    fill='tonexty',
                    fillcolor='rgba(128,128,128,0.2)',
                    opacity=0.7
                )
                if subplot_count > 1:
                    fig.add_trace(bb_lower_trace, row=current_row, col=1)
                else:
                    fig.add_trace(bb_lower_trace)
            
            # RSI 차트
            if 'rsi' in indicators and 'rsi' in df.columns:
                current_row += 1
                fig.add_trace(
                    go.Scatter(
                        x=df['datetime'],
                        y=df['rsi'],
                        mode='lines',
                        name='RSI',
                        line=dict(color='purple', width=2)
                    ),
                    row=current_row, col=1
                )
                
                # RSI 기준선
                fig.add_hline(y=70, line_dash="dash", line_color="red", opacity=0.7, row=current_row, col=1)
                fig.add_hline(y=30, line_dash="dash", line_color="red", opacity=0.7, row=current_row, col=1)
            
            # MACD 차트
            if 'macd' in indicators and 'macd' in df.columns:
                current_row += 1
                fig.add_trace(
                    go.Scatter(
                        x=df['datetime'],
                        y=df['macd'],
                        mode='lines',
                        name='MACD',
                        line=dict(color='blue', width=2)
                    ),
                    row=current_row, col=1
                )
                
                fig.add_trace(
                    go.Scatter(
                        x=df['datetime'],
                        y=df['macd_signal'],
                        mode='lines',
                        name='Signal',
                        line=dict(color='red', width=2)
                    ),
                    row=current_row, col=1
                )
                
                fig.add_trace(
                    go.Bar(
                        x=df['datetime'],
                        y=df['macd_histogram'],
                        name='Histogram',
                        marker_color='green',
                        opacity=0.3
                    ),
                    row=current_row, col=1
                )
                
                fig.add_hline(y=0, line_color="black", opacity=0.3, row=current_row, col=1)
            
            # 레이아웃 설정
            fig.update_layout(
                title=f'{symbol} 가격 차트 ({period})',
                height=600 if subplot_count == 1 else 800,
                showlegend=True,
                xaxis_rangeslider_visible=False,
                template='plotly_white'
            )
            
            # Y축 라벨 설정
            if subplot_count > 1:
                fig.update_yaxes(title_text="가격 (KRW)", row=1, col=1)
                if 'rsi' in indicators:
                    fig.update_yaxes(title_text="RSI", row=2, col=1, range=[0, 100])
                if 'macd' in indicators:
                    fig.update_yaxes(title_text="MACD", row=subplot_count, col=1)
            else:
                fig.update_yaxes(title_text="가격 (KRW)")
            
            fig.update_xaxes(title_text="날짜")
            
            # HTML 파일로 저장
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{symbol.replace('-', '_')}_{chart_type}_{period}_{timestamp}.html"
            chart_path = self.charts_dir / filename
            
            fig.write_html(str(chart_path))
            
            logger.info(f"✅ Plotly 차트 저장 완료: {chart_path}")
            return chart_path
            
        except Exception as e:
            logger.error(f"Plotly 차트 생성 오류: {e}")
            raise
    
    
    def _add_crossovers_plotly(self, fig, df: pd.DataFrame, row: int, use_subplots: bool):
        """Plotly용 골든크로스/데드크로스 표시"""
        try:
            if 'ma5' not in df.columns or 'ma20' not in df.columns:
                return
            
            # MA5와 MA20의 교차점 찾기
            df_temp = df.copy()
            df_temp['ma_diff'] = df_temp['ma5'] - df_temp['ma20']
            df_temp['ma_diff_prev'] = df_temp['ma_diff'].shift(1)
            
            # 골든크로스 (MA5가 MA20을 상향돌파)
            golden_cross = (df_temp['ma_diff'] > 0) & (df_temp['ma_diff_prev'] <= 0)
            if golden_cross.any():
                golden_points = df_temp[golden_cross]
                golden_trace = go.Scatter(
                    x=golden_points['datetime'],
                    y=golden_points['close'],
                    mode='markers',
                    marker=dict(color='gold', size=15, symbol='triangle-up'),
                    name='골든크로스',
                    showlegend=True
                )
                if use_subplots:
                    fig.add_trace(golden_trace, row=row, col=1)
                else:
                    fig.add_trace(golden_trace)
            
            # 데드크로스 (MA5가 MA20을 하향돌파)
            dead_cross = (df_temp['ma_diff'] < 0) & (df_temp['ma_diff_prev'] >= 0)
            if dead_cross.any():
                dead_points = df_temp[dead_cross]
                dead_trace = go.Scatter(
                    x=dead_points['datetime'],
                    y=dead_points['close'],
                    mode='markers',
                    marker=dict(color='darkred', size=15, symbol='triangle-down'),
                    name='데드크로스',
                    showlegend=True
                )
                if use_subplots:
                    fig.add_trace(dead_trace, row=row, col=1)
                else:
                    fig.add_trace(dead_trace)
                          
        except Exception as e:
            logger.error(f"크로스오버 표시 오류: {e}")
    
    def _mark_crossovers(self, ax, df: pd.DataFrame):
        """골든크로스/데드크로스 표시 (레거시 matplotlib용)"""
        try:
            if 'ma5' not in df.columns or 'ma20' not in df.columns:
                return
            
            # MA5와 MA20의 교차점 찾기
            df['ma_diff'] = df['ma5'] - df['ma20']
            df['ma_diff_prev'] = df['ma_diff'].shift(1)
            
            # 골든크로스 (MA5가 MA20을 상향돌파)
            golden_cross = (df['ma_diff'] > 0) & (df['ma_diff_prev'] <= 0)
            if golden_cross.any():
                golden_points = df[golden_cross]
                ax.scatter(golden_points['datetime'], golden_points['close'], 
                          color='gold', s=100, marker='^', label='골든크로스', zorder=5)
            
            # 데드크로스 (MA5가 MA20을 하향돌파)
            dead_cross = (df['ma_diff'] < 0) & (df['ma_diff_prev'] >= 0)
            if dead_cross.any():
                dead_points = df[dead_cross]
                ax.scatter(dead_points['datetime'], dead_points['close'], 
                          color='darkred', s=100, marker='v', label='데드크로스', zorder=5)
                          
        except Exception as e:
            logger.error(f"크로스오버 표시 오류: {e}")
    
    def _analyze_price_data(self, df: pd.DataFrame, symbol: str, indicators: List[str]) -> str:
        """가격 데이터 분석"""
        try:
            if df.empty:
                return "분석할 데이터가 없습니다."
            
            current_price = df['close'].iloc[-1]
            prev_price = df['close'].iloc[-2] if len(df) > 1 else current_price
            price_change = ((current_price - prev_price) / prev_price) * 100
            
            high_price = df['high'].max()
            low_price = df['low'].min()
            avg_volume = df['volume'].mean()
            
            analysis = f"""
📈 **현재 가격**: {current_price:,.0f} KRW
📊 **24시간 변동**: {price_change:+.2f}%
🔝 **최고가**: {high_price:,.0f} KRW
🔻 **최저가**: {low_price:,.0f} KRW
📦 **평균 거래량**: {avg_volume:,.0f}

🎯 **기술적 분석**:"""
            
            # 이동평균선 분석
            if 'ma20' in df.columns:
                ma20 = df['ma20'].iloc[-1]
                if current_price > ma20:
                    analysis += f"\n• MA20({ma20:,.0f}) 위에서 거래 중 - 상승 추세"
                else:
                    analysis += f"\n• MA20({ma20:,.0f}) 아래서 거래 중 - 하락 추세"
            
            # 골든크로스/데드크로스 분석
            if 'ma5' in df.columns and 'ma20' in df.columns:
                ma5 = df['ma5'].iloc[-1]
                ma20 = df['ma20'].iloc[-1]
                
                if ma5 > ma20:
                    analysis += f"\n• MA5 > MA20 - 단기 상승 모멘텀"
                else:
                    analysis += f"\n• MA5 < MA20 - 단기 하락 모멘텀"
                
                # 최근 크로스오버 확인
                if len(df) > 5:
                    df_temp = df.copy()
                    df_temp['ma_diff'] = df_temp['ma5'] - df_temp['ma20']
                    df_temp['ma_diff_prev'] = df_temp['ma_diff'].shift(1)
                    
                    recent_golden = ((df_temp['ma_diff'] > 0) & (df_temp['ma_diff_prev'] <= 0)).iloc[-5:].any()
                    recent_dead = ((df_temp['ma_diff'] < 0) & (df_temp['ma_diff_prev'] >= 0)).iloc[-5:].any()
                    
                    if recent_golden:
                        analysis += f"\n🌟 최근 골든크로스 발생 - 매수 신호"
                    elif recent_dead:
                        analysis += f"\n⚠️ 최근 데드크로스 발생 - 매도 신호"
            
            # RSI 분석
            if 'rsi' in df.columns:
                rsi = df['rsi'].iloc[-1]
                if rsi > 70:
                    analysis += f"\n• RSI({rsi:.1f}) - 과매수 구간"
                elif rsi < 30:
                    analysis += f"\n• RSI({rsi:.1f}) - 과매도 구간"
                else:
                    analysis += f"\n• RSI({rsi:.1f}) - 중립 구간"
            
            # MACD 분석
            if 'macd' in df.columns:
                macd = df['macd'].iloc[-1]
                signal = df['macd_signal'].iloc[-1]
                if macd > signal:
                    analysis += f"\n• MACD 상승 신호 (골든크로스)"
                else:
                    analysis += f"\n• MACD 하락 신호 (데드크로스)"
            
            return analysis
            
        except Exception as e:
            logger.error(f"데이터 분석 오류: {e}")
            return "데이터 분석 중 오류가 발생했습니다."

class TechnicalAnalysisInput(BaseModel):
    """기술적 분석 입력 모델"""
    query: str = Field(description="기술적 분석 요청 (예: '비트코인 추세 분석', '이더리움 모멘텀 지표')")

class TechnicalAnalysisTool(BaseTool):
    """기술적 분석 도구"""
    
    name: str = "technical_analysis"
    description: str = """Perform comprehensive technical analysis on cryptocurrencies.
    
    This tool provides:
    - Trend analysis (moving averages, trend direction)
    - Momentum analysis (RSI, MACD signals)
    - Volatility analysis (Bollinger Bands, ATR)
    - Investment insights and signal interpretation
    
    Use this tool when users ask for:
    - Technical analysis (e.g., "Bitcoin technical analysis", "Ethereum trend analysis")
    - Trading signals (e.g., "Bitcoin momentum indicators", "Ethereum volatility analysis")
    - Investment guidance based on technical indicators
    
    Input: Natural language query about technical analysis (Korean or English)
    Output: Detailed technical analysis report with trading insights
    """
    args_schema: Type[BaseModel] = TechnicalAnalysisInput
    
    def _run(self, query: str) -> str:
        """기술적 분석 실행"""
        try:
            logger.info(f"🔍 기술적 분석 요청: {query}")
            
            # 쿼리에서 정보 추출
            symbol, analysis_type = self._parse_analysis_query(query)
            
            if not symbol:
                return "❌ 암호화폐 심볼을 찾을 수 없습니다. (예: 비트코인, BTC, 이더리움, ETH)"
            
            logger.info(f"🔍 기술적 분석 시작: {symbol}, 타입: {analysis_type}")
            
            # 데이터 수집 (30일)
            chart_tool = ChartVisualizationTool()
            df = chart_tool._fetch_price_data(symbol, "30d")
            
            if df.empty:
                return f"❌ {symbol}의 데이터를 가져올 수 없습니다."
            
            # 모든 지표 계산
            indicators = ['ma5', 'ma20', 'ma60', 'rsi', 'macd', 'bb']
            df = chart_tool._calculate_indicators(df, indicators)
            
            # 분석 타입별 결과 생성
            if analysis_type == "trend":
                return self._analyze_trend(df, symbol)
            elif analysis_type == "momentum":
                return self._analyze_momentum(df, symbol)
            elif analysis_type == "volatility":
                return self._analyze_volatility(df, symbol)
            else:
                return self._analyze_comprehensive(df, symbol)
                
        except Exception as e:
            logger.error(f"기술적 분석 오류: {e}")
            return f"❌ 기술적 분석 중 오류가 발생했습니다: {str(e)}"
    
    def _parse_analysis_query(self, query: str) -> Tuple[str, str]:
        """분석 쿼리에서 심볼과 분석 타입 추출"""
        query_lower = query.lower()
        
        # 심볼 매핑 (차트 도구와 동일)
        symbol_map = {
            "비트코인": "KRW-BTC", "btc": "KRW-BTC", "bitcoin": "KRW-BTC",
            "이더리움": "KRW-ETH", "eth": "KRW-ETH", "ethereum": "KRW-ETH",
            "리플": "KRW-XRP", "xrp": "KRW-XRP", "ripple": "KRW-XRP",
            "에이다": "KRW-ADA", "ada": "KRW-ADA", "cardano": "KRW-ADA",
            "폴리곤": "KRW-MATIC", "matic": "KRW-MATIC", "polygon": "KRW-MATIC",
            "솔라나": "KRW-SOL", "sol": "KRW-SOL", "solana": "KRW-SOL"
        }
        
        symbol = None
        for name, krw_symbol in symbol_map.items():
            if name in query_lower:
                symbol = krw_symbol
                break
        
        # 분석 타입 추출
        analysis_type = "comprehensive"  # 기본값
        if "추세" in query or "trend" in query_lower:
            analysis_type = "trend"
        elif "모멘텀" in query or "momentum" in query_lower:
            analysis_type = "momentum"
        elif "변동성" in query or "volatility" in query_lower:
            analysis_type = "volatility"
        
        return symbol, analysis_type
    
    def _analyze_trend(self, df: pd.DataFrame, symbol: str) -> str:
        """추세 분석"""
        current_price = df['close'].iloc[-1]
        ma5 = df['ma5'].iloc[-1] if 'ma5' in df.columns else None
        ma20 = df['ma20'].iloc[-1] if 'ma20' in df.columns else None
        ma60 = df['ma60'].iloc[-1] if 'ma60' in df.columns else None
        
        trend_score = 0
        signals = []
        
        if ma5 and ma20 and ma60:
            # 골든크로스/데드크로스 확인
            if ma5 > ma20 > ma60:
                trend_score += 3
                signals.append("📈 강력한 상승 추세 (MA 정배열)")
            elif ma5 < ma20 < ma60:
                trend_score -= 3
                signals.append("📉 강력한 하락 추세 (MA 역배열)")
            
            # 현재가와 이동평균 비교
            if current_price > ma20:
                trend_score += 1
                signals.append(f"✅ MA20({ma20:,.0f}) 위에서 거래")
            else:
                trend_score -= 1
                signals.append(f"❌ MA20({ma20:,.0f}) 아래서 거래")
        
        # 추세 강도 평가
        if trend_score >= 3:
            trend_strength = "매우 강한 상승"
        elif trend_score >= 1:
            trend_strength = "상승"
        elif trend_score <= -3:
            trend_strength = "매우 강한 하락"
        elif trend_score <= -1:
            trend_strength = "하락"
        else:
            trend_strength = "횡보"
        
        return f"""🎯 **{symbol} 추세 분석**

📊 **현재 추세**: {trend_strength} (점수: {trend_score}/6)
💰 **현재가**: {current_price:,.0f} KRW

🔍 **세부 신호**:
""" + "\n".join([f"• {signal}" for signal in signals])
    
    def _analyze_momentum(self, df: pd.DataFrame, symbol: str) -> str:
        """모멘텀 분석"""
        current_price = df['close'].iloc[-1]
        rsi = df['rsi'].iloc[-1] if 'rsi' in df.columns else None
        
        signals = []
        momentum_score = 0
        
        if rsi is not None:
            if rsi > 70:
                signals.append(f"⚠️ RSI({rsi:.1f}) 과매수 - 조정 가능성")
                momentum_score -= 1
            elif rsi < 30:
                signals.append(f"🎯 RSI({rsi:.1f}) 과매도 - 반등 기대")
                momentum_score += 1
            else:
                signals.append(f"⚖️ RSI({rsi:.1f}) 중립 구간")
        
        # MACD 분석
        if 'macd' in df.columns:
            macd = df['macd'].iloc[-1]
            signal = df['macd_signal'].iloc[-1]
            histogram = df['macd_histogram'].iloc[-1]
            
            if macd > signal and histogram > 0:
                signals.append("📈 MACD 강세 (골든크로스)")
                momentum_score += 2
            elif macd < signal and histogram < 0:
                signals.append("📉 MACD 약세 (데드크로스)")
                momentum_score -= 2
        
        # 가격 모멘텀
        price_7d_ago = df['close'].iloc[-7] if len(df) > 7 else current_price
        price_momentum = ((current_price - price_7d_ago) / price_7d_ago) * 100
        
        if price_momentum > 5:
            signals.append(f"🚀 7일 모멘텀 강세 (+{price_momentum:.1f}%)")
            momentum_score += 1
        elif price_momentum < -5:
            signals.append(f"🔻 7일 모멘텀 약세 ({price_momentum:.1f}%)")
            momentum_score -= 1
        
        return f"""⚡ **{symbol} 모멘텀 분석**

📊 **모멘텀 점수**: {momentum_score}/4
💰 **현재가**: {current_price:,.0f} KRW

🔍 **모멘텀 신호**:
""" + "\n".join([f"• {signal}" for signal in signals])
    
    def _analyze_volatility(self, df: pd.DataFrame, symbol: str) -> str:
        """변동성 분석"""
        current_price = df['close'].iloc[-1]
        
        # 변동성 계산
        returns = df['close'].pct_change().dropna()
        volatility = returns.std() * 100
        
        signals = []
        
        # 볼린저 밴드 분석
        if 'bb_upper' in df.columns:
            bb_upper = df['bb_upper'].iloc[-1]
            bb_lower = df['bb_lower'].iloc[-1]
            bb_middle = df['bb_middle'].iloc[-1]
            
            bb_width = ((bb_upper - bb_lower) / bb_middle) * 100
            
            if current_price > bb_upper:
                signals.append("🔥 볼린저밴드 상단 돌파 - 강한 상승")
            elif current_price < bb_lower:
                signals.append("❄️ 볼린저밴드 하단 이탈 - 강한 하락")
            else:
                signals.append("📊 볼린저밴드 내부 거래")
            
            if bb_width > 10:
                signals.append(f"📈 높은 변동성 (밴드폭: {bb_width:.1f}%)")
            else:
                signals.append(f"📉 낮은 변동성 (밴드폭: {bb_width:.1f}%)")
        
        # ATR 계산 (Average True Range)
        high_low = df['high'] - df['low']
        high_close = abs(df['high'] - df['close'].shift())
        low_close = abs(df['low'] - df['close'].shift())
        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = true_range.rolling(14).mean().iloc[-1]
        atr_pct = (atr / current_price) * 100
        
        if atr_pct > 5:
            volatility_level = "매우 높음"
        elif atr_pct > 3:
            volatility_level = "높음"
        elif atr_pct > 1:
            volatility_level = "보통"
        else:
            volatility_level = "낮음"
        
        return f"""📊 **{symbol} 변동성 분석**

📈 **변동성 수준**: {volatility_level}
📊 **일일 변동성**: {volatility:.2f}%
📏 **ATR**: {atr:,.0f} KRW ({atr_pct:.2f}%)
💰 **현재가**: {current_price:,.0f} KRW

🔍 **변동성 신호**:
""" + "\n".join([f"• {signal}" for signal in signals])
    
    def _analyze_comprehensive(self, df: pd.DataFrame, symbol: str) -> str:
        """종합 분석"""
        trend = self._analyze_trend(df, symbol)
        momentum = self._analyze_momentum(df, symbol)
        volatility = self._analyze_volatility(df, symbol)
        
        return f"""🎯 **{symbol} 종합 기술적 분석**

{trend}

{momentum}

{volatility}

💡 **투자 참고사항**: 
• 기술적 분석은 참고용이며, 투자 결정 시 다양한 요소를 종합적으로 고려하세요
• 시장 상황과 뉴스도 함께 확인하는 것이 중요합니다
"""