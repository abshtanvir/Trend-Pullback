from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, JSON, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from datetime import datetime
import enum
from app.db.session import Base

class PositionSide(str, enum.Enum):
    LONG = "LONG"
    SHORT = "SHORT"

TradeSide = PositionSide # Alias for backward compatibility if needed

class OrderType(str, enum.Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"

class OrderStatus(str, enum.Enum):
    NEW = "NEW"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"

class PositionStatus(str, enum.Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"

class MarketData(Base):
    __tablename__ = "market_data"
    
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True)
    timestamp = Column(DateTime, index=True) # Open time
    open = Column(Float)
    high = Column(Float)
    low = Column(Float)
    close = Column(Float)
    volume = Column(Float)
    
class BotRun(Base):
    __tablename__ = "bot_runs"
    
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    symbol = Column(String)
    action_taken = Column(String) # e.g. "BUY_SIGNAL", "NO_ACTION"
    details = Column(JSON) # Snapshot of indicators or logic



class BotSetting(Base):
    __tablename__ = "bot_settings"
    
    key = Column(String, primary_key=True, index=True)
    value = Column(String) # JSON encoded value
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

# Renamed Trade -> Fill (Execution execution event)
class Fill(Base):
    __tablename__ = "fills"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True)
    side = Column(SQLEnum(PositionSide))
    qty = Column(Float)
    price = Column(Float) # Execution Price
    fee = Column(Float, default=0.0)
    
    mode = Column(String, default="PAPER") # PAPER, LIVE
    kind = Column(String) # OPEN, CLOSE
    reason = Column(String, nullable=True) # SIGNAL, SL, TP, MANUAL
    
    timestamp = Column(DateTime, default=datetime.utcnow)
    order_id = Column(String, nullable=True)
    
    # Links
    trade_id = Column(Integer, ForeignKey("trades.id"), nullable=True)
    trade = relationship("Trade", back_populates="fills")

# New: Lifecycle Trade (Entry + Exit)
class Trade(Base):
    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True)
    side = Column(SQLEnum(PositionSide, native_enum=False, length=50))
    qty = Column(Float)
    
    entry_price = Column(Float)
    exit_price = Column(Float, nullable=True)
    
    realized_pnl = Column(Float, nullable=True)
    realized_pnl_gross = Column(Float, nullable=True)
    realized_pnl_net = Column(Float, nullable=True)
    roi_percent = Column(Float, nullable=True)
    
    total_fees = Column(Float, default=0.0)
    leverage = Column(Integer, default=1)
    margin_used = Column(Float, default=0.0)
    
    status = Column(SQLEnum(PositionStatus, native_enum=False, length=50), default=PositionStatus.OPEN) # OPEN, CLOSED
    exit_reason = Column(String, nullable=True) # SL, TP, SIGNAL_FLIP, SIGNAL_OPPOSITE, MANUAL

    opened_at = Column(DateTime, default=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)
    
    mode = Column(String, default="PAPER") # PAPER, LIVE
    strategy = Column(String, nullable=True)

    # Relationships
    fills = relationship("Fill", back_populates="trade")
    
    # We might keep a link to Position if needed, but typically Trade triggers Position creation or corresponds 1:1 in simple bots. 
    # Here, let's say Position represents the "Live" state, and Trade represents the "History" log. 
    # But usually Position 1:N Fills. And 1 Position -> 1 Trade (Lifecycle).
    # Let's keep it simple: Position is the active state manager. Trade is the record.
    # When Position closes, it updates the Trade record.
    
    position_id = Column(Integer, ForeignKey("positions.id"), nullable=True)
    position = relationship("Position", back_populates="trades")


class Position(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String, index=True)
    side = Column(SQLEnum(PositionSide))
    status = Column(SQLEnum(PositionStatus), default=PositionStatus.OPEN)
    
    entry_price = Column(Float)
    current_qty = Column(Float)
    initial_qty = Column(Float)
    
    leverage = Column(Integer, default=1)
    margin_used = Column(Float, default=0.0) # Notional / Leverage
    
    entry_price = Column(Float)
    liquidation_price = Column(Float, nullable=True)
    stop_loss_price = Column(Float, nullable=True)
    take_profit_price = Column(Float, nullable=True)
    
    # ATR Trade Management Additions
    entry_atr = Column(Float, nullable=True)
    best_price = Column(Float, nullable=True)
    moved_to_breakeven = Column(Boolean, default=False)
    
    pnl = Column(Float, default=0.0) # Realized PnL so far (if partial closes)
    unrealized_pnl = Column(Float, default=0.0) # Snapshot for display
    
    opened_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    closed_at = Column(DateTime, nullable=True)

    trades = relationship("Trade", back_populates="position", cascade="all, delete-orphan")
    



class DecisionEvent(Base):
    __tablename__ = "decision_events"

    id = Column(Integer, primary_key=True, index=True)
    ts_utc = Column(DateTime, default=datetime.utcnow, index=True)
    cycle_id = Column(String, index=True) # UUID or similar logic
    symbol = Column(String, index=True)
    timeframe = Column(String) # 15m, 1h
    
    signal_direction = Column(String) # LONG, SHORT, NONE
    decision = Column(String) # ENTER, REJECT, HOLD
    reject_reason = Column(String) # ADX, MOMENTUM, COOLDOWN, RISK, NONE
    
    # Metrics Snapshot
    adx_value = Column(Float, nullable=True)
    adx_threshold = Column(Float, nullable=True)
    ema50 = Column(Float, nullable=True)
    ema200 = Column(Float, nullable=True) # Added
    close_price = Column(Float, nullable=True)
    high_price = Column(Float, nullable=True) # Added
    low_price = Column(Float, nullable=True) # Added
    rsi_value = Column(Float, nullable=True) # Added
    prev_high = Column(Float, nullable=True)
    prev_low = Column(Float, nullable=True)
    
    # Detailed Context (JSON)
    diagnostics = Column(JSON, nullable=True) # Houses boolean flags: trend_long, touched_ema_long, etc.
    
    # Context
    cooldown_active = Column(Boolean, default=False)
    cooldown_remaining_minutes = Column(Float, default=0.0)
    using_closed_candle = Column(Boolean, default=True)
    candle_close_time_utc = Column(DateTime, nullable=True)
    server_time_utc = Column(DateTime, default=datetime.utcnow)

