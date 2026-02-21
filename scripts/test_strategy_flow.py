import logging
import sys
import asyncio
import pandas as pd
import pandas_ta as ta

# Monkeypatch Request
def mock_rsi(close, length=None):
    return pd.Series([50.0] * len(close), index=close.index)

ta.rsi = mock_rsi

# Configure Logging
logging.basicConfig(stream=sys.stdout, level=logging.INFO)
logger = logging.getLogger(__name__)
from unittest.mock import MagicMock
from app.services.engine import ExecutionService
from app.services.market_data import MarketDataService
from app.core.config import settings, AppMode
from app.db.session import AsyncSessionLocal
from app.db.models import Position, Trade, PositionStatus
from sqlalchemy import select, text

# Mock Data Generation
def generate_uptrend_candles(length=200):
    # Create a perfect uptrend: Price > EMA200
    dates = pd.date_range(end=pd.Timestamp.now(), periods=length, freq='1h')
    df = pd.DataFrame(index=dates)
    df['open'] = [100 + i for i in range(length)]
    df['close'] = [101 + i for i in range(length)] # Consistently going up
    df['high'] = df['close'] + 1
    df['low'] = df['open'] - 1
    df['volume'] = 1000
    return df

def generate_pullback_15m(length=50):
    # 15m data: Recent pullback
    dates = pd.date_range(end=pd.Timestamp.now(), periods=length, freq='15min')
    df = pd.DataFrame(index=dates)
    base_price = 300 # Matches 1h end roughly
    
    opens = []
    closes = []
    highs = []
    lows = []
    
    for i in range(length):
        p = base_price + (i * 0.5)
        opens.append(p)
        closes.append(p + 0.2)
        highs.append(p + 0.5)
        lows.append(p - 0.2)
        
    # Make the LAST few candles dip (pullback)
    # EMA50 will be around 300 + (25*0.5) ~ 312
    # We want Close > EMA50 (312) eventually? 
    # Strategy:
    # Trend Long (1h > EMA200) -> 300 > 200 (approx) -> TRUE
    # 15m: Close > EMA50 AND Low <= EMA50 * 1.002
    
    # Let's craft the last candle specifically to trigger
    # Say EMA50 is 310.
    # We need Low <= 310.6 (approx)
    # We need Close > 310
    
    # We will mock the method that calculates EMA to control this easier
    # Or just rely on the strategy logic.
    
    df['open'] = opens
    df['close'] = closes
    df['high'] = highs
    df['low'] = lows
    df['volume'] = 500
    
    return df

async def test_flow():
    print("--- Starting Strategy Verification ---")
    
    # 1. Clean DB for test symbol
    symbol = "TESTUSDT"
    async with AsyncSessionLocal() as db:
        await db.execute(text("DELETE FROM trades")) # GLOBAL CLEAR
        await db.execute(text("DELETE FROM positions")) # GLOBAL CLEAR
        await db.commit()
    
    
    # Force Paper Mode
    settings.MODE = AppMode.PAPER
    
    service = ExecutionService()
    
    # 2. Mock Market Data
    # We override the fetch_candles method on the temporary instance used inside run_cycle?
    # ExecutionService instantiates MarketDataService inside run_cycle.
    # We need to monkeypatch MarketDataService.fetch_candles globally or inject.
    
    # Let's Monkeypatch app.services.engine.MarketDataService
    original_fetch = MarketDataService.fetch_candles
    original_price = MarketDataService.get_latest_price
    
    async def mock_fetch(self, s, interval):
        if interval == '1h':
            # Uptrend
            df = generate_uptrend_candles(250) # EMA200 needs 200
            # Ensure last close > EMA200
            # With linear growth 100->350, EMA will be lagging, so Close > EMA.
            return df
        else:
            # 15m Pullback
            # We need to construct a DF where:
            # Close > EMA50
            # Low < EMA50 * 1.002
            # RSI < 60
            
            df = generate_pullback_15m(100)
            
            # Manipulate last row to match conditions EXACTLY
            # Set all to 300 first
            df['close'] = 300.0
            df['high'] = 305.0
            df['low'] = 295.0
            
            # EMA50 of flat 300 is 300.
            # Condition: Low (295) <= 300 * 1.002 (300.6) -> TRUE
            # Condition: Close (300) > 300 (False) -> Wait, we need Close > EMA.
            
            # Let's make previous candles stable at 300.
            # Then last candle dips low and closes high?
            # Or simplified:
            # We just mock the Strategy.analyze? 
            # No, user wants to verify STRATEGY trigger.
            
            # Let's brute force the dataframe to ensure TA lib returns what we want.
            # TA lib uses previous values.
            
            # Easier: Create a DF where prices are 300.
            # Then a dip to 290.
            # Then a close at 302.
            # EMA50 will be approx 299?
            
            # Let's try:
            values = [300.0] * 100
            df['close'] = values
            df['high'] = [v + 1 for v in values]
            df['low'] = [v - 1 for v in values]
            
            # Last candle
            # EMA50 is 300.
            # We need Close > 300.
            # We need Low <= 300.6.
            
            df.iloc[-1, df.columns.get_loc('close')] = 301.0
            df.iloc[-1, df.columns.get_loc('low')] = 300.0 
            df.iloc[-1, df.columns.get_loc('high')] = 302.0
            
            # RSI of flat is 50.
            
            return df

    async def mock_price(self, s):
        # Return price matching the signal logic
        return 301.0

    MarketDataService.fetch_candles = mock_fetch
    MarketDataService.get_latest_price = mock_price
    
    try:
        # 3. Trigger BUY
        print("\n[1] Running Cycle to Trigger BUY...")
        await service.run_cycle(symbol)
        
        # Verify DB
        async with AsyncSessionLocal() as db:
            pos = await db.execute(select(Position).where(Position.symbol == symbol, Position.status == PositionStatus.OPEN))
            pos = pos.scalars().first()
            if pos:
                print(f"SUCCESS: Position Opened! {pos.symbol} {pos.side} @ {pos.entry_price}")
                tp_price = pos.take_profit_price
                print(f"TP Target: {tp_price}")
            else:
                print("FAILURE: No Position Opened.")
                return

        # 4. Trigger TP
        print("\n[2] Simulating Price Pump to hit TP...")
        
        # Mock price to be above TP
        async def mock_price_pump(self, s):
            return 999999.0 # Moon

        MarketDataService.get_latest_price = mock_price_pump
        
        # Cycle should trigger Exit
        await service.run_cycle(symbol)
        
        # Verify Close
        async with AsyncSessionLocal() as db:
            pos = await db.execute(select(Position).where(Position.symbol == symbol))
            pos = pos.scalars().first() # reload
            
            if pos.status == PositionStatus.CLOSED:
                print(f"SUCCESS: Position Closed! Exit Price: {pos.exit_price} PnL: {pos.pnl}")
            else:
                print(f"FAILURE: Position still {pos.status}")
                
            # Verify Trade record
            trades = await db.execute(select(Trade).where(Trade.symbol == symbol))
            trades = trades.scalars().all()
            print(f"Trade Records: {len(trades)}")
            for t in trades:
                print(f" - {t.side} {t.qty} @ {t.price} PnL: {t.realized_pnl}")

    finally:
        # Restore (optional if script ends)
        MarketDataService.fetch_candles = original_fetch
        MarketDataService.get_latest_price = original_price

if __name__ == "__main__":
    asyncio.run(test_flow())
