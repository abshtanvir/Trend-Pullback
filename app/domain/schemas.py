from pydantic import BaseModel, ConfigDict
from enum import Enum
from typing import Optional, Dict, Any
from datetime import datetime

class TradeSide(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"

class SignalType(str, Enum):
    ENTRY_LONG = "ENTRY_LONG"
    ENTRY_SHORT = "ENTRY_SHORT"
    EXIT_LONG = "EXIT_LONG"
    EXIT_SHORT = "EXIT_SHORT"
    NEUTRAL = "NEUTRAL"

class Signal(BaseModel):
    symbol: str
    signal_type: SignalType
    price: float
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    metadata: Dict[str, Any] = {}

class AccountBalance(BaseModel):
    total_wallet_balance: float
    available_balance: float
    unrealized_pnl: float

class OrderResult(BaseModel):
    order_id: str
    symbol: str
    status: str
    price: float
    qty: float
    side: str
    fee: float = 0.0
    realized_pnl: Optional[float] = None

class BotConfigUpdate(BaseModel):
    mode: Optional[str] = None # PAPER, LIVE
    symbols: Optional[list[str]] = None
    risk_per_trade_pct: Optional[float] = None
    max_open_positions: Optional[int] = None
    max_daily_loss_pct: Optional[float] = None
    leverage_cap: Optional[int] = None
    # Strategy settings
    sl_atr_mult: Optional[float] = None
    tp_atr_mult: Optional[float] = None
    trailing_stop_enabled: Optional[bool] = None
    trailing_atr_mult: Optional[float] = None
    slippage_bps: Optional[float] = None
    fee_bps: Optional[float] = None


class PositionResponse(BaseModel):
    id: int
    symbol: str
    side: str
    status: str
    entry_price: float
    current_qty: float
    initial_qty: float
    leverage: int
    margin_used: Optional[float] = 0.0
    
    stop_loss_price: Optional[float] = None
    take_profit_price: Optional[float] = None
    
    entry_atr: Optional[float] = None
    best_price: Optional[float] = None
    moved_to_breakeven: bool = False
    
    opened_at: Optional[datetime] = None
    updated_at: datetime
    closed_at: Optional[datetime] = None
    pnl: float = 0.0 # Realized PnL (or current PnL if open? Position.pnl stores realized. Unrealized is computed)
    
    # Computed Fields
    mark_price: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    duration_seconds: float
    
    # Risk Metrics
    sl_dist_price: Optional[float] = None
    sl_dist_pct: Optional[float] = None
    sl_risk_usdt: Optional[float] = None
    
    tp_dist_price: Optional[float] = None
    tp_dist_pct: Optional[float] = None
    tp_reward_usdt: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)

class FillResponse(BaseModel):
    id: int
    symbol: str
    side: str
    qty: float
    price: float
    fee: float = 0.0
    kind: str # OPEN, CLOSE
    reason: Optional[str] = None
    timestamp: datetime
    order_id: Optional[str] = None
    mode: str
    
    model_config = ConfigDict(from_attributes=True)

class TradeResponse(BaseModel):
    id: int
    symbol: str
    side: str
    qty: float
    
    entry_price: float
    exit_price: Optional[float] = None
    
    realized_pnl: Optional[float] = None
    realized_pnl_gross: Optional[float] = None
    realized_pnl_net: Optional[float] = None
    roi_percent: Optional[float] = None
    
    total_fees: float = 0.0
    leverage: Optional[int] = 1
    margin_used: Optional[float] = 0.0
    
    status: str # OPEN, CLOSED
    exit_reason: Optional[str] = None
    
    opened_at: datetime
    closed_at: Optional[datetime] = None
    
    mode: str
    strategy: Optional[str] = None
    position_id: Optional[int] = None
    
    # Computed
    duration_seconds: Optional[float] = None


class DecisionSchema(BaseModel):
    id: int
    ts_utc: datetime
    cycle_id: str # UUID or similar logic
    symbol: str
    timeframe: str
    signal_direction: str
    decision: str
    reject_reason: Optional[str] = None
    
    adx_value: Optional[float] = None
    adx_threshold: Optional[float] = None
    ema50: Optional[float] = None
    ema200: Optional[float] = None
    close_price: Optional[float] = None
    high_price: Optional[float] = None
    low_price: Optional[float] = None
    rsi_value: Optional[float] = None
    prev_high: Optional[float] = None
    prev_low: Optional[float] = None
    
    diagnostics: Optional[Dict[str, Any]] = None # JSON blob for detailed flags
    
    
    cooldown_active: bool
    cooldown_remaining_minutes: float
    using_closed_candle: bool
    candle_close_time_utc: Optional[datetime] = None
    server_time_utc: datetime

    model_config = ConfigDict(from_attributes=True)

class CooldownResponse(BaseModel):
    symbol: str
    cooldown_active: bool
    minutes_remaining: float
    last_stop_loss_time: Optional[datetime] = None
