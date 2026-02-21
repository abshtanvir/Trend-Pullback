from fastapi import FastAPI, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.config import settings
from app.db.session import get_db, engine, Base, AsyncSessionLocal
from app.db.models import Position, Trade, Fill

app = FastAPI(title="Crypto Futures Bot API")

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    # 1. DB Init
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    
    # 2. Logging Setup
    from app.core.logging import redis_handler
    # Attach to root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    # Avoid duplicate handlers
    if redis_handler not in root_logger.handlers:
        root_logger.addHandler(redis_handler)
        
    # 3. Sync Bot Status to Redis from DB
    import redis
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(BotSetting).where(BotSetting.key == "BOT_ACTIVE"))
            setting = result.scalars().first()
            active = "true" if setting and json.loads(setting.value) else "false"
            r.set("bot_active", active)
            settings.BOT_ACTIVE = (active == "true")
    except Exception as e:
        print(f"Startup Redis Sync Error: {e}")

@app.get("/health")
def health_check():
    return {"status": "ok", "mode": settings.MODE, "bot_active": settings.BOT_ACTIVE}

from app.domain.schemas import BotConfigUpdate, PositionResponse, TradeResponse, FillResponse
from app.db.models import BotSetting, PositionSide, PositionStatus
from app.services.market_data import MarketDataService
from sqlalchemy.orm import joinedload
from sqlalchemy import desc
import json
import logging
from datetime import datetime, timezone

# ... config endpoints ...

@app.get("/config")
async def get_config(db: AsyncSession = Depends(get_db)):
    # Try to load overrides from DB
    result = await db.execute(select(BotSetting))
    db_settings = result.scalars().all()
    
    config_dict = settings.model_dump()
    for s in db_settings:
        # Update in-memory config based on DB (simplified sync)
        if s.key in config_dict:
            # Simple type conversion
            val = json.loads(s.value)
            config_dict[s.key] = val
            # Update singleton (be careful in production with concurrency, for this bot it's fine)
            setattr(settings, s.key, val)
            
    return config_dict

@app.post("/config")
async def update_config(update: BotConfigUpdate, db: AsyncSession = Depends(get_db)):
    # update in-memory
    update_data = update.model_dump(exclude_unset=True)
    
    for key, value in update_data.items():
        if hasattr(settings, key.upper()):
            key_upper = key.upper()
            setattr(settings, key_upper, value)
            
            # Persist to DB
            stmt = select(BotSetting).where(BotSetting.key == key_upper)
            result = await db.execute(stmt)
            obj = result.scalar_one_or_none()
            
            if not obj:
                obj = BotSetting(key=key_upper, value=json.dumps(value))
                db.add(obj)
            else:
                obj.value = json.dumps(value)
                
    await db.commit()
    return settings.model_dump()

@app.get("/balance")
async def get_balance():
    from app.services.engine import ExecutionService
    # This creates a new service instance, which creates a new PaperExchange instance
    # WARNING: PaperExchange in memory is per-instance.
    # The API service instance is separate from Worker instance.
    # PROD: This should query DB or shared Redis for balance if persisted.
    # Current Paper implementation is in-memory and ephemeral per instance.
    # However, for "checking initial config", this works.
    # For real shared balance in Paper mode, we need Redis persistence (TODO).
    # For this task (set 1000), showing the config value or initialized value is enough.
    
    service = ExecutionService()
    bal = await service.exchange.get_balance()
    return {"balance": bal}

