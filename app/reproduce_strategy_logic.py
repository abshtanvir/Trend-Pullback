import pandas as pd
import pandas_ta as ta
from app.strategies.trend_pullback import VolatilityTrendStrategy
from app.core.config import settings
import logging

# Setup Logger
logging.basicConfig(level=logging.INFO)

def test_long_logic():
    strategy = VolatilityTrendStrategy()
    
    # Mock Data
    # 1H Data: Trend Long (Close > EMA200)
    # EMA200 needs 200 points. We fake it by setting values such that TA lib calc results in desired state OR we just mock the TA lib result column directly if possible?
    # Pandas TA calculates on the column.
    # Let's create enough data.
    
    # 1H DF
    df_1h = pd.DataFrame({
        'close': [100.0] * 200,
        'high': [105.0] * 200,
        'low': [95.0] * 200
    })
    # Make the last close HIGHER than the average to prompt EMA200 < Close
    # EMA starts at SMA. 
    # If we want EMA200 to be approx 100, and Close to be 101.
    df_1h.loc[199, 'close'] = 101.0
    
    # 15M DF: Entry Conditions
    # EMA50 < Close
    # Low <= EMA50 * 1.002
    # RSI < 60
    
    df_15m = pd.DataFrame({
        'close': [100.0] * 100,
        'high': [100.0] * 100,
        'low': [100.0] * 100,
    })
    
    # We need EMA50 to be, say, 100.
    # We need Close > 100. Say 100.1
    # We need Low <= 100 * 1.002 = 100.2. (100 is <= 100.2).
    # We need RSI < 60.
    
    # Let's adjust the last row specifically.
    # But indicators are calculated inside analyze().
    # So we need to provide raw data that results in these indicators.
    
    # Easier way: Mock the ta.ema / ta.rsi calls? 
    # Or just subclass/inject?
    # Or... modify the strategy code to accept pre-calculated indicators? No.
    
    # Let's try to construct data.
    
    # 1H Trend
    # 200 periods of 100. EMA200 is 100.
    # Last close is 101. 101 > 100 -> Trend Long.
    
    # 15M Entry
    # 50 periods of 100. EMA50 is 100.
    # Last close: 100.5 (Above EMA50)
    # Last low: 100.1 (Touched: 100.1 <= 100 * 1.002 = 100.2? Yes)
    # RSI: Need to modulate values to get < 60. Flat data RSI is 50?
    
    df_1h = pd.DataFrame({'close': [100.0]*210})
    df_1h.iloc[-1, df_1h.columns.get_loc('close')] = 105.0 # Spike to ensure close > ema
    
    # To get RSI < 60, we need a pullback.
    # To get Close > EMA50.
    # EMA50 of 100 for 90 periods + 99 for 10 periods -> EMA will be slightly < 100.
    # Last Close 100.1 -> > EMA.
    
    close_data = [105.0]*80 + [101.0]*20 # 100 data points
    df_15m = pd.DataFrame({
        'high': [106.0]*100,
        'low': [95.0]*100,
        'close': close_data
    })
    
    # We need Close > EMA50.
    # We need Touched EMA50.
    # We need RSI < 60.
    
    # Let's simplify and mock the library to control exact values.
    # Because constructing price action to hit 4 independent indicators is hard math :D
    
    # Mock Pandas TA
    def mock_ema(series, length):
        if length == 200: return pd.Series([100.0] * len(series), index=series.index)
        if length == 50: return pd.Series([100.0] * len(series), index=series.index)
        
    def mock_atr(h, l, c, length):
        return pd.Series([1.0] * len(c), index=c.index)
        
    def mock_rsi(c, length):
        return pd.Series([47.0] * len(c), index=c.index)
        
    # Monkey Patch
    ta.ema = mock_ema
    ta.atr = mock_atr
    ta.rsi = mock_rsi
    
    # Now set data to hit conditions
    # Trend Long: Close > EMA200 (100)
    df_1h = pd.DataFrame({'close': [100.0]*200})
    df_1h.iloc[-1, 0] = 101.0 # 101 > 100
    
    # Entry:
    # Close > EMA50 (100)
    # Low <= EMA50 * 1.002 (100.2)
    # RSI < 60 (Mocked to 47)
    
    df_15m = pd.DataFrame({
        'high': [105.0]*100,
        'low': [102.0]*100,
        'close': [101.0]*100
    })
    
    # To hit Touch: Low <= 100.2
    # Set Last Low to 100.1
    df_15m.iloc[-1, df_15m.columns.get_loc('low')] = 100.1
    df_15m.iloc[-1, df_15m.columns.get_loc('close')] = 100.5
    
    # Verify values
    # Trend: 101 > 100 -> True
    # Close > EMA: 100.5 > 100 -> True
    # Touch: 100.1 <= 100.2 -> True
    # RSI: 47 < 60 -> True
    
    # Run
    result = strategy.analyze("TEST", df_1h, df_15m)
    
    print("\n--- RESULT ---")
    print(f"Decision: {result.decision}")
    print(f"Reason: {result.reason}")
    print(f"Details: {result.reason_details}")
    print(f"Trend Long: {result.trend_long}")
    print(f"Close > EMA: {result.close_above_ema50}")
    print(f"Touch: {result.touched_ema_long}")
    print(f"RSI OK: {result.rsi_ok_long}")
    print(f"RSI Value: {result.rsi}")

if __name__ == "__main__":
    test_long_logic()
