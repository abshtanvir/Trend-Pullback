import pytest
from unittest.mock import MagicMock, AsyncMock, patch
import sys

# Mock pandas_ta to avoid import errors if not installed in environment
sys.modules["pandas_ta"] = MagicMock()

from datetime import datetime
from app.services.engine import ExecutionService
from app.db.models import Position, Trade, PositionSide, PositionStatus
from app.domain.schemas import Signal, SignalType
from app.core.config import settings, AppMode

@pytest.mark.asyncio
async def test_scenario_leverage_entry_and_margin(mock_db_session):
    """
    Scenario 1: Entry with Leverage
    - Config leverage = 10
    - Price = 50000, Wallet = 10000
    - Risk 1% = 100 USDT.
    - Stop Loss distance = 1000 (2%).
    - Position Size = Risk / (Entry - SL) = 100 / 1000 = 0.1 BTC? 
      Wait, Risk = Qty * (Entry - SL). 100 = Qty * 1000 => Qty = 0.1.
    - Notional = 0.1 * 50000 = 5000.
    - Margin Used = 5000 / 10 = 500.
    """
    settings.LEVERAGE_CAP = 10
    settings.MODE = AppMode.PAPER
    
    # Mock Risk Manager and AsyncSessionLocal
    with patch("app.services.engine.RiskManager") as MockRisk, \
         patch("app.services.engine.AsyncSessionLocal") as MockSessionLocal:
        
        # Setup DB Context Manager
        MockSessionLocal.return_value.__aenter__.return_value = mock_db_session
        MockSessionLocal.return_value.__aexit__.return_value = None
        
        risk_instance = MockRisk.return_value
        risk_instance.check_entry_allowed = AsyncMock(return_value=True)
        risk_instance.calculate_position_size = MagicMock(return_value=0.1)
        
        # Mock Exchange
        with patch("app.services.engine.PaperExchange") as MockExchange:
            exchange_instance = MockExchange.return_value
            exchange_instance.place_market_order = AsyncMock()
            exchange_instance.place_market_order.return_value.price = 50000.0
            exchange_instance.place_market_order.return_value.qty = 0.1
            exchange_instance.place_market_order.return_value.fee = 2.5 # 0.05% of 5000
            exchange_instance.place_market_order.return_value.order_id = "oid_1"
            exchange_instance.get_balance = AsyncMock()
            exchange_instance.get_balance.return_value.total_wallet_balance = 10000.0

            service = ExecutionService()
            service.exchange = exchange_instance
            
            # Setup DB mocks
            mock_db_session.execute.return_value.scalars.return_value.first.return_value = None # No existing pos
            
            signal = Signal(
                symbol="BTCUSDT",
                signal_type=SignalType.ENTRY_LONG,
                price=50000.0,
                stop_loss=49000.0,
                take_profit=52000.0
            )
            
            await service._execute_entry("BTCUSDT", signal)
            
            # Assertions
            # Check Position created with correct fields
            # We need to capture the object passed to db.add
            # Since mock_db_session is a fixture, we can inspect calls.
            
            adds = mock_db_session.add.call_args_list
            # Expect Position, Trade, Fill
            pos = next((a[0][0] for a in adds if isinstance(a[0][0], Position)), None)
            trade = next((a[0][0] for a in adds if isinstance(a[0][0], Trade)), None)
            
            assert pos is not None
            assert pos.leverage == 10
            assert pos.entry_price == 50000.0
            assert pos.current_qty == 0.1
            # Margin = (50000 * 0.1) / 10 = 500
            assert pos.margin_used == 500.0
            
            assert trade is not None
            assert trade.leverage == 10
            assert trade.margin_used == 500.0
            assert trade.status == PositionStatus.OPEN

