import pytest
import pandas as pd
from unittest.mock import MagicMock, patch
from app.strategies.trend_pullback import VolatilityTrendStrategy
from app.domain.schemas import SignalType
from app.core.config import settings

# Helper to create DataFrames
def create_1h_df(trend_long=True):
    # If trend_long, Close > EMA200
    # We need enough data for EMA200
    df = pd.DataFrame({
        'close': [100.0] * 300
    })
    # Make EMA200 = 100
    # If trend_long, last close = 105
    if trend_long:
        df.loc[299, 'close'] = 105.0
    else:
        df.loc[299, 'close'] = 95.0
    return df

def create_15m_df(close, high, low, open_price, prev_close, prev_high, prev_low):
    # Need enough data for EMA50, ATR14, RSI14, ADX14 (approx 100 rows)
    # We'll mock the TA-lib results mostly, but strategy class calculates them.
    # To avoid complex TA math in setup, we can mock pandas_ta or provide enough data.
    # Providing data is robust but verbose.
    # Let's try to mock the ta calls or just provide "ready" data if the strategy didn't recalculate it.
    # The strategy calculates:
    # df_15m['EMA50'] = ta.ema(...)
    # df_15m['ATR'] = ...
    # df_15m['RSI'] = ...
    # df_15m['ADX'] = ...
    
    # We will use keys that pandas_ta expects but since we can't easily fake the output of ta.ema 
    # without running it, we should trust the library handles the math and just provide input.
    # BUT, to control the values (like ADX=15), we need to manipulate the input carefully OR mock pandas_ta.
    # Mocking pandas_ta is easier to control specific indicator values.
    return pd.DataFrame()

@pytest.fixture
def strategy():
    return VolatilityTrendStrategy()

@pytest.fixture
def mock_metrics():
    with patch("app.strategies.trend_pullback.MetricsService") as MockClass:
        yield MockClass.return_value

@pytest.fixture
def mock_ta():
    with patch("app.strategies.trend_pullback.ta") as mock_ta:
        yield mock_ta

def test_adx_filter_blocks_entry(strategy, mock_metrics, mock_ta):
    # Setup Data
    df_1h = pd.DataFrame({'close': [100]})
    # Need 2 rows for iloc[-2]
    df_15m = pd.DataFrame({
        'close': [100, 100], 
        'high': [100, 100], 
        'low': [100, 100], 
        'open': [100, 100]
    })
    
    # Mock Indicators
    # 1h EMA200 -> 90 (Trend Long: 100 > 90)
    # 15m:
    # ADX -> 15 (Below 22)
    
    # We mock the Series returned by ta functions
    # ta.ema returns a Series
    # ta.adx returns a DataFrame with ADX_14 column
    
    mock_ta.ema.return_value = pd.Series([90], index=[0]) # for 1h
    
    # For analyze() it calculates 1h EMA first, then 15m EMA, ATR, RSI, ADX
    # We need to distinguish calls.
    # 1. 1h EMA (length=200)
    # 2. 15m EMA (length=50)
    
    def ema_side_effect(close, length=None):
        if length == 200:
            return pd.Series([90], index=df_1h.index) # Trend Long
        if length == 50:
            return pd.Series([95, 95], index=df_15m.index) # EMA50 < Price (100) -> Potential Long
        return pd.Series([0], index=close.index)

    mock_ta.ema.side_effect = ema_side_effect
    mock_ta.atr.return_value = pd.Series([1.0, 1.0], index=df_15m.index)
    mock_ta.rsi.return_value = pd.Series([50, 50], index=df_15m.index)
    mock_ta.adx.return_value = pd.DataFrame({'ADX_14': [15, 15]}, index=df_15m.index) # LOW ADX
    
    # Act
    result = strategy.analyze("BTCUSDT", df_1h, df_15m)
    
    # Assert
    assert result is None
    mock_metrics.increment_counter.assert_called_with("blocked_adx")

def test_momentum_filter_blocks_long(strategy, mock_metrics, mock_ta):
    # Setup Data
    # 2 rows for 15m to check previous candle
    df_1h = pd.DataFrame({'close': [100, 100]})
    df_15m = pd.DataFrame({
        'close': [100, 102], # Last close 102
        'high': [105, 103],   # Prev High 105. Last High 103.
        'low': [99, 100],
        'open': [100, 101]
    })
    
    # Mock Indicators
    # 1h Trend Long
    # 15m EMA50 = 100 (Price 102 > 100) -> Potential Long
    # ADX = 25 (Pass)
    # Momentum: Close (102) > Prev High (105)?  NO. 102 is NOT > 105. -> BLOCK
    
    def ema_side_effect(close, length=None):
        if length == 200:
            return pd.Series([90, 90], index=close.index)
        if length == 50:
            return pd.Series([100, 100], index=close.index)
        return pd.Series([0]*len(close), index=close.index)

    mock_ta.ema.side_effect = ema_side_effect
    mock_ta.atr.return_value = pd.Series([1, 1], index=df_15m.index)
    mock_ta.rsi.return_value = pd.Series([50, 50], index=df_15m.index)
    mock_ta.adx.return_value = pd.DataFrame({'ADX_14': [25, 25]}, index=df_15m.index)
    
    # Act
    result = strategy.analyze("BTCUSDT", df_1h, df_15m)
    
    # Assert
    # Long Condition: Trend Long (Yes), Close > EMA50 (Yes), Low <= EMA50*1.002?
    # Low (100) <= 100 * 1.002 (100.2) -> YES. Touched.
    # RSI < 60 (Yes)
    # -> Valid Signal Candidates
    # Momentum Check: Close (102) > PrevHigh (105) -> False
    
    # Expect None (Blocked by Momentum)
    # Note: Logic implementation:
    # if long_condition and not momentum_long: log, metric, condition=False
    
    assert result is None
    mock_metrics.increment_counter.assert_called_with("blocked_momentum")

def test_successful_long_entry(strategy, mock_metrics, mock_ta):
    # Setup Data
    df_1h = pd.DataFrame({'close': [100, 100]})
    df_15m = pd.DataFrame({
        'close': [100, 106], # Last close 106
        'high': [105, 100],  # Prev High 105.
        'low': [99, 100],    # Last Low 100.
        'open': [100, 104]
    })
    
    # Indicators
    # Trend Long
    # EMA50 = 100. Price 106 > 100.
    # Low (100) <= EMA50 (100)*1.002. YES.
    # Momentum: Close (106) > Prev High (105). YES.
    # ADX = 25. YES.
    
    def ema_side_effect(close, length=None):
        if length == 200:
            return pd.Series([90, 90], index=close.index)
        if length == 50:
            return pd.Series([100, 100], index=close.index)
        return pd.Series([0]*len(close), index=close.index)

    mock_ta.ema.side_effect = ema_side_effect
    mock_ta.atr.return_value = pd.Series([1, 1], index=df_15m.index)
    mock_ta.rsi.return_value = pd.Series([50, 50], index=df_15m.index)
    mock_ta.adx.return_value = pd.DataFrame({'ADX_14': [25, 25]}, index=df_15m.index)
    
    result = strategy.analyze("BTCUSDT", df_1h, df_15m)
    
    assert result is not None
    assert result.signal_type == SignalType.ENTRY_LONG
    mock_metrics.increment_counter.assert_called_with("signals_generated")
