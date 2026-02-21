import sys
from unittest.mock import MagicMock

# Mock pandas_ta before importing app modules that use it
sys.modules["pandas_ta"] = MagicMock()

import pytest
from unittest.mock import AsyncMock, patch
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.engine import ExecutionService
from app.db.models import Position, PositionStatus, PositionSide
from app.domain.schemas import Signal, SignalType
from app.core.config import settings

@pytest.fixture
def mock_db_session():
    mock_session = AsyncMock(spec=AsyncSession)
    # Setup commit/refresh to be awaitable
    mock_session.commit.return_value = None
    mock_session.refresh.return_value = None
    # Explicitly set execute return value to MagicMock to avoid ambiguity
    mock_session.execute.return_value = MagicMock()
    return mock_session

@pytest.mark.asyncio
async def test_single_position_enforcement(mock_db_session):
    # Setup Service
    service = ExecutionService()
    service.exchange = AsyncMock()
    service.strategy = MagicMock()
    
    # Mock Market Data to return non-zero price (avoid div by zero or invalid logic)
    with patch("app.services.engine.MarketDataService") as MockMarket, \
         patch("app.services.engine.AsyncSessionLocal") as MockSessionLocal, \
         patch("app.services.engine.RiskManager") as MockRisk:
             
        # Setup DB Context Manager
        MockSessionLocal.return_value.__aenter__.return_value = mock_db_session
        MockSessionLocal.return_value.__aexit__.return_value = None
        
        # Setup Market Data
        mock_market = MockMarket.return_value
        # Fix: fetch_candles must be an async method (AsyncMock)
        mock_market.fetch_candles = AsyncMock(return_value=MagicMock()) # Dataframe-like
        mock_market.get_latest_price = AsyncMock(return_value=50000.0)
        
        # Setup Risk Manager
        mock_risk = MockRisk.return_value
        mock_risk.check_entry_allowed = AsyncMock(return_value=True)
        mock_risk.calculate_position_size.return_value = 0.1
        
        # Setup Balance
        service.exchange.get_balance.return_value.total_wallet_balance = 10000.0
        service.exchange.place_market_order.return_value = MagicMock(
            order_id="123", price=50000.0, qty=0.1, fee=5.0
        )
        
        # 1. Test: No Position -> Signal -> Entry
        # Mock DB Query: Select Position -> None
        mock_db_session.execute.return_value.scalars.return_value.first.return_value = None
        
        # Signal
        signal = Signal(
            symbol="BTCUSDT",
            signal_type=SignalType.ENTRY_LONG,
            price=50000.0,
            stop_loss=49000.0,
            take_profit=52000.0
        )
        service.strategy.analyze.return_value = signal
        
        await service.run_cycle("BTCUSDT")
        
        # Verify Entry Logic called
        # Check if db.add(position) happened
        assert mock_db_session.add.call_count >= 1
        
        # 2. Test: Existing Position -> Same Signal -> No Action
        # Reset Mocks
        mock_db_session.reset_mock()
        service.exchange.reset_mock()
        
        # Mock existing position
        existing_pos = Position(
            id=1, 
            symbol="BTCUSDT", 
            side=PositionSide.LONG, 
            status=PositionStatus.OPEN,
            current_qty=0.1,
            entry_price=50000.0
        )
        mock_db_session.execute.return_value.scalars.return_value.first.return_value = existing_pos
        
        await service.run_cycle("BTCUSDT")
        
        # Should NOT try to open new position
        service.exchange.place_market_order.assert_not_called()
        
@pytest.mark.asyncio
async def test_flip_on_signal(mock_db_session):
    service = ExecutionService()
    service.exchange = AsyncMock()
    service.strategy = MagicMock()
    
    with patch("app.services.engine.MarketDataService") as MockMarket, \
         patch("app.services.engine.AsyncSessionLocal") as MockSessionLocal, \
         patch("app.services.engine.RiskManager") as MockRisk:
             
        MockSessionLocal.return_value.__aenter__.return_value = mock_db_session
        
        # Fix Market Data Mocks
        mock_market = MockMarket.return_value
        mock_market.fetch_candles = AsyncMock(return_value=MagicMock())
        mock_market.get_latest_price = AsyncMock(return_value=50000.0)
        
        MockRisk.return_value.check_entry_allowed = AsyncMock(return_value=True)
        MockRisk.return_value.calculate_position_size.return_value = 0.1
        
        service.exchange.get_balance.return_value.total_wallet_balance = 10000.0
        service.exchange.place_market_order.return_value = MagicMock(
            order_id="124", price=50000.0, qty=0.1, fee=5.0
        )

        # Enable Flip
        original_flip = settings.FLIP_ON_SIGNAL
        settings.FLIP_ON_SIGNAL = True
        
        try:
            # Mock Existing LONG
            existing_pos = Position(
                id=1, 
                symbol="BTCUSDT", 
                side=PositionSide.LONG, 
                status=PositionStatus.OPEN,
                current_qty=0.1,
                entry_price=50000.0
            )
            
            # Setup DB Mock for multiple calls
            # 1. run_cycle checks pos -> returns existing_pos
            # 2. close_position checks pos -> returns existing_pos
            # 3. _execute_entry checks pos -> returns None (after close logic, or assume mock updated? No, manual mock)
            # In validation, we might just verify calls.
            
            # Mock Trade for close_position
            existing_trade = MagicMock()
            existing_trade.total_fees = 0.0
            existing_trade.id = 1
            
            mock_db_session.execute.return_value.scalars.return_value.first.side_effect = [
                existing_pos, # run_cycle check
                existing_pos, # close_position check
                existing_trade, # close_position check Trade
                None # _execute_entry check (race condition check)
            ]
            
            # Signal SHORT (Opposite)
            signal = Signal(
                symbol="BTCUSDT",
                signal_type=SignalType.ENTRY_SHORT,
                price=50000.0, 
                stop_loss=51000.0
            )
            service.strategy.analyze.return_value = signal
            
            await service.run_cycle("BTCUSDT")
            
            # Verify Close Called (place_market_order with opposite side)
            # Verify Open Called
            assert service.exchange.place_market_order.call_count == 2
            
        finally:
            settings.FLIP_ON_SIGNAL = original_flip