@pytest.mark.asyncio
async def test_scenario_tp_hit_pnl(mock_db_session):
    """
    Scenario 2: TP Hit
    - Long @ 50000, Qty 0.1
    - TP @ 52000.
    - Exit Price = 52000.
    - Gross PnL = (52000 - 50000) * 0.1 = 200 USDT.
    - Open Fee = 2.5, Close Fee = 2.6 (approx). Total Fees = 5.1.
    - Net PnL = 200 - 5.1 = 194.9.
    - Margin = 500.
    - ROI = 194.9 / 500 = 38.98%.
    """
    # Setup Existing Position & Trade
    pos = Position(
        id=1, symbol="BTCUSDT", side=PositionSide.LONG, status=PositionStatus.OPEN,
        entry_price=50000.0, current_qty=0.1, leverage=10, margin_used=500.0,
        stop_loss_price=49000.0, take_profit_price=52000.0
    )
    trade = Trade(
        id=1, symbol="BTCUSDT", side=PositionSide.LONG, status=PositionStatus.OPEN,
        entry_price=50000.0, qty=0.1, leverage=10, margin_used=500.0,
        total_fees=2.5, position_id=1
    )
    
    with patch("app.services.engine.AsyncSessionLocal") as MockSessionLocal:
        MockSessionLocal.return_value.__aenter__.return_value = mock_db_session
        MockSessionLocal.return_value.__aexit__.return_value = None

        with patch("app.services.engine.PaperExchange") as MockExchange:
            exchange_instance = MockExchange.return_value
            exchange_instance.place_market_order = AsyncMock()
            exchange_instance.place_market_order.return_value.price = 52000.0
            exchange_instance.place_market_order.return_value.qty = 0.1
            exchange_instance.place_market_order.return_value.fee = 2.6
            exchange_instance.place_market_order.return_value.order_id = "oid_close"

            service = ExecutionService()
            service.exchange = exchange_instance
            
            # Mock DB queries
            # 1. Select Position (OPEN)
            # 2. Select Trade (OPEN)
            mock_db_session.execute.return_value.scalars.return_value.first.side_effect = [pos, trade]
            
            await service.close_position("BTCUSDT", "TAKE_PROFIT")
        
        # Verified updated fields
        assert trade.status == PositionStatus.CLOSED
        assert trade.exit_price == 52000.0
        assert trade.realized_pnl_gross == 200.0
        assert trade.total_fees == 5.1 # 2.5 + 2.6
        assert trade.realized_pnl_net == 194.9
        assert abs(trade.roi_percent - 38.98) < 0.01

@pytest.mark.asyncio
async def test_scenario_sl_hit_short(mock_db_session):
    """
    Scenario 3: Short SL Hit
    - Short @ 50000, Qty 0.1
    - SL @ 51000.
    - Exit Price = 51000.
    - Gross PnL = (Entry - Exit) * Qty = (50000 - 51000) * 0.1 = -1000 * 0.1 = -100 USDT.
    - Fees ~ 5.
    - Net PnL = -105.
    - Margin = 500.
    - ROI = -105 / 500 = -21%.
    """
    pos = Position(
        id=2, symbol="BTCUSDT", side=PositionSide.SHORT, status=PositionStatus.OPEN,
        entry_price=50000.0, current_qty=0.1, leverage=10, margin_used=500.0,
        stop_loss_price=51000.0, take_profit_price=48000.0
    )
    trade = Trade(
        id=2, symbol="BTCUSDT", side=PositionSide.SHORT, status=PositionStatus.OPEN,
        entry_price=50000.0, qty=0.1, leverage=10, margin_used=500.0,
        total_fees=2.5, position_id=2
    )

    with patch("app.services.engine.AsyncSessionLocal") as MockSessionLocal:
        MockSessionLocal.return_value.__aenter__.return_value = mock_db_session
        MockSessionLocal.return_value.__aexit__.return_value = None

        with patch("app.services.engine.PaperExchange") as MockExchange:
            service = ExecutionService()
            service.exchange = MockExchange.return_value
            service.exchange.place_market_order = AsyncMock()
            service.exchange.place_market_order.return_value.price = 51000.0 # SL Hit
            service.exchange.place_market_order.return_value.qty = 0.1
            service.exchange.place_market_order.return_value.fee = 2.55 # approx
            
            mock_db_session.execute.return_value.scalars.return_value.first.side_effect = [pos, trade]
            
            await service.close_position("BTCUSDT", "STOP_LOSS")
        
        assert trade.status == PositionStatus.CLOSED
        assert trade.realized_pnl_gross == -100.0
        assert trade.total_fees == 5.05
        assert trade.realized_pnl_net == -105.05
        # ROI = -105.05 / 500 = -0.2101 => -21.01%
        assert abs(trade.roi_percent - (-21.01)) < 0.01
