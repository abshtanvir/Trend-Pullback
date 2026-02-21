import pandas as pd
import pandas_ta as ta
from app.domain.schemas import Signal, SignalType
from typing import Optional
from app.core.config import settings
from app.services.metrics import MetricsService
import logging

logger = logging.getLogger(__name__)

from dataclasses import dataclass

@dataclass
class StrategyResult:
    decision: str # ENTER, REJECT, HOLD
    signal: Optional[Signal] = None
    reason: str = "NONE"
    signal_direction: str = "NONE"
    
    # Debug / Visibility
    adx: float = 0.0
    adx_threshold: float = 0.0
    ema50: float = 0.0
    ema200: float = 0.0 # Added
    close: float = 0.0
    high: float = 0.0 # Added
    low: float = 0.0 # Added
    rsi: float = 0.0 # Added
    prev_high: float = 0.0
    prev_low: float = 0.0
    trend_filter: str = "NEUTRAL"
    
    # Detailed Diagnostics
    trend_long: bool = False
    trend_short: bool = False
    close_above_ema50: bool = False
    close_below_ema50: bool = False
    touched_ema_long: bool = False
    touched_ema_short: bool = False
    rsi_ok_long: bool = False
    rsi_ok_short: bool = False
    
    reason_details: str = "" # LONG_FAIL=... SHORT_FAIL=...