@app.get("/positions", response_model=list[PositionResponse])
async def get_positions(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Position).where(Position.status == PositionStatus.OPEN))
    positions = result.scalars().all()
    
    market_service = MarketDataService(db)
    
    response = []
    for pos in positions:
        # 1. Get Mark Price
        mark_price = await market_service.get_latest_price(pos.symbol)
        if mark_price == 0:
            mark_price = pos.entry_price # Fallback to entry if no market data
            
        # 2. Compute PnL
        unrealized_pnl = 0.0
        if pos.side == PositionSide.LONG:
            unrealized_pnl = (mark_price - pos.entry_price) * pos.current_qty
        else:
            unrealized_pnl = (pos.entry_price - mark_price) * pos.current_qty
            
        unrealized_pnl_pct = 0.0
        cost_basis = pos.entry_price * pos.current_qty
        if cost_basis > 0:
            unrealized_pnl_pct = (unrealized_pnl / cost_basis) * 100.0 * pos.leverage
            
            
        # 3. Time
        # Ensure pos.opened_at is correct logic (it is utcnow in model)
        opened_at = pos.opened_at
        if opened_at:
            if opened_at.tzinfo:
                opened_at = opened_at.replace(tzinfo=None)
            duration = (datetime.utcnow() - opened_at).total_seconds()
        else:
            duration = 0.0
        
        # 4. Metrics
        sl_dist_price = None
        sl_dist_pct = None
        sl_risk_usdt = None
        
        if pos.stop_loss_price:
            if pos.side == PositionSide.LONG:
                sl_dist_price = mark_price - pos.stop_loss_price
                sl_risk_usdt = abs(pos.entry_price - pos.stop_loss_price) * pos.current_qty
            else:
                sl_dist_price = pos.stop_loss_price - mark_price
                sl_risk_usdt = abs(pos.stop_loss_price - pos.entry_price) * pos.current_qty
                
            if mark_price > 0:
                sl_dist_pct = (sl_dist_price / mark_price) * 100.0

        tp_dist_price = None
        tp_dist_pct = None
        tp_reward_usdt = None
        
        if pos.take_profit_price:
            if pos.side == PositionSide.LONG:
                tp_dist_price = pos.take_profit_price - mark_price
                tp_reward_usdt = abs(pos.take_profit_price - pos.entry_price) * pos.current_qty
            else:
                tp_dist_price = mark_price - pos.take_profit_price
                tp_reward_usdt = abs(pos.entry_price - pos.take_profit_price) * pos.current_qty
                
            if mark_price > 0:
                tp_dist_pct = (tp_dist_price / mark_price) * 100.0

        response.append(PositionResponse(
            id=pos.id,
            symbol=pos.symbol,
            side=pos.side.value,
            status=pos.status.value,
            entry_price=pos.entry_price,
            current_qty=pos.current_qty,
            initial_qty=pos.initial_qty,
            leverage=pos.leverage,
            stop_loss_price=pos.stop_loss_price,
            take_profit_price=pos.take_profit_price,
            opened_at=pos.opened_at,
            updated_at=pos.updated_at,
            closed_at=pos.closed_at,
            pnl=pos.pnl,
            mark_price=mark_price,
            unrealized_pnl=unrealized_pnl,
            unrealized_pnl_pct=unrealized_pnl_pct,
            duration_seconds=duration,
            sl_dist_price=sl_dist_price,
            sl_dist_pct=sl_dist_pct,
            sl_risk_usdt=sl_risk_usdt,
            tp_dist_price=tp_dist_price,
            tp_dist_pct=tp_dist_pct,
            tp_reward_usdt=tp_reward_usdt,
            margin_used=pos.margin_used if pos.margin_used and pos.margin_used > 0 else (
                (pos.entry_price * pos.current_qty) / pos.leverage if pos.leverage > 0 else 0.0
            )
        ))
        
    return response

@app.get("/trades", response_model=list[TradeResponse])
async def get_trades(db: AsyncSession = Depends(get_db)):
    # Return Closed Trades by default? Or all logic trades.
    # User requirement: Trade history page showing only CLOSED trades by default
    # But for now, let's return all, frontend can filter or we can filter in DB if params added.
    # Let's filter for CLOSED trades to map to "Trades History" usually implies closed.
    # But to match existing logic sort of (return all).
    # Let's return all and let FE filter or Sort by closed.
    
    result = await db.execute(select(Trade).options(joinedload(Trade.position)).order_by(desc(Trade.opened_at)))
    trades = result.scalars().all()
    
    response = []
    for t in trades:
        duration = 0.0
        if t.opened_at:
             start = t.opened_at
             end = t.closed_at if t.closed_at else datetime.utcnow()
             duration = (end - start).total_seconds()
        
        response.append(TradeResponse(
            id=t.id,
            symbol=t.symbol,
            side=t.side.value,
            qty=t.qty,
            entry_price=t.entry_price,
            exit_price=t.exit_price,
            realized_pnl=t.realized_pnl,
            realized_pnl_gross=t.realized_pnl_gross,
            realized_pnl_net=t.realized_pnl_net,
            roi_percent=t.roi_percent,
            total_fees=t.total_fees,
            leverage=t.leverage,
            margin_used=t.margin_used,
            status=t.status.value,
            exit_reason=t.exit_reason,
            opened_at=t.opened_at,
            closed_at=t.closed_at,
            mode=t.mode,
            strategy=t.strategy,
            position_id=t.position_id,
            duration_seconds=duration
        ))
        
    return response

@app.get("/fills", response_model=list[FillResponse])
async def get_fills(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Fill).order_by(desc(Fill.timestamp)))
    fills = result.scalars().all()
    
    return [FillResponse.model_validate(f) for f in fills]

# --- Bot Control & Logs ---

@app.get("/logs")
def get_logs():
    from app.core.logging import redis_handler
    if isinstance(redis_handler, logging.Handler):
        return {"logs": redis_handler.get_logs()}
    return {"logs": ["Log handler not initialized"]}

