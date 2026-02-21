import logging
from sqlalchemy import select, and_
from datetime import datetime, timedelta
import uuid
from app.db.session import AsyncSessionLocal
from app.services.market_data import MarketDataService
from app.services.risk_manager import RiskManager
from app.strategies.trend_pullback import VolatilityTrendStrategy
from app.exchange.base import ExchangeAdapter
from app.exchange.paper import PaperExchange
from app.exchange.binance_adapter import BinanceExchange
from app.core.config import settings, AppMode
from app.domain.schemas import SignalType, TradeSide
from app.db.models import Position, Trade, Fill, PositionStatus, OrderType, PositionSide, DecisionEvent

logger = logging.getLogger(__name__)

class ExecutionService:
    def __init__(self):
        self.strategy = VolatilityTrendStrategy()
        
        # Initialize Exchange
        if settings.MODE == AppMode.PAPER:
            self.exchange = PaperExchange()
        else:
            self.exchange = BinanceExchange()

    async def close_position(self, symbol: str, reason: str, force: bool = False):
        async with AsyncSessionLocal() as db:
            # 1. Get DB Position
            result = await db.execute(select(Position).where(
                Position.symbol == symbol, 
                Position.status == PositionStatus.OPEN
            ))
            db_pos = result.scalars().first()
            if not db_pos:
                return

            logger.info(f"Closing position for {symbol}. Reason: {reason}")
            
            # 2. Execute Market Close
            close_side = TradeSide.SHORT if db_pos.side == PositionSide.LONG else TradeSide.LONG
            try:
                # We assume full close for simplicity
                order = await self.exchange.place_market_order(symbol, close_side, db_pos.current_qty)
                
                # 3. Validation & PnL Calc
                closed_at = datetime.utcnow()
                exit_price = order.price
                entry_price = db_pos.entry_price
                qty = order.qty
                
                # Calculate PnL (Gross)
                if db_pos.side == PositionSide.LONG:
                    pnl_gross = (exit_price - entry_price) * qty
                else:
                    pnl_gross = (entry_price - exit_price) * qty
                
                # Fees
                close_fee = order.fee
                
                # 4. Update Lifecycle Trade
                trade_res = await db.execute(select(Trade).where(
                    Trade.position_id == db_pos.id,
                    Trade.status == PositionStatus.OPEN
                ))
                db_trade = trade_res.scalars().first()
                
                total_fees = close_fee
                pnl_net = pnl_gross - close_fee
                roi = 0.0
                
                if db_trade:
                    total_fees += db_trade.total_fees # Add open fees
                    pnl_net = pnl_gross - total_fees
                    
                    # ROI % = Net PnL / Margin Used * 100
                    margin_used = db_trade.margin_used if db_trade.margin_used and db_trade.margin_used > 0 else 1.0
                    roi = (pnl_net / margin_used) * 100
                    
                    db_trade.status = PositionStatus.CLOSED
                    db_trade.closed_at = closed_at
                    db_trade.exit_price = exit_price
                    db_trade.realized_pnl = pnl_net
                    db_trade.realized_pnl_gross = pnl_gross
                    db_trade.realized_pnl_net = pnl_net
                    db_trade.roi_percent = roi
                    db_trade.total_fees = total_fees
                    db_trade.exit_reason = reason
                
                # 5. Create Fill (Close)
                fill = Fill(
                    symbol=symbol,
                    side=PositionSide.SHORT if close_side == TradeSide.SHORT else PositionSide.LONG,
                    qty=qty,
                    price=exit_price,
                    fee=close_fee,
                    mode=str(settings.MODE),
                    kind="CLOSE",
                    reason=reason,
                    order_id=order.order_id,
                    trade_id=db_trade.id if db_trade else None
                )
                db.add(fill)
                
                # 6. Update Position
                db_pos.status = PositionStatus.CLOSED
                db_pos.closed_at = closed_at
                db_pos.pnl = pnl_net
                
                await db.commit()
                
                logger.info(f"CLOSED {symbol} Net PnL: {db_pos.pnl:.2f} ROI: {roi:.2f}% Reason: {reason}")
                
            except Exception as e:
                logger.error(f"Failed to close position {symbol}: {e}")
                # Optional: If exchange fails, maybe don't close DB position?

    async def _execute_entry(self, symbol: str, signal):
        async with AsyncSessionLocal() as db:
            risk = RiskManager(db)
            
            # Double check if position exists (race condition check)
            result = await db.execute(select(Position).where(
                Position.symbol == symbol, 
                Position.status == PositionStatus.OPEN
            ))
            if result.scalars().first():
                logger.warning(f"Skipping entry for {symbol}, position already exists.")
                return

            logger.info("Checking risk for entry...")
            if not await risk.check_entry_allowed(symbol):
                return
            
            logger.info("Risk check passed. Calculating size...")
            balance = await self.exchange.get_balance()
            qty = risk.calculate_position_size(balance.total_wallet_balance, signal.price, signal.stop_loss)
            logger.info(f"Calculated Qty: {qty} based on Balance: {balance.total_wallet_balance}")
            
            if qty <= 0:
                logger.warning(f"Calculated qty 0 for {symbol}. Entry aborted.")
                return

            side = TradeSide.LONG if signal.signal_type == SignalType.ENTRY_LONG else TradeSide.SHORT
            
            try:
                # 1. Place Order
                order = await self.exchange.place_market_order(symbol, side, qty)
                
                # Calculation
                leverage = settings.LEVERAGE_CAP # Or from signal
                entry_price = order.price
                filled_qty = order.qty
                notional = entry_price * filled_qty
                margin_used = notional / leverage
                
                entry_atr = signal.metadata.get("atr", 0.0)
                if not entry_atr:
                    logger.warning(f"Warning: ATR missing from signal metadata for {symbol}. Trade management might be impaired.")
                    
                # Calculate deterministic SL/TP using the exact entry price
                if side == TradeSide.LONG:
                    sl_price = entry_price - (1.0 * entry_atr)
                    tp_price = entry_price + (3.0 * entry_atr)
                else:
                    sl_price = entry_price + (1.0 * entry_atr)
                    tp_price = entry_price - (3.0 * entry_atr)

                # 2. Record Position
                db_pos = Position(
                    symbol=symbol,
                    side=PositionSide.LONG if side == TradeSide.LONG else PositionSide.SHORT,
                    status=PositionStatus.OPEN,
                    entry_price=entry_price,
                    current_qty=filled_qty,
                    initial_qty=filled_qty,
                    leverage=leverage,
                    margin_used=margin_used,
                    stop_loss_price=sl_price,
                    take_profit_price=tp_price,
                    unrealized_pnl=0.0,
                    entry_atr=entry_atr,
                    best_price=entry_price,
                    moved_to_breakeven=False
                )
                db.add(db_pos)
                await db.commit()
                await db.refresh(db_pos)
                
                # 3. Create Lifecycle Trade
                trade = Trade(
                    symbol=symbol,
                    side=PositionSide.LONG if side == TradeSide.LONG else PositionSide.SHORT,
                    qty=filled_qty,
                    entry_price=entry_price,
                    status=PositionStatus.OPEN,
                    opened_at=datetime.utcnow(),
                    total_fees=order.fee,
                    leverage=leverage,
                    margin_used=margin_used,
                    mode=str(settings.MODE),
                    strategy="TrendPullback",
                    position_id=db_pos.id
                )
                db.add(trade)
                await db.commit()
                await db.refresh(trade)
                
                # 4. Create Fill (Open)
                fill = Fill(
                    symbol=symbol,
                    side=PositionSide.LONG if side == TradeSide.LONG else PositionSide.SHORT,
                    qty=filled_qty,
                    price=entry_price,
                    fee=order.fee,
                    mode=str(settings.MODE),
                    kind="OPEN",
                    reason="SIGNAL",
                    order_id=order.order_id,
                    trade_id=trade.id
                )
                db.add(fill)
                await db.commit()
                
                logger.info(f"OPENED {side} {symbol} @ {order.price} Qty: {qty}")
                
            except Exception as e:
                logger.error(f"Entry Execution Failed for {symbol}: {e}")


    async def run_cycle(self, symbol: str):
        async with AsyncSessionLocal() as db:
            market = MarketDataService(db)
            
            # 1. Update Price & Market Data
            # logger.info(f"Analyzing market data for {symbol}...")
            df_1h = await market.fetch_candles(symbol, "1h")
            df_15m = await market.fetch_candles(symbol, "15m")
            current_price = await market.get_latest_price(symbol)
            
            if isinstance(self.exchange, PaperExchange):
                self.exchange.update_price(symbol, current_price)
            
            # 2. Check Existing Position (SL/TP)
            result = await db.execute(select(Position).where(
                Position.symbol == symbol, Position.status == PositionStatus.OPEN
            ))
            pos = result.scalars().first()
            
            cooldown_active = False
            cooldown_remaining = 0.0
            
            # Check Cooldown (Simple mock for now, or implement detailed logic later if needed)
            # For now, let's assume no cooldown unless we just hit SL.
            # Real implementation would check a CooldownService or DB.
            # But requirements say: "Implement an event stream... Cooldown after STOP_LOSS"
            # We need to check if we are in cooldown.
            # Let's check the LAST closed trade for this symbol.
            
            # Cooldown Check
            last_trade_res = await db.execute(select(Trade).where(
                Trade.symbol == symbol,
                Trade.status == PositionStatus.CLOSED
            ).order_by(Trade.closed_at.desc()))
            last_trade = last_trade_res.scalars().first()
            
            if last_trade and last_trade.exit_reason == "STOP_LOSS":
                passed_mins = (datetime.utcnow() - last_trade.closed_at).total_seconds() / 60
                if passed_mins < settings.COOLDOWN_MINUTES:
                    cooldown_active = True
                    cooldown_remaining = settings.COOLDOWN_MINUTES - passed_mins

            
            if pos:
                # 2a. SL/TP Monitor & Trailing Management
                # Use candle extremes if available, otherwise current_price
                current_high = current_price
                current_low = current_price
                if not df_15m.empty:
                    current_high = float(df_15m.iloc[-1]['high'])
                    current_low = float(df_15m.iloc[-1]['low'])
                
                exit_reason = None
                
                # A & B) Evaluate Hits (Conservative: check STOP first)
                if pos.side == PositionSide.LONG:
                    if pos.stop_loss_price and current_low <= pos.stop_loss_price:
                        exit_reason = "TRAIL_STOP" if pos.best_price > pos.entry_price else "STOP_LOSS"
                    elif pos.take_profit_price and current_high >= pos.take_profit_price:
                        exit_reason = "TAKE_PROFIT"
                elif pos.side == PositionSide.SHORT:
                    if pos.stop_loss_price and current_high >= pos.stop_loss_price:
                        exit_reason = "TRAIL_STOP" if pos.best_price < pos.entry_price else "STOP_LOSS"
                    elif pos.take_profit_price and current_low <= pos.take_profit_price:
                        exit_reason = "TAKE_PROFIT"
                
                # If SL/TP hit, close independent of signal
                if exit_reason:
                    logger.info(f"Position Exit Triggered: {symbol} hit {exit_reason}. SL:{pos.stop_loss_price:.2f} TP:{pos.take_profit_price:.2f} High:{current_high:.2f} Low:{current_low:.2f}")
                    await self.close_position(symbol, exit_reason)
                    return
                
                # C, D, E) Position still open -> Manage trailing & breakeven state
                needs_update = False
                atr = pos.entry_atr if pos.entry_atr else (current_price * 0.01) # fallback safely
                
                if pos.side == PositionSide.LONG:
                    # Update Best Price
                    if current_high > pos.best_price:
                        pos.best_price = current_high
                        needs_update = True
                        
                    # Break-Even Rule (+0.5 ATR)
                    if not pos.moved_to_breakeven and current_price >= pos.entry_price + (0.5 * atr):
                        pos.moved_to_breakeven = True
                        if pos.stop_loss_price is None or pos.entry_price > pos.stop_loss_price:
                            pos.stop_loss_price = pos.entry_price
                            needs_update = True
                            
                    # Trailing Stop (0.5 ATR behind Best Price)
                    trail_stop = pos.best_price - (0.5 * atr)
                    if pos.stop_loss_price is None or trail_stop > pos.stop_loss_price:
                        pos.stop_loss_price = trail_stop
                        needs_update = True
                        
                elif pos.side == PositionSide.SHORT:
                    # Update Best Price
                    if current_low < pos.best_price:
                        pos.best_price = current_low
                        needs_update = True
                        
                    # Break-Even Rule (+0.5 ATR)
                    if not pos.moved_to_breakeven and current_price <= pos.entry_price - (0.5 * atr):
                        pos.moved_to_breakeven = True
                        if pos.stop_loss_price is None or pos.entry_price < pos.stop_loss_price:
                            pos.stop_loss_price = pos.entry_price
                            needs_update = True
                            
                    # Trailing Stop (0.5 ATR behind Best Price)
                    trail_stop = pos.best_price + (0.5 * atr)
                    if pos.stop_loss_price is None or trail_stop < pos.stop_loss_price:
                        pos.stop_loss_price = trail_stop
                        needs_update = True
                        
                if needs_update:
                    await db.commit()
                    logger.info(f"Position Managed {symbol} ({pos.side}): Best={pos.best_price:.2f}, SL={pos.stop_loss_price:.2f}, BE={pos.moved_to_breakeven}, ATR={atr:.2f}")

                # 3. Generate Signal if still open (to check for flip)
                # For simplicity, if position is open, we generally HOLD unless FLIP.
                # But to fill the "Observability" requirement, we MUST analyze every cycle.
                pass
            
            # 5. Run Analysis (Always run to generate DecisionEvent)
            strat_result = self.strategy.analyze(symbol, df_1h, df_15m)
            
            # Override decision if we have a position -> "HOLD" (unless flip logic, which is complex)
            # For this task, let's focus on ENTRY decisions.
            # If we are already in position, the decision is technically "HOLD" (or "ALREADY_IN").
            # But let's respect what strategy says. 
            
            # Override decision if Cooldown
            if cooldown_active and strat_result.decision == "ENTER":
                strat_result.decision = "REJECT"
                strat_result.reason = "COOLDOWN"
                # Metrics?
                MetricsService().increment_counter("blocked_cooldown")
            
            # 5a. Determine Candle Status
            # Assuming df_15m has 'timestamp' or index. pandas_ta usually preserves it.
            # We need to verify if the last row is "closed".
            # Usually strict backends use `start_time` as index.
            # Close time = start_time + 15m.
            # If Close time > Now, it's open.
            
            using_closed = False
            candle_close_time = None
            if not df_15m.empty:
                 # Check if index is datetime
                 last_ts = df_15m.index[-1]
                 if isinstance(last_ts, datetime):
                     candle_close_time = last_ts # approximation, depends on market data source
                     # If using Binance data, it's open time.
                     # Let's assume index is Open Time.
                     # 15m candle closes at Open + 15m
                     candle_close_time = last_ts + timedelta(minutes=15)
                     if candle_close_time <= datetime.utcnow():
                         using_closed = True
                     else:
                         using_closed = False
            
            # 5b. Persist DecisionEvent
            cycle_id = str(uuid.uuid4())[:8]
            
            signal_dir = strat_result.signal_direction
            
            # If we have a position, force decision to HOLD if strategy said ENTER?
            # Or if strategy said REJECT, it matches.
            if pos and strat_result.decision == "ENTER":
                 # If same side -> HOLD
                 # If opposite side -> SIGNAL_FLIP (but we need to handle it)
                 # For now, let's log what the strategy WANTED to do.
                 pass

            event = DecisionEvent(
                cycle_id=cycle_id,
                symbol=symbol,
                timeframe="15m",
                signal_direction=signal_dir,
                decision=strat_result.decision,
                reject_reason=strat_result.reason,
                adx_value=strat_result.adx,
                adx_threshold=strat_result.adx_threshold,
                ema50=strat_result.ema50,
                ema200=strat_result.ema200, # Added
                close_price=strat_result.close,
                high_price=strat_result.high, # Added
                low_price=strat_result.low, # Added
                rsi_value=strat_result.rsi, # Added
                prev_high=strat_result.prev_high,
                prev_low=strat_result.prev_low,
                
                # Diagnostics JSON
                diagnostics={
                    "trend_long": strat_result.trend_long,
                    "trend_short": strat_result.trend_short,
                    "close_above_ema50": strat_result.close_above_ema50,
                    "close_below_ema50": strat_result.close_below_ema50,
                    "touched_ema_long": strat_result.touched_ema_long,
                    "touched_ema_short": strat_result.touched_ema_short,
                    "rsi_ok_long": strat_result.rsi_ok_long,
                    "rsi_ok_short": strat_result.rsi_ok_short,
                    "fail_reason": strat_result.reason_details
                },

                cooldown_active=cooldown_active,
                cooldown_remaining_minutes=cooldown_remaining,
                using_closed_candle=using_closed,
                candle_close_time_utc=candle_close_time,
                server_time_utc=datetime.utcnow()
            )
            db.add(event)
            await db.commit()
            
            # Publish to Redis
            try:
                import json
                import redis.asyncio as redis
                r = redis.from_url(settings.REDIS_URL, decode_responses=True)
                
                # Convert to dict for JSON
                event_dict = {
                    "cycle_id": cycle_id,
                    "symbol": symbol,
                    "timeframe": "15m",
                    "signal_direction": signal_dir,
                    "decision": strat_result.decision,
                    "reject_reason": strat_result.reason,
                    "adx_value": strat_result.adx,
                    "adx_threshold": strat_result.adx_threshold,
                    "rsi_value": strat_result.rsi, # Added
                    
                    "diagnostics": {
                        "trend_long": strat_result.trend_long,
                        "trend_short": strat_result.trend_short,
                        "close_above_ema50": strat_result.close_above_ema50,
                        "close_below_ema50": strat_result.close_below_ema50,
                        "touched_ema_long": strat_result.touched_ema_long,
                        "touched_ema_short": strat_result.touched_ema_short,
                        "rsi_ok_long": strat_result.rsi_ok_long,
                        "rsi_ok_short": strat_result.rsi_ok_short,
                        "fail_reason": strat_result.reason_details
                    },
                    
                    "cooldown_active": cooldown_active,
                    "cooldown_remaining": cooldown_remaining,
                    "using_closed_candle": using_closed,
                    "timestamp": datetime.utcnow().isoformat()
                }
                await r.publish("strategy_events", json.dumps(event_dict))
                await r.close()
            except Exception as e:
                logger.error(f"Failed to publish event to Redis: {e}")

            # 5c. Log Decision
            logger.info(f"STRATEGY_DECISION cycle={cycle_id} symbol={symbol} signal={signal_dir} decision={strat_result.decision} reason={strat_result.reason} adx={strat_result.adx:.2f} closed_candle={using_closed}")
            
            # 6. Execute if ENTER
            if strat_result.decision == "ENTER" and strat_result.signal:
                
                if pos:
                    # Check for Flip
                    signal_side = PositionSide.LONG if strat_result.signal.signal_type == SignalType.ENTRY_LONG else PositionSide.SHORT
                    if pos.side != signal_side:
                        logger.info(f"Flipping position for {symbol}")
                        await self.close_position(symbol, "SIGNAL_FLIP")
                        await self._execute_entry(symbol, strat_result.signal)
                else:
                    await self._execute_entry(symbol, strat_result.signal)
