import pytest
import pandas as pd
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime

from app.services.engine import ExecutionService
from app.db.models import Position, PositionSide, PositionStatus

@pytest.fixture
def base_long_position():
    return Position(
        id=1, symbol="BTCUSDT", side=PositionSide.LONG, status=PositionStatus.OPEN,
        entry_price=100.0,
        stop_loss_price=90.0, # Entry - 1.0 ATR
        take_profit_price=130.0, # Entry + 3 ATR
        entry_atr=10.0,
        best_price=100.0,
        moved_to_breakeven=False
    )

@pytest.fixture
def base_short_position():
    return Position(
        id=2, symbol="BTCUSDT", side=PositionSide.SHORT, status=PositionStatus.OPEN,
        entry_price=100.0,
        stop_loss_price=110.0, # Entry + 1.0 ATR
        take_profit_price=70.0, # Entry - 3 ATR
        entry_atr=10.0,
        best_price=100.0,
        moved_to_breakeven=False
    )

async def simulate_cycle(service, mock_db_session, pos, high, low, current_price=None):
    if current_price is None:
        current_price = (high + low) / 2.0
        
    df = pd.DataFrame([{"high": high, "low": low}])
    
    with patch("app.services.engine.AsyncSessionLocal") as MockSessionLocal, \
         patch("app.services.engine.MarketDataService") as MockMarket:
         
        MockSessionLocal.return_value.__aenter__.return_value = mock_db_session
        MockSessionLocal.return_value.__aexit__.return_value = None
        
        market = MockMarket.return_value
        market.fetch_candles = AsyncMock(return_value=df)
        market.get_latest_price = AsyncMock(return_value=current_price)
        
        # Db setup
        pos_res = MagicMock()
        pos_res.scalars.return_value.first.return_value = pos if pos.status == PositionStatus.OPEN else None
        
        last_trade_res = MagicMock()
        last_trade_res.scalars.return_value.first.return_value = None
        
        mock_db_session.execute.side_effect = [pos_res, last_trade_res]
        
        # Strategy mock
        service.strategy.analyze.return_value.decision = "HOLD"
        service.strategy.analyze.return_value.reason = "NONE"
        service.strategy.analyze.return_value.adx = 0
        service.strategy.analyze.return_value.adx_threshold = 0
        service.strategy.analyze.return_value.ema50 = 0
        service.strategy.analyze.return_value.ema200 = 0
        service.strategy.analyze.return_value.close = current_price
        service.strategy.analyze.return_value.high = high
        service.strategy.analyze.return_value.low = low
        service.strategy.analyze.return_value.rsi = 0
        service.strategy.analyze.return_value.prev_high = 0
        service.strategy.analyze.return_value.prev_low = 0
        service.strategy.analyze.return_value.trend_long = False
        service.strategy.analyze.return_value.trend_short = False
        service.strategy.analyze.return_value.reason_details = ""
        
        await service.run_cycle(pos.symbol)

@pytest.mark.asyncio
async def test_long_breakeven_trigger(mock_db_session, base_long_position):
    service = ExecutionService()
    service.close_position = AsyncMock()
    service.strategy.analyze = MagicMock()
    pos = base_long_position
    
    # 1. Price moves up +0.4 ATR (104.0), not enough for BE
    await simulate_cycle(service, mock_db_session, pos, high=104.0, low=102.0, current_price=104.0)
    assert not pos.moved_to_breakeven
    assert pos.best_price == 104.0
    # Trail candidate = 104.0 - 5.0(0.5 ATR) = 99.0. This is > 85.0, so it tightens immediately.
    assert pos.stop_loss_price == 99.0
    assert not service.close_position.called

    # 2. Price hits +0.5 ATR (105.0) => Breakeven triggers
    await simulate_cycle(service, mock_db_session, pos, high=105.0, low=103.0, current_price=105.0)
    assert pos.moved_to_breakeven
    assert pos.best_price == 105.0
    # BE moves it to 100.0. Trail candidate is 105.0 - 5.0 = 100.0. Both yield 100.0.
    assert pos.stop_loss_price == 100.0
    
