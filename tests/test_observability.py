
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.engine import ExecutionService
from app.domain.schemas import Signal, SignalType
from app.db.models import DecisionEvent, Position
from datetime import datetime
import pandas as pd

@pytest.mark.asyncio
async def test_decision_event_persistence(mock_db_session):
    # Setup
    # Patch settings.MODE to PAPER so we don't init BinanceExchange
    with patch("app.services.engine.settings.MODE", "PAPER"):
        service = ExecutionService()
    
    # Mock Strategy Result (Detailed)
    # We need to mock the strategy instance on the service
    mock_strategy = MagicMock()
    service.strategy = mock_strategy
    
    # Define returning objects
    class MockResult:
        decision = "ENTER"
        signal = Signal(
            symbol="BTCUSDT", 
            signal_type=SignalType.ENTRY_LONG, 
            price=50000.0, 
            stop_loss=49000.0, 
            take_profit=53000.0,
            metadata={"atr": 100, "adx": 30}
        )
        reason = "NONE"
        adx = 30.0
        adx_threshold = 25.0
        ema50 = 49500.0
        close = 50000.0
        prev_high = 49800.0
        prev_low = 49200.0
        trend_filter = "LONG"
    
    mock_strategy.analyze.return_value = MockResult()
    
    # Mock Redis
    mock_redis_instance = AsyncMock()
    
    # PATCH dependencies
    with patch("redis.asyncio.from_url", return_value=mock_redis_instance), \
         patch("app.services.engine.AsyncSessionLocal") as mock_session_cls, \
         patch("app.services.engine.MarketDataService") as MockMarketClass, \
         patch("app.services.engine.RiskManager") as MockRiskClass:
        
        # Setup Session Mock
        mock_session_cls.return_value.__aenter__.return_value = mock_db_session
        
        # Setup Market Data Mock
        mock_market = AsyncMock()
        # Return dataframe with datetime index
        idx = pd.date_range("2023-01-01", periods=5, freq="15min")
        df_mock = pd.DataFrame({"close": [100]*5}, index=idx)
        mock_market.fetch_candles.return_value = df_mock
        mock_market.get_latest_price.return_value = 50000.0
        MockMarketClass.return_value = mock_market
        
        # Setup Risk Manager Mock
        mock_risk = MagicMock()
        mock_risk.check_entry_allowed = AsyncMock(return_value=True)
        mock_risk.calculate_position_size.return_value = 0.1
        MockRiskClass.return_value = mock_risk
        
        # Setup DB Queries (No existing position)
        mock_db_session.execute.return_value.scalars.return_value.first.return_value = None
        
        # EXECUTE
        await service.run_cycle("BTCUSDT")
        
        # ASSERT
        
        # 1. Check Decision Persistence
        # We expect DB add to be called for DecisionEvent (and likely Position/Trade/Fill)
        # Let's filter calls to add
        decision_event = None
        for call in mock_db_session.add.call_args_list:
            obj = call[0][0]
            if isinstance(obj, DecisionEvent):
                decision_event = obj
                break
        
        assert decision_event is not None
        assert decision_event.symbol == "BTCUSDT"
        assert decision_event.decision == "ENTER"
        assert decision_event.adx_value == 30.0
        assert decision_event.cooldown_active is False
        
        # 2. Check Redis Publish
        assert mock_redis_instance.publish.called
        channel, msg = mock_redis_instance.publish.call_args[0]
        assert channel == "strategy_events"
        assert "BTCUSDT" in msg
        assert "ENTER" in msg

@pytest.mark.asyncio
async def test_decision_event_rejection(mock_db_session):
    service = ExecutionService()
    mock_strategy = MagicMock()
    service.strategy = mock_strategy
    
    class MockResult:
        decision = "REJECT"
        signal = None
        reason = "ADX"
        adx = 15.0
        adx_threshold = 25.0
        ema50 = 50000.0
        close = 50000.0
        prev_high = 0
        prev_low = 0
        trend_filter = "Long"

    mock_strategy.analyze.return_value = MockResult()
    mock_redis_instance = AsyncMock()

    with patch("redis.asyncio.from_url", return_value=mock_redis_instance), \
         patch("app.services.engine.AsyncSessionLocal") as mock_session_cls, \
         patch("app.services.engine.MarketDataService") as MockMarketClass:
        
        mock_session_cls.return_value.__aenter__.return_value = mock_db_session
        mock_market = AsyncMock()
        df_mock = pd.DataFrame({"close": [100]}, index=pd.to_datetime(["2023-01-01"]))
        mock_market.fetch_candles.return_value = df_mock
        mock_market.get_latest_price.return_value = 50000.0
        MockMarketClass.return_value = mock_market
        
        mock_db_session.execute.return_value.scalars.return_value.first.return_value = None
        
        await service.run_cycle("ETHUSDT")
        
        # Verify persistence
        decision_event = None
        for call in mock_db_session.add.call_args_list:
             obj = call[0][0]
             if isinstance(obj, DecisionEvent):
                 decision_event = obj
                 break
        
        assert decision_event is not None
        assert decision_event.decision == "REJECT"
        assert decision_event.reject_reason == "ADX"
        assert decision_event.adx_value == 15.0
