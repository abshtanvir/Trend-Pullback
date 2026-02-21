import logging
from typing import List, Dict
from app.exchange.base import ExchangeAdapter
from app.domain.schemas import AccountBalance, OrderResult, TradeSide
from app.core.config import settings
from binance.um_futures import UMFutures
from binance.error import ClientError

logger = logging.getLogger(__name__)

class BinanceExchange(ExchangeAdapter):
    def __init__(self):
        if not settings.BINANCE_API_KEY:
             logger.warning("Binance API credentials missing. LIVE mode will fail.")
        
        self.client = UMFutures(
            key=settings.BINANCE_API_KEY, 
            secret=settings.BINANCE_API_SECRET,
            base_url=settings.BINANCE_BASE_URL
        )
    
    async def get_balance(self) -> AccountBalance:
        try:
            # Usually requires async wrapper or running in threadpool if synchronous lib
            # The official connector is synchronous. Ideally use aiodns/asyncio executor.
            # For simplicity/scaffold: running sync in async def (blocks event loop briefly). 
            # PROD: Use requests-async or run_in_executor.
            info = self.client.account()
            # Parse 'assets' or 'totalWalletBalance' from info
            # "totalWalletBalance": "123.45"
            total = float(info.get('totalWalletBalance', 0.0))
            avail = float(info.get('availableBalance', 0.0))
            unrealized = float(info.get('totalUnrealizedProfit', 0.0))
            return AccountBalance(
                total_wallet_balance=total,
                available_balance=avail,
                unrealized_pnl=unrealized
            )
        except ClientError as e:
            logger.error(f"Binance Error: {e}")
            raise

    async def get_positions(self) -> List[Dict]:
        try:
            positions = self.client.get_position_risk()
            return [p for p in positions if float(p['positionAmt']) != 0]
        except ClientError as e:
            logger.error(f"Binance Error: {e}")
            return []

    async def get_latest_price(self, symbol: str) -> float:
        try:
            resp = self.client.ticker_price(symbol=symbol)
            return float(resp['price'])
        except ClientError as e:
            logger.error(f"Binance Error: {e}")
            return 0.0

    async def place_market_order(self, symbol: str, side: TradeSide, qty: float, reduce_only: bool = False) -> OrderResult:
        try:
            # side is LONG/SHORT in our domain.
            # In Binance Futures: 
            # Buy Long -> SIDE=BUY, POS_SIDE=LONG
            # Sell Long -> SIDE=SELL, POS_SIDE=LONG (Close)
            # Sell Short -> SIDE=SELL, POS_SIDE=SHORT
            # Buy Short -> SIDE=BUY, POS_SIDE=SHORT (Close)
            
            # This logic needs to be careful about 'Hedge Mode' vs 'One-way Mode'. 
            # User output requirements said "Position state machine". 
            # For simplicity in this v1 scaffold, we assume "One-way Mode" is easier (BUY=Long, SELL=Short). 
            # Or use "Dual Side" if user wants distinct LONG/SHORT positions. 
            # Let's assume One-way for now as it's standard default for new accounts usually.
            
            # MAPPING (One-Way):
            # LONG OPEN -> BUY
            # LONG CLOSE -> SELL
            # SHORT OPEN -> SELL
            # SHORT CLOSE -> BUY
            
            # Actually, the user asked for "Position Machine (NEW->OPEN->CLOSING)".
            # Let's assume we map domain 'side' directly to Binance 'side' with correct reduce_only flag.
            
            binance_side = "BUY" if side == TradeSide.LONG else "SELL"
            
            params = {
                "symbol": symbol,
                "side": binance_side,
                "type": "MARKET",
                "quantity": qty,
            }
            if reduce_only:
                params["reduceOnly"] = "true"

            resp = self.client.new_order(**params)
            return OrderResult(
                order_id=str(resp['orderId']),
                symbol=symbol,
                status=resp['status'],
                price=float(resp.get('avgPrice', 0.0) or 0.0), # Market orders might not show avgPrice immediately in sync response sometimes?
                qty=float(resp['executedQty']),
                side=side.value
            )
        except ClientError as e:
            logger.error(f"Binance Order Error: {e}")
            raise

    async def place_stop_loss(self, symbol: str, side: TradeSide, qty: float, trigger_price: float) -> OrderResult:
        # STOP_MARKET
        # If Long, SL is SELL.
        binance_side = "SELL" if side == TradeSide.LONG else "BUY"
        try:
            params = {
                "symbol": symbol,
                "side": binance_side,
                "type": "STOP_MARKET",
                "stopPrice": trigger_price,
                "closePosition": "true" # Simplifies "sl for entire pos"
            }
            resp = self.client.new_order(**params)
            return OrderResult(
                order_id=str(resp['orderId']),
                symbol=symbol,
                status=resp['status'],
                price=trigger_price,
                qty=qty,
                side=side.value
            )
        except ClientError as e:
             logger.error(f"Binance SL Error: {e}")
             raise

    async def place_take_profit(self, symbol: str, side: TradeSide, qty: float, trigger_price: float) -> OrderResult:
         # TAKE_PROFIT_MARKET
        binance_side = "SELL" if side == TradeSide.LONG else "BUY"
        try:
            params = {
                "symbol": symbol,
                "side": binance_side,
                "type": "TAKE_PROFIT_MARKET",
                "stopPrice": trigger_price,
                "closePosition": "true"
            }
            resp = self.client.new_order(**params)
            return OrderResult(
                order_id=str(resp['orderId']),
                symbol=symbol,
                status=resp['status'],
                price=trigger_price,
                qty=qty,
                side=side.value
            )
        except ClientError as e:
             logger.error(f"Binance TP Error: {e}")
             raise

    async def cancel_all_orders(self, symbol: str):
        try:
            self.client.cancel_open_orders(symbol=symbol)
        except Exception as e:
            logger.error(f"Cancel All Error: {e}")

    async def set_leverage(self, symbol: str, leverage: int):
        try:
            self.client.change_leverage(symbol=symbol, leverage=leverage)
        except Exception as e:
            logger.error(f"Set Leverage Error: {e}")