@pytest.mark.asyncio
async def test_long_best_price_and_trailing(mock_db_session, base_long_position):
    service = ExecutionService()
    service.close_position = AsyncMock()
    service.strategy.analyze = MagicMock()
    pos = base_long_position
    
    # Price flies to 110 (+1.0 ATR). BE should trigger AND Trailing stop should update
    # Trail candidate = 110 - 0.5(10) = 105. BE candidate = 100. Trail candidate wins.
    await simulate_cycle(service, mock_db_session, pos, high=110.0, low=108.0, current_price=110.0)
    assert pos.moved_to_breakeven
    assert pos.best_price == 110.0
    assert pos.stop_loss_price == 105.0
    
    # Price drops to 106. No new best price. SL stays at 105.
    await simulate_cycle(service, mock_db_session, pos, high=107.0, low=106.0, current_price=106.0)
    assert pos.best_price == 110.0
    assert pos.stop_loss_price == 105.0 # NO WIDENING
    
    # Price hits low = 104, SL is hit
    await simulate_cycle(service, mock_db_session, pos, high=106.0, low=104.0, current_price=104.0)
    service.close_position.assert_called_once_with("BTCUSDT", "TRAIL_STOP")

@pytest.mark.asyncio
async def test_long_never_widen_stop(mock_db_session, base_long_position):
    service = ExecutionService()
    service.close_position = AsyncMock()
    service.strategy.analyze = MagicMock()
    pos = base_long_position
    
    # Move SL manually up to test rules (e.g. from 85 -> 95)
    pos.stop_loss_price = 95.0
    
    # Trail candidate = 102 - 5 = 97.
    await simulate_cycle(service, mock_db_session, pos, high=102.0, low=100.0, current_price=102.0)
    assert pos.stop_loss_price == 97.0
    
    # If a buggy logic tried to move trail down, it would fail here.
    # E.g. candle high is 100, trail candidate = 100 - 5 = 95. Should not overwrite 97!
    # Let's mock a candle that doesn't break best price, but is somehow checked.
    await simulate_cycle(service, mock_db_session, pos, high=100.0, low=98.0, current_price=98.0)
    assert pos.stop_loss_price == 97.0 # Remains at highest point.

@pytest.mark.asyncio
async def test_short_symmetry(mock_db_session, base_short_position):
    service = ExecutionService()
    service.close_position = AsyncMock()
    service.strategy.analyze = MagicMock()
    pos = base_short_position
    
    # 1. Price drops to 96 (-0.4 ATR), not enough for BE
    await simulate_cycle(service, mock_db_session, pos, high=98.0, low=96.0, current_price=96.0)
    assert not pos.moved_to_breakeven
    assert pos.best_price == 96.0
    # Trail candidate = 96.0 + 5.0 = 101.0. This is < 115.0, so it tightens immediately.
    assert pos.stop_loss_price == 101.0

    # 2. Price drops to 90 (-1.0 ATR). BE triggers, Trailing overrides BE (90+5 = 95 < 100)
    await simulate_cycle(service, mock_db_session, pos, high=92.0, low=90.0, current_price=90.0)
    assert pos.moved_to_breakeven
    assert pos.best_price == 90.0
    assert pos.stop_loss_price == 95.0 # Trailing tightened risk significantly
    
    # 3. Price bounces to 94. Best price stays 90. Stop stays 95.
    await simulate_cycle(service, mock_db_session, pos, high=94.0, low=93.0, current_price=94.0)
    assert pos.best_price == 90.0
    assert pos.stop_loss_price == 95.0
    
    # 4. Spike to 96 hits STOP_LOSS. (We use high of candle to check Short SL)
    await simulate_cycle(service, mock_db_session, pos, high=96.0, low=94.0, current_price=95.0)
    service.close_position.assert_called_once_with("BTCUSDT", "TRAIL_STOP")
