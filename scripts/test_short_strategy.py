import logging
import sys
import asyncio
import pandas as pd
import pandas_ta as ta
from sqlalchemy import text, select
from app.services.engine import ExecutionService
from app.services.market_data import MarketDataService
from app.core.config import settings, AppMode
from app.db.session import AsyncSessionLocal
from app.db.models import Position, Trade, PositionStatus

# Configure Logging
logging.basicConfig(stream=sys.stdout, level=logging.INFO)
logger = logging.getLogger(__name__)

# Monkeypatch Request
def mock_rsi(close, length=None):
    return pd.Series([50.0] * len(close), index=close.index)

ta.rsi = mock_rsi

# Mocks
def generate_downtrend_1h(length=200):
    # Price < EMA200.
    # Let's say Price starts at 200 and drops to 100.
    # EMA200 will be lagging (higher).
    dates = pd.date_range(end=pd.Timestamp.now(), periods=length, freq='1h')
    df = pd.DataFrame(index=dates)
    df['open'] = [200 - (i*0.5) for i in range(length)]
    df['close'] = [199 - (i*0.5) for i in range(length)]
    df['high'] = df['open'] + 1
    df['low'] = df['close'] - 1
    df['volume'] = 1000
    df['EMA200'] = df['close'] + 50 # Force EMA above price
    return df

def generate_short_entry_15m(length=50):
    # Short Condition:
    # Close < EMA50
    # High >= EMA50 * 0.998 (Touch)
    # RSI > 40 (Mocked to 50)
    
    dates = pd.date_range(end=pd.Timestamp.now(), periods=length, freq='15min')
    df = pd.DataFrame(index=dates)
    
    # Flat price around 100
    values = [100.0] * length
    df['close'] = values
    df['open'] = values
    df['high'] = values
    df['low'] = values
    df['volume'] = 500
    
    # EMA50 ~ 100.
    # We want valid signal at the end.
    # Last candle:
    # EMA50 is 100.
    # We need Close < 100. Let's say 99.
    # We need High >= 99.8 (approx). Let's say 100.5.
    
    df.iloc[-1, df.columns.get_loc('close')] = 99.0
    df.iloc[-1, df.columns.get_loc('high')] = 100.5 # Touches 100
    df.iloc[-1, df.columns.get_loc('low')] = 98.0
    
    return df

async def run_scenario(scenario_name, exit_type):
    print(f"\n=== Running Scenario: {scenario_name} ({exit_type}) ===")
    
    symbol = "SHORTTEST"
    
    # 1. Clean DB
    async with AsyncSessionLocal() as db:
        await db.execute(text("DELETE FROM trades"))
        await db.execute(text("DELETE FROM positions"))
        await db.commit()
        
    # 2. Setup Service
    settings.MODE = AppMode.PAPER
    service = ExecutionService()
    
    # 3. Mock Data
    original_fetch = MarketDataService.fetch_candles
    original_price = MarketDataService.get_latest_price
    
    async def mock_fetch(self, s, interval):
        if interval == '1h':
            return generate_downtrend_1h()
        else:
            return generate_short_entry_15m()
            
    async def mock_price_entry(self, s):
        return 99.0

    MarketDataService.fetch_candles = mock_fetch
    MarketDataService.get_latest_price = mock_price_entry
    
    # 4. Trigger Entry
    print("[1] Triggering Short Entry...")
    await service.run_cycle(symbol)
    
    # Verify Open
    async with AsyncSessionLocal() as db:
        pos = await db.execute(select(Position).where(Position.symbol == symbol, Position.status == PositionStatus.OPEN))
        pos = pos.scalars().first()
        if pos:
            print(f"SUCCESS: Position Opened! {pos.side} @ {pos.entry_price} (TP: {pos.take_profit_price}, SL: {pos.stop_loss_price})")
        else:
            print("FAILURE: No Position Opened.")
            return

    # 5. Trigger Exit
    print(f"[2] Triggering {exit_type}...")
    
    async def mock_price_exit(self, s):
        if exit_type == "TAKE_PROFIT":
            return 1.0 # Crash price to 1 (profit for short)
        else:
            return 200.0 # Pump price to 200 (loss for short)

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
    await run_scenario("Short Trade", "TAKE_PROFIT")
    await run_scenario("Short Trade", "STOP_LOSS")

if __name__ == "__main__":
    asyncio.run(main())