@app.get("/bot/metrics")
def get_bot_metrics():
    from app.services.metrics import MetricsService
    metrics = MetricsService()
    return metrics.get_all_metrics()

@app.get("/bot/status")
def get_bot_status():
    import redis
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        active = r.get("bot_active") == "true"
        return {"active": active}
    except:
        return {"active": False}

@app.post("/bot/start")
async def start_bot(db: AsyncSession = Depends(get_db)):
    import redis
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        r.set("bot_active", "true")
    except:
        pass
    
    settings.BOT_ACTIVE = True
    logging.info("MANUAL: Bot Started")
    # Persist
    # We could reuse the update_config logic or just direct DB update
    stmt = select(BotSetting).where(BotSetting.key == "BOT_ACTIVE")
    result = await db.execute(stmt)
    obj = result.scalar_one_or_none()
    
    if not obj:
        obj = BotSetting(key="BOT_ACTIVE", value=json.dumps(True))
        db.add(obj)
    else:
        obj.value = json.dumps(True)
    await db.commit()
    
    return {"status": "started", "active": True}

@app.post("/bot/stop")
async def stop_bot(db: AsyncSession = Depends(get_db)):
    import redis
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        r.set("bot_active", "false")
    except:
        pass

    settings.BOT_ACTIVE = False
    logging.info("MANUAL: Bot Stopped")
    
    stmt = select(BotSetting).where(BotSetting.key == "BOT_ACTIVE")
    result = await db.execute(stmt)
    obj = result.scalar_one_or_none()
    
    if not obj:
        obj = BotSetting(key="BOT_ACTIVE", value=json.dumps(False))
        db.add(obj)
    else:
        obj.value = json.dumps(False)
    await db.commit()
    
    return {"status": "stopped", "active": False}

# --- Activity & Observability ---

from app.domain.schemas import DecisionSchema, CooldownResponse
from app.db.models import DecisionEvent
from fastapi.responses import StreamingResponse
import asyncio

@app.get("/activity/decisions", response_model=list[DecisionSchema])
async def get_decisions(limit: int = 50, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(DecisionEvent).order_by(desc(DecisionEvent.ts_utc)).limit(limit))
    return result.scalars().all()