class VolatilityTrendStrategy:
    """
    Timeframes: 1h trend + 15m entry
    Indicators:
     - EMA200 (1h) -> Trend filter
     - EMA50 (15m) -> Pullback Baseline
     - ATR(14) (15m) -> Volatility / Stop Loss
     - RSI(14) (15m) -> Momentum / Overbought/Overweight check
    """

    def analyze(self, symbol: str, df_1h: pd.DataFrame, df_15m: pd.DataFrame) -> StrategyResult:
        result = StrategyResult(decision="HOLD", reason="NONE")
        
        if df_1h.empty or df_15m.empty:
            result.reason = "NO_DATA"
            return result

        # 1. Calc Indicators
        # 1H Trend
        df_1h['EMA200'] = ta.ema(df_1h['close'], length=200)
        
        # 15m Entry
        df_15m['EMA50'] = ta.ema(df_15m['close'], length=50)
        df_15m['ATR'] = ta.atr(df_15m['high'], df_15m['low'], df_15m['close'], length=14)
        df_15m['RSI'] = ta.rsi(df_15m['close'], length=14)
        adx_df = ta.adx(df_15m['high'], df_15m['low'], df_15m['close'], length=14)
        df_15m['ADX'] = adx_df['ADX_14']
        
        # Get latest rows
        last_1h = df_1h.iloc[-1]
        last_15m = df_15m.iloc[-1]
        prev_15m = df_15m.iloc[-2]

        current_price = last_15m['close']
        atr = last_15m['ATR']
        
        # Populate Metrics in Result
        result.adx = last_15m['ADX']
        result.adx_threshold = float(settings.ADX_THRESHOLD)
        result.ema50 = last_15m['EMA50']
        result.ema200 = last_1h['EMA200'] # Populated
        result.close = current_price
        result.high = last_15m['high']
        result.low = last_15m['low']
        result.rsi = last_15m['RSI']
        result.prev_high = prev_15m['high']
        result.prev_low = prev_15m['low']
        
        
        # Determine Trend Bias
        trend_long = bool(last_1h['close'] > last_1h['EMA200'])
        trend_short = bool(last_1h['close'] < last_1h['EMA200'])
        
        result.trend_long = trend_long
        result.trend_short = trend_short
        
        if trend_long:
            result.trend_filter = "LONG"
        elif trend_short:
             result.trend_filter = "SHORT"
        
        # --- ENTRY CONDITIONS PRE-CALC ---
        result.close_above_ema50 = bool(last_15m['close'] > last_15m['EMA50'])
        result.close_below_ema50 = bool(last_15m['close'] < last_15m['EMA50'])
        
        result.touched_ema_long = bool(last_15m['low'] <= last_15m['EMA50'] * 1.002)
        result.touched_ema_short = bool(last_15m['high'] >= last_15m['EMA50'] * 0.998)
        
        result.rsi_ok_long = bool(last_15m['RSI'] < 60)
        result.rsi_ok_short = bool(last_15m['RSI'] > 40)

        # ENTRY CONDITIONS
        # LONG:
        long_signal_formed = (
            result.trend_long and
            result.close_above_ema50 and
            result.touched_ema_long and
            result.rsi_ok_long
        )
        
        # SHORT:
        short_signal_formed = (
            result.trend_short and
            result.close_below_ema50 and
            result.touched_ema_short and
            result.rsi_ok_short
        )
        
        metrics = MetricsService()

        if long_signal_formed:
             result.signal_direction = "LONG"
             metrics.increment_counter("signals_long")
             logger.info(f"{symbol}: Candidate LONG signal detected. Checking filters...")
        elif short_signal_formed:
             result.signal_direction = "SHORT"
             metrics.increment_counter("signals_short")
             logger.info(f"{symbol}: Candidate SHORT signal detected. Checking filters...")

        if not long_signal_formed and not short_signal_formed:
             result.decision = "HOLD"
             result.reason = "NO_SIGNAL"
             
             # Diagnose Failure
             long_fail = f"trend={int(result.trend_long)} close={int(result.close_above_ema50)} touch={int(result.touched_ema_long)} rsi={int(result.rsi_ok_long)}"
             short_fail = f"trend={int(result.trend_short)} close={int(result.close_below_ema50)} touch={int(result.touched_ema_short)} rsi={int(result.rsi_ok_short)}"
             result.reason_details = f"L[{long_fail}] S[{short_fail}]"
             
             # Log the reason details clearly
             logger.info(f"{symbol} NO_SIGNAL: {result.reason_details}")
             
             return result
             
             # Optional Log
             # logger.info(f"{symbol} NO_SIGNAL: {result.reason_details}")
             
             return result

        # A signal IS formed. Now check filters.
        
        # 1. ADX Filter
        if result.adx < settings.ADX_THRESHOLD:
            result.decision = "REJECT"
            result.reason = "ADX"
            metrics.increment_counter("blocked_adx")
            
            if result.signal_direction == "LONG":
                metrics.increment_counter("blocked_long_adx")
            elif result.signal_direction == "SHORT":
                metrics.increment_counter("blocked_short_adx")
                
            return result
            
        # 2. Momentum Filter
        momentum_ok = False
        if long_signal_formed:
            momentum_ok = (last_15m['close'] > last_15m['EMA50'] and last_15m['close'] > prev_15m['high'])
        elif short_signal_formed:
            momentum_ok = (last_15m['close'] < last_15m['EMA50'] and last_15m['close'] < prev_15m['low'])
            
        if not momentum_ok:
            result.decision = "REJECT"
            result.reason = "MOMENTUM"
            metrics.increment_counter("blocked_momentum")
            
            if result.signal_direction == "LONG":
                metrics.increment_counter("blocked_long_momentum")
            elif result.signal_direction == "SHORT":
                metrics.increment_counter("blocked_short_momentum")
                
            return result

        # If we passed all filters -> ENTER
        result.decision = "ENTER"
        metrics.increment_counter("signals_generated")
        if result.signal_direction == "LONG":
             metrics.increment_counter("entered_long")
        elif result.signal_direction == "SHORT":
             metrics.increment_counter("entered_short")
        
        if long_signal_formed:
            stop_loss = current_price - (1.0 * atr)
            take_profit = current_price + (3.0 * atr)
            result.signal = Signal(
                symbol=symbol,
                signal_type=SignalType.ENTRY_LONG,
                price=current_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                metadata={"atr": atr, "ema_1h": last_1h['EMA200'], "adx": result.adx}
            )
            
        elif short_signal_formed:
            stop_loss = current_price + (1.0 * atr)
            take_profit = current_price - (3.0 * atr)
            result.signal = Signal(
                symbol=symbol,
                signal_type=SignalType.ENTRY_SHORT,
                price=current_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                metadata={"atr": atr, "ema_1h": last_1h['EMA200'], "adx": result.adx}
            )
            
        return result

