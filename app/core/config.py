from typing import List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import PostgresDsn, RedisDsn, field_validator
from enum import Enum

class AppMode(str, Enum):
    PAPER = "PAPER"
    LIVE = "LIVE"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    MODE: AppMode = AppMode.PAPER
    BOT_ACTIVE: bool = False # Default to stopped
    LOG_LEVEL: str = "INFO"
    
    # Check .env.example for URL formats
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/tradingbot"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # Binance
    BINANCE_API_KEY: Optional[str] = None
    BINANCE_API_SECRET: Optional[str] = None
    BINANCE_BASE_URL: str = "https://fapi.binance.com" 

    # Trading Defaults
    TRADING_SYMBOLS: List[str] = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    MAX_OPEN_POSITIONS: int = 2
    MAX_DAILY_LOSS_PCT: float = 2.0
    RISK_PER_TRADE_PCT: float = 0.5
    LEVERAGE_CAP: int = 3
    
    # Paper Trading Config
    PAPER_INITIAL_BALANCE: float = 1000.0
    PAPER_MAKER_FEE: float = 0.0002
    PAPER_TAKER_FEE: float = 0.0004
    PAPER_SLIPPAGE_BPS: int = 5
    
    # Execution Config
    ONE_POSITION_PER_SYMBOL: bool = True
    FLIP_ON_SIGNAL: bool = False # If True, opposite signal closes current and opens new
    
    # Strategy Filters
    ADX_THRESHOLD: int = 22
    COOLDOWN_MINUTES: int = 120

    @field_validator("DATABASE_URL", mode="before")
    def assemble_db_connection(cls, v: Optional[str]) -> str:
        if isinstance(v, str):
            return v
        return str(v)

settings = Settings()
