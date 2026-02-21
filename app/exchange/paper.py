import uuid
from typing import List, Dict
import logging
from app.exchange.base import ExchangeAdapter
from app.domain.schemas import AccountBalance, OrderResult, TradeSide
from app.core.config import settings

logger = logging.getLogger(__name__)

class PaperExchange(ExchangeAdapter):
    def __init__(self):
        # In-memory state for paper trading
        # In a real heavy app, this state might be better in Redis or DB to persist across restarts.
        # For simplicity in this "scaffold", we'll keep it in memory but initialized with config values.
        # This means restarting the worker RESETS paper account unless we persist it.
        # TODO: Persist paper wallet to Redis/DB.
        self.balance = settings.PAPER_INITIAL_BALANCE
        self.positions = {} # symbol -> {qty, entry_price, side, leverage}
        self.orders = [] # Mock open orders
        
        # Mock price cache (updated by market data service usually, but here we might need injestion)
        self.current_prices = {s: 0.0 for s in settings.TRADING_SYMBOLS}

    def update_price(self, symbol: str, price: float):
        self.current_prices[symbol] = price

    async def get_balance(self) -> AccountBalance:
        # Calculate unrealized PnL
        upnl = 0.0
        for symbol, pos in self.positions.items():
            current_price = self.current_prices.get(symbol, pos['entry_price'])
            diff = current_price - pos['entry_price']
            if pos['side'] == TradeSide.SHORT:
                diff = -diff
            upnl += diff * pos['qty']
            
        return AccountBalance(
            total_wallet_balance=self.balance + upnl,
            available_balance=self.balance, # Simplified margin logic
            unrealized_pnl=upnl
        )

    async def get_positions(self) -> List[Dict]:
        # Return standardized list
        active = []
        for sym, pos in self.positions.items():
            if pos['qty'] > 0:
                active.append({
                    "symbol": sym,
                    "positionSide": pos['side'].value, # Binance uses BOTH/LONG/SHORT usually, we stick to direction
                    "positionAmt": pos['qty'] if pos['side'] == TradeSide.LONG else -pos['qty'],
                    "entryPrice": pos['entry_price'],
                    "breakEvenPrice": pos['entry_price'], # simplified
                    "markPrice": self.current_prices.get(sym, 0.0),
                    "unRealizedProfit": 0.0, # Calculated in get_balance or on fly
                    "liquidationPrice": 0.0,
                    "leverage": pos['leverage']
                })
        return active

    async def get_latest_price(self, symbol: str) -> float:
        return self.current_prices.get(symbol, 0.0)

    async def place_market_order(self, symbol: str, side: TradeSide, qty: float, reduce_only: bool = False) -> OrderResult:
        price = self.current_prices.get(symbol)
        if not price:
            raise ValueError(f"No price for {symbol} in Paper Exchange")

        # Apply slippage
        slippage = price * (settings.PAPER_SLIPPAGE_BPS / 10000.0)
        exec_price = price + slippage if side == TradeSide.LONG else price - slippage
        
        # Fee
        fee = exec_price * qty * settings.PAPER_TAKER_FEE
        self.balance -= fee
        
        realized_pnl = None # Default none for opening trades
        
        # Update Position
        current_pos = self.positions.get(symbol)
        
        if not current_pos:
            self.positions[symbol] = {
                "qty": qty,
                "entry_price": exec_price,
                "side": side,
                "leverage": settings.LEVERAGE_CAP
            }
        else:
            # Check for closing/reducing or flipping
            # Simplified logic: If same side, avg price. If opp side, reduce/close.
            if current_pos['side'] == side:
                # Add
                total_cost = (current_pos['qty'] * current_pos['entry_price']) + (qty * exec_price)
                new_qty = current_pos['qty'] + qty
                current_pos['entry_price'] = total_cost / new_qty
                current_pos['qty'] = new_qty
            else:
                # Close/Reduce
                if qty >= current_pos['qty']:
                    # Closed + potential flip (flip not supported in simple logic here easily without more complex state)
                    # Realize PnL
                    pnl_val = (exec_price - current_pos['entry_price']) * current_pos['qty']
                    if current_pos['side'] == TradeSide.SHORT:
                        pnl_val = -pnl_val
                    
                    realized_pnl = pnl_val
                    self.balance += pnl_val
                    del self.positions[symbol]
                else:
                    # Partial close
                    pnl_val = (exec_price - current_pos['entry_price']) * qty
                    if current_pos['side'] == TradeSide.SHORT:
                        pnl_val = -pnl_val
                    
                    realized_pnl = pnl_val
                    self.balance += pnl_val
                    current_pos['qty'] -= qty

        logger.info(f"PAPER TRADE: {side} {qty} {symbol} @ {exec_price} PnL: {realized_pnl}")
        return OrderResult(
            order_id=str(uuid.uuid4()),
            symbol=symbol,
            status="FILLED",
            price=exec_price,
            qty=qty,
            side=side.value,
            fee=fee,
            realized_pnl=realized_pnl
        )
    
    async def place_stop_loss(self, symbol: str, side: TradeSide, qty: float, trigger_price: float) -> OrderResult:
        # Paper trading simply records "Watcher" will trigger market order.
        # But if we want to simulate order book orders:
        # For this bot, we are largely relying on internal triggers or sending orders to Binance.
        # In Paper, we effectively interpret these as "Acknowledged".
        return OrderResult(
            order_id=str(uuid.uuid4()),
            symbol=symbol,
            status="NEW",
            price=trigger_price,
            qty=qty,
            side=side.value
        )

    async def place_take_profit(self, symbol: str, side: TradeSide, qty: float, trigger_price: float) -> OrderResult:
        return OrderResult(
            order_id=str(uuid.uuid4()),
            symbol=symbol,
            status="NEW",
            price=trigger_price,
            qty=qty,
            side=side.value
        )

    async def cancel_all_orders(self, symbol: str):
        pass

    async def set_leverage(self, symbol: str, leverage: int):
        if symbol in self.positions:
            self.positions[symbol]['leverage'] = leverage
            
