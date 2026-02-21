from abc import ABC, abstractmethod
from typing import List, Dict, Optional
from app.domain.schemas import AccountBalance, OrderResult, TradeSide
from app.db.models import Position

class ExchangeAdapter(ABC):
    
    @abstractmethod
    async def get_balance(self) -> AccountBalance:
        pass

    @abstractmethod
    async def get_positions(self) -> List[Dict]:
        """Returns raw exchange positions (or mapped standard ones)"""
        pass

    @abstractmethod
    async def get_latest_price(self, symbol: str) -> float:
        pass

    @abstractmethod
    async def place_market_order(self, symbol: str, side: TradeSide, qty: float, reduce_only: bool = False) -> OrderResult:
        pass
    
    @abstractmethod
    async def place_stop_loss(self, symbol: str, side: TradeSide, qty: float, trigger_price: float) -> OrderResult:
        pass

    @abstractmethod
    async def place_take_profit(self, symbol: str, side: TradeSide, qty: float, trigger_price: float) -> OrderResult:
        pass

    @abstractmethod
    async def cancel_all_orders(self, symbol: str):
        pass

    @abstractmethod
    async def set_leverage(self, symbol: str, leverage: int):
        pass
