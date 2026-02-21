import asyncio
import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sqlalchemy import text, select

# Ensure app is in path
sys.path.append("/app")

from app.services.engine import ExecutionService
from app.services.market_data import MarketDataService
from app.db.session import AsyncSessionLocal
from app.core.config import settings, AppMode
from app.db.models import Position, PositionStatus, PositionSide
import logging

# Setup logging to see strategy output
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- Mock Data Generators ---

def generate_uptrend_1h():
    """
    Generates 1h candles where EMA 200 is effectively around 90.
    We need enough data for EMA calculation.
    """
    dates = pd.date_range(end=datetime.utcnow(), periods=300, freq="1h")
    # Constant price around 100, so EMA200 ~ 100
    # We want EMA200 < EMA50. 
    # Let's make price rise from 50 to 110.
    prices = np.linspace(50, 110, 300)
    df = pd.DataFrame({
        "timestamp": dates,
        "open": prices,
        "high": prices + 1,
        "low": prices - 1,
        "close": prices,
        "volume": 1000.0
    })
    return df

def generate_long_entry_15m():
    """
    Generates 15m candles triggering LONG.
    Conditions:
    1. Close > EMA 200 (from 1h, mocked as ~100? No, passed separately)
       - Wait, strategy uses 1h EMA for trend and 15m for pullback?
       - Let's check strategy code. 
       - It calculates indicators on the dataframe passed to it.
       - Logic:
         df_1h: computes ema_200, ema_50.
         current_price > ema_200 AND current_price < ema_50.
    
    So we need the LAST row of the dataframe to satisfy this.
    Let's construct a DF where:
    EMA200 is Low (e.g. 90).
    EMA50 is High (e.g. 110).
    Price is Mid (e.g. 100).
    EMA takes time to converge. We can force it by passing a long history.
    
    Better approach: Mock the `calculate_indicators` or just provide data that naturally results in this.
    Or, since we are mocking `fetch_candles`, we just return a DF where library calls return expected values?
    Pandas-ta calculates on the DF.
    
    Let's make a sequence:
    1. Long period of 90 (sets EMA200 ~ 90).
    2. Medium period of 110 (pulls EMA50 up to ~110).
    3. Short dip to 100 (Price < EMA50, but > EMA200).
    """
    dates = pd.date_range(end=datetime.utcnow(), periods=500, freq="1h")
    
    # 0-300: Price 90 (Base)
    p1 = np.full(300, 90.0)
    # 300-480: Price 120 (Pump to raise EMA50)
    p2 = np.full(180, 120.0)
    # 480-500: Price 100 (Dip)
    p3 = np.full(20, 100.0)
    
    prices = np.concatenate([p1, p2, p3])
    
    df = pd.DataFrame({
        "timestamp": dates,
        "open": prices,
        "high": prices + 0.5,
        "low": prices - 0.5,
        "close": prices,
        "volume": 1000.0
    })
    return df

# --- Test Script ---