@app.get("/activity/decisions/stream")
async def stream_decisions():
    """
    Server-Sent Events (SSE) stream for strategy decisions.
    """
    async def event_generator():
        import redis.asyncio as redis
        try:
            r = redis.from_url(settings.REDIS_URL, decode_responses=True)
            pubsub = r.pubsub()
            await pubsub.subscribe("strategy_events")
            
            # Yield initial connection message
            yield f"data: {json.dumps({'type': 'connected', 'timestamp': datetime.utcnow().isoformat()})}\n\n"
            
            async for message in pubsub.listen():
                if message["type"] == "message":
                    yield f"data: {message['data']}\n\n"
        except asyncio.CancelledError:
            print("SSE Client disconnected")
            # Cleanup if needed
        except Exception as e:
            print(f"SSE Error: {e}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
            
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/metrics/filters")
def get_filter_metrics():
    from app.services.metrics import MetricsService
    metrics = MetricsService()
    # Add extra context if needed, e.g. last cycle time?
    data = metrics.get_all_metrics()
    data["timestamp"] = datetime.utcnow().isoformat()
    return data

@app.get("/cooldowns", response_model=list[CooldownResponse])
async def get_cooldowns(db: AsyncSession = Depends(get_db)):
    # Return cooldown status for configured symbols
    # We need access to Config to know symbols
    # For now, let's query the DecisionEvents or Trades?
    # Better: Query latest trade for each symbol in Config.symbols
    
    symbols = settings.TRADING_SYMBOLS
    response = []
    
    for symbol in symbols:
        # Check last close
        res = await db.execute(select(Trade).where(
            Trade.symbol == symbol,
            Trade.status == PositionStatus.CLOSED
        ).order_by(Trade.closed_at.desc()))
        last_trade = res.scalars().first()
        
        active = False
        remaining = 0.0
        last_loss_time = None
        
        if last_trade and last_trade.exit_reason == "STOP_LOSS":
            passed_mins = (datetime.utcnow() - last_trade.closed_at).total_seconds() / 60
            if passed_mins < settings.COOLDOWN_MINUTES:
                active = True
                remaining = settings.COOLDOWN_MINUTES - passed_mins
                last_loss_time = last_trade.closed_at
        
        response.append(CooldownResponse(
            symbol=symbol,
            cooldown_active=active,
            minutes_remaining=remaining,
            last_stop_loss_time=last_loss_time
        ))
        
    return response

# --- Debug / Simulation ---

@app.post("/debug/force_sl")
async def force_sl(symbol: str, db: AsyncSession = Depends(get_db)):
    """
    Forcefully close a position as STOP_LOSS to trigger cooldown.
    Or if no position, create a fake CLOSED trade with SL.
    """
    # 1. Close existing Open Position
    result = await db.execute(select(Position).where(
        Position.symbol == symbol, Position.status == PositionStatus.OPEN
    ))
    pos = result.scalars().first()
    
    if pos:
        # Simulate SL Close
        # We need ExecutionService. But here we are in API.
        # We can hack DB directly or call service (need exchange mock?).
        # Let's create a fake entry in DB to Simulate the event.
        pos.status = PositionStatus.CLOSED
        pos.closed_at = datetime.utcnow()
        pos.pnl = -100.0 # Loss
        
        # Find Trade
        t_res = await db.execute(select(Trade).where(Trade.position_id == pos.id))
        trade = t_res.scalars().first()
        if trade:
            trade.status = PositionStatus.CLOSED
            trade.exit_reason = "STOP_LOSS" # TRIGGER COOLDOWN
            trade.closed_at = datetime.utcnow()
        
        await db.commit()
        return {"status": "ok", "message": f"Position for {symbol} closed as STOP_LOSS. Cooldown should be active."}
    else:
        # Create a fake historical trade
        fake_trade = Trade(
            symbol=symbol,
            side=PositionSide.LONG,
            qty=1.0,
            entry_price=100.0,
            status=PositionStatus.CLOSED,
            opened_at=datetime.utcnow(),
            closed_at=datetime.utcnow(), # NOW -> Active Cooldown
            exit_reason="STOP_LOSS",
            mode="DEBUG"
        )
        db.add(fake_trade)
        await db.commit()
        return {"status": "ok", "message": f"Created fake historical SL trade for {symbol}. Cooldown should be active."}

@app.post("/debug/emit_test_decision")
async def emit_test_decision():
    """
    Emit a test event to SSE channel
    """
    import redis.asyncio as redis
    import uuid
    r = redis.from_url(settings.REDIS_URL, decode_responses=True)
    
    event = {
        "cycle_id": "TEST-" + str(uuid.uuid4())[:8],
        "symbol": "BTCUSDT",
        "timeframe": "15m",
        "signal_direction": "LONG",
        "decision": "ENTER",
        "reject_reason": "NONE",
        "adx_value": 35.0,
        "adx_threshold": 25.0,
        "rsi_value": 55.0, # Mock
        "diagnostics": {
            "trend_long": True,
            "trend_short": False,
            "close_above_ema50": True,
            "close_below_ema50": False,
            "touched_ema_long": True,
            "touched_ema_short": False,
            "rsi_ok_long": True,
            "rsi_ok_short": False,
            "fail_reason": "NONE"
        },
        "cooldown_active": False,
        "timestamp": datetime.utcnow().isoformat(),
        "is_test": True
    }
    
    await r.publish("strategy_events", json.dumps(event))
    await r.close()
    return {"status": "ok", "event": event}

@app.post("/debug/force_direction")
async def force_direction(symbol: str, side: str, price: float = 50000.0, db: AsyncSession = Depends(get_db)):
    """
    Force an entry for testing LONG/SHORT paths.
    Bypasses strategy logic and filters.
    Side: LONG or SHORT
    """
    from app.services.engine import ExecutionService
    from app.domain.schemas import Signal, SignalType
    from app.core.config import AppMode
    # 1. Force Paper Mode for Safety
    original_mode = settings.MODE
    settings.MODE = AppMode.PAPER
    
    try:
        service = ExecutionService()
        
        # If Paper, update price so execution works
        from app.exchange.paper import PaperExchange
        if isinstance(service.exchange, PaperExchange):
            service.exchange.update_price(symbol, price)

        # Mock Signal
        sig_type = SignalType.ENTRY_LONG if side.upper() == "LONG" else SignalType.ENTRY_SHORT
        # SL/TP for safety in object, logical values
        sl = price * 0.98 if side.upper() == "LONG" else price * 1.02
        tp = price * 1.03 if side.upper() == "LONG" else price * 0.97
        
        signal = Signal(
            symbol=symbol,
            signal_type=sig_type,
            price=price,
            stop_loss=sl,
            take_profit=tp,
            metadata={"reason": "DEBUG_FORCE"}
        )
        
        # We need to call _execute_entry. It is async.
        # It handles DB session internally.
        await service._execute_entry(symbol, signal)
        return {"status": "ok", "message": f"Forced {side} entry for {symbol} triggered (PAPER MODE forced)."}
        
    except Exception as e:
        return {"status": "error", "message": str(e)}
    finally:
        # Restore Mode
        settings.MODE = original_mode
