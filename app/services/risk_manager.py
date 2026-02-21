from app.core.config import settings
from app.db.models import Position, PositionStatus, Trade, TradeSide
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from datetime import datetime, date, timedelta
from app.services.metrics import MetricsService

import logging

logger = logging.getLogger(__name__)

class RiskManager:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def check_entry_allowed(self, symbol: str) -> bool:
        # 1. Max positions check
        query = select(func.count(Position.id)).where(Position.status == PositionStatus.OPEN)
        res = await self.db.execute(query)
        count = res.scalar_one()
        
        if count >= settings.MAX_OPEN_POSITIONS:
            logger.warning(f"Risk check failed: Max open positions reached ({count} >= {settings.MAX_OPEN_POSITIONS})")
            return False

        # 2. Daily Loss Limit
        # Calculate PnL of closed positions TODAY
        # This implementation requires DB persistence of closed trades/positions.
        today = date.today()
        # simplified check: (TODO: better query)
        
        # 3. Cooldown check
        # Check last closed trade for this symbol
        # We want the MOST RECENT trade.
        stmt = select(Trade).where(
            Trade.symbol == symbol,
            Trade.status == PositionStatus.CLOSED,
            Trade.mode == str(settings.MODE)
        ).order_by(desc(Trade.closed_at)).limit(1)
        
        result = await self.db.execute(stmt)
        last_trade = result.scalars().first()
        
        if last_trade and last_trade.exit_reason == "STOP_LOSS":
            if last_trade.closed_at:
                # Ensure closed_at is offset-naive or aware consistent with utcnow
                closed_at = last_trade.closed_at
                if closed_at.tzinfo:
                    closed_at = closed_at.replace(tzinfo=None)
                    
                elapsed = datetime.utcnow() - closed_at
                if elapsed < timedelta(minutes=settings.COOLDOWN_MINUTES):
                    minutes_left = settings.COOLDOWN_MINUTES - (elapsed.total_seconds() / 60)
                    logger.info(f"Entry blocked for {symbol}: Cooldown active ({minutes_left:.1f}m left)")
                    MetricsService().increment_counter("blocked_cooldown")
                    return False
        
        return True

    def calculate_position_size(self, account_balance: float, entry_price: float, stop_loss: float) -> float:
        """
        Risk Based Sizing:
        Risk Amount = Account Balance * Risk%
        Risk Per Unit = |Entry - SL|
        Units = Risk Amount / Risk Per Unit
        """
        risk_amount = account_balance * (settings.RISK_PER_TRADE_PCT / 100.0)
        risk_per_unit = abs(entry_price - stop_loss)
        if risk_per_unit == 0:
            return 0.0
        
        qty = risk_amount / risk_per_unit
        
        # Cap by leverage just in case
        max_notional = account_balance * settings.LEVERAGE_CAP
        if (qty * entry_price) > max_notional:
            qty = max_notional / entry_price
            
        return round(qty, 4) # Rounding for standard pairs (BTC 3 decimals, ETH 2...) - taking 4 for safety
