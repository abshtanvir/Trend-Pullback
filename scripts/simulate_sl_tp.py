import asyncio
import sys
import os
from unittest.mock import MagicMock, AsyncMock, patch
from sqlalchemy import delete, select

# Add project root to path so imports work
sys.path.append(os.getcwd())

# Mock pandas_ta before importing app modules
sys.modules["pandas_ta"] = MagicMock()

from app.db.session import AsyncSessionLocal
from app.db.models import Position, PositionSide, PositionStatus, Trade, Fill
from app.services.engine import ExecutionService
from app.core.config import settings, AppMode
from datetime import datetime

async def main():
    print("--- Starting TP/SL Simulation ---")
    
    # 1. Force Paper Mode
    settings.MODE = AppMode.PAPER
    
    # 2. Clear existing data for BTCUSDT to ensure clean state
    async with AsyncSessionLocal() as db:
        print("Cleaning up old BTCUSDT data (Fills -> Trades -> Positions)...")
        # cleanup order: Fills -> Trades -> Positions due to FK constraints
        await db.execute(delete(Fill).where(Fill.symbol == "BTCUSDT"))
        await db.execute(delete(Trade).where(Trade.symbol == "BTCUSDT"))
        await db.execute(delete(Position).where(Position.symbol == "BTCUSDT"))
        await db.commit()
        
        # 3. Create Dummy OPEN Position (LONG @ 50,000)
        # We also create a "Lifecycle Trade" because the engine expects it for PnL tracking
        print("Seeding dummy LONG Position (Entry: 50k, SL: 49k, TP: 52k)...")
        
        pos = Position(
            symbol="BTCUSDT",
            side=PositionSide.LONG,
            status=PositionStatus.OPEN,
            entry_price=50000.0,
            current_qty=0.1,
            initial_qty=0.1,
            leverage=10,
            stop_loss_price=49000.0,
            take_profit_price=52000.0,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(pos)
        await db.commit()
        await db.refresh(pos)
        
        trade = Trade(
            symbol="BTCUSDT",
            side=PositionSide.LONG,
            qty=0.1,
            entry_price=50000.0,
            status=PositionStatus.OPEN,
            opened_at=datetime.utcnow(),
            total_fees=0.0,
            mode="PAPER",
            strategy="Simulation",
            position_id=pos.id
        )
        db.add(trade)
        await db.commit()
        print(f"-> Created Position ID {pos.id} & Trade ID {trade.id}")

    # 4. Run Engine Cycle with Price Drop to 48,500 (Below 49k SL)
    print("\nSimulating Price Drop to 48,500 (Triggers SL)...")
    
    # We patch MarketDataService to return our specific price
    with patch("app.services.engine.MarketDataService") as MockMarket:
        mock_instance = MockMarket.return_value
        
        # Mock fetch_candles to return something valid-ish (returns a MagicMock which acts like DF)
        mock_instance.fetch_candles = AsyncMock(return_value=MagicMock())
        
        # Mock get_latest_price to return 48500.0
        mock_instance.get_latest_price = AsyncMock(return_value=48500.0)
        
        # Instantiate Service
        service = ExecutionService()
        
        # Execute Cycle
        await service.run_cycle("BTCUSDT")
        
    print("\nSimulation Cycle Complete.")
    
    # 5. Verify Result
    async with AsyncSessionLocal() as db:
        # Re-query instead of refresh because pos is detached
        result = await db.execute(select(Position).where(Position.id == pos.id))
        pos = result.scalars().first()
        
        print(f"Final Position Status: {pos.status}")
        
        if pos.status == PositionStatus.CLOSED:
            print("SUCCESS: Position Closed!")
        else:
            print("FAILURE: Position still OPEN.")

if __name__ == "__main__":
    asyncio.run(main())
