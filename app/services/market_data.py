import pandas as pd
import requests
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.models import MarketData
from app.core.config import settings
from datetime import datetime, timezone

class MarketDataService:
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def fetch_candles(self, symbol: str, interval: str = "1h", limit: int = 200) -> pd.DataFrame:
        """
        Fetch candles from Binance (Public API) and return DataFrame.
        Does not necessarily save to DB every time for speed in this scaffold, 
        but in prod you'd upsert.
        """
        # Quick fetch using requests (sync) for now, acceptable for worker tasks
        base_url = "https://fapi.binance.com"
        endpoint = "/fapi/v1/klines"
        url = base_url + endpoint
        params = {
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        }
        
        try:
            resp = requests.get(url, params=params, timeout=10)
            data = resp.json()
            # [time, open, high, low, close, vol, ...]
            # convert to df
            df = pd.DataFrame(data, columns=[
                "open_time", "open", "high", "low", "close", "volume", 
                "close_time", "q_vol", "trades", "taker_base", "taker_quote", "ignore"
            ])
            df["time"] = pd.to_datetime(df["open_time"], unit="ms")
            df = df.astype({
                "open": "float", "high": "float", "low": "float", "close": "float", "volume": "float"
            })
            return df[["time", "open", "high", "low", "close", "volume"]]
        except Exception as e:
            print(f"Error fetching data: {e}")
            return pd.DataFrame()

    async def get_latest_price(self, symbol: str) -> float:
        # Fallback if exchange adapter not available
        base_url = "https://fapi.binance.com"
        try:
            r = requests.get(f"{base_url}/fapi/v1/ticker/price?symbol={symbol}")
            return float(r.json()['price'])
        except:
            return 0.0