async def run_scenario(scenario_name, exit_type):
    print(f"\n=== Running Scenario: {scenario_name} ({exit_type}) ===")
    
    symbol = "LONGTEST"
    
    # 1. Clean DB (Trades & Positions)
    async with AsyncSessionLocal() as db:
        await db.execute(text("DELETE FROM trades"))
        await db.execute(text("DELETE FROM positions"))
        await db.commit()
        
    # 2. Setup Service
    settings.MODE = AppMode.PAPER
    settings.BOT_ACTIVE = True # Ensure bot logic runs
    service = ExecutionService()
    
    # 3. Mock Data
    # We patch fetch_candles to return our constructed DF
    original_fetch = MarketDataService.fetch_candles
    original_price = MarketDataService.get_latest_price
    
    async def mock_fetch(self, s, interval):
        if interval == '1h':
            # 1h Data: Consistent 90.0 for 299 periods, then 91.0?
            # Or just consistent 91.0? If consistent 91, EMA will eventually be 91.
            # Let's do: 200 periods at 90, last 100 at 91. EMA200 will be < 91.
            dates = pd.date_range(end=datetime.utcnow(), periods=300, freq="1h")
            p1 = np.full(200, 90.0)
            p2 = np.full(100, 91.0)
            prices = np.concatenate([p1, p2])
            
            df = pd.DataFrame({
                "timestamp": dates, "open": prices, "high": prices, "low": prices, "close": prices, "volume": 1000.0
            })
            return df
        else: # 15m
            # 15m Data: Oscillate 120-122. EMA50 ~ 121.
            # Strategy requires:
            # 1. Close > EMA50 (Bounce confirmed)
            # 2. Low <= EMA50 * 1.002 (Touched EMA)
            # 3. RSI < 60 (Not overbought)
            
            dates = pd.date_range(end=datetime.utcnow(), periods=400, freq="15min")
            
            # Period 0-100: Flat 100
            p1 = np.full(100, 100.0)
            # Period 100-200: Ramp 100->120
            p2 = np.linspace(100, 120, 100)
            # Period 200-399: Oscillate 120, 122
            # 199 periods ending with 120 (so next move to 122 is a gain)
            # Actually let's end with 120 so we can bounce to 122.
            p3 = np.resize(np.array([120.0, 122.0]), 199)
            
            # Period 400: Bounce Candle
            # Open 120, Low 120 (Touched EMA ~121), Close 122 (Above EMA ~121)
            # RSI should be OK (Gain 2.0).
            p4 = np.array([122.0]) 
            
            prices = np.concatenate([p1, p2, p3, p4])
            highs = prices + 0.5
            lows = prices - 0.5
            
            # Fix Low for last candle to ensure it touches EMA50 (which is ~121)
            lows[-1] = 120.0 
            
            df = pd.DataFrame({
                "timestamp": dates, "open": prices, "high": highs, "low": lows, "close": prices, "volume": 1000.0
            })
            return df
            
    async def mock_price_entry(self, s):
        return 122.0 # Matches the last close (Bounce)

    MarketDataService.fetch_candles = mock_fetch
    MarketDataService.get_latest_price = mock_price_entry
    
    # 4. Trigger Entry
    print("[1] Triggering Long Entry...")
    await service.run_cycle(symbol)
    
    # Verify Open
    async with AsyncSessionLocal() as db:
        pos = await db.execute(select(Position).where(Position.symbol == symbol, Position.status == PositionStatus.OPEN))
        pos = pos.scalars().first()
        if pos:
            print(f"SUCCESS: Position Opened! {pos.side} @ {pos.entry_price} (TP: {pos.take_profit_price}, SL: {pos.stop_loss_price})")
        else:
            print("FAILURE: No Position Opened.")
            # Debug: Check indicators
            # We can't easily print internal loop vars, but we know the logic:
            # Price (100) must be > EMA200 (should be ~90-100) and < EMA50 (should be ~110-120)
            return

    # 5. Trigger Exit
    print(f"[2] Triggering {exit_type}...")
    
    async def mock_price_exit(self, s):
        if exit_type == "TAKE_PROFIT":
            return 135.0 # Pump price to 135 (Above TP ~129.5)
        else:
            return 115.0 # Crash price to 115 (Below SL ~118.25)

    MarketDataService.get_latest_price = mock_price_exit
    
    # Run Cycle
    await service.run_cycle(symbol)
    
    # Verify Close
    async with AsyncSessionLocal() as db:
        pos = await db.execute(select(Position).where(Position.symbol == symbol))
        pos = pos.scalars().first()
        
        if pos.status == PositionStatus.CLOSED:
            print(f"SUCCESS: Position Closed! PnL: {pos.pnl}")
        else:
            print(f"FAILURE: Position still {pos.status}")

async def main():
    await run_scenario("Long Trade", "TAKE_PROFIT")
    await run_scenario("Long Trade", "STOP_LOSS")

if __name__ == "__main__":
    asyncio.run(main())
