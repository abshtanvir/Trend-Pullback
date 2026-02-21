import redis
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

class MetricsService:
    def __init__(self):
        self._redis = None
        try:
            self._redis = redis.from_url(settings.REDIS_URL, decode_responses=True)
        except Exception as e:
            logger.error(f"Failed to connect to Redis for metrics: {e}")

    def increment_counter(self, name: str):
        if self._redis:
            try:
                self._redis.incr(name)
            except Exception as e:
                logger.error(f"Failed to increment metric {name}: {e}")

    def get_counter(self, name: str) -> int:
        if self._redis:
            try:
                val = self._redis.get(name)
                return int(val) if val else 0
            except Exception as e:
                logger.error(f"Failed to get metric {name}: {e}")
                return 0
        return 0

    def get_all_metrics(self) -> dict:
        if not self._redis:
            return {}
        
        keys = [
            "signals_generated", 
            "blocked_adx", "blocked_momentum", "blocked_cooldown",
            "signals_long", "signals_short",
            "entered_long", "entered_short",
            "blocked_long_adx", "blocked_long_momentum", "blocked_long_cooldown",
            "blocked_short_adx", "blocked_short_momentum", "blocked_short_cooldown"
        ]
        result = {}
        for k in keys:
            result[k] = self.get_counter(k)
        return result

    def get_direction_metrics(self) -> dict:
        if not self._redis:
             return {}
        
        keys = [
            "signals_long", "signals_short",
            "entered_long", "entered_short",
            "blocked_long_adx", "blocked_long_momentum", "blocked_long_cooldown",
            "blocked_short_adx", "blocked_short_momentum", "blocked_short_cooldown"
        ]
        result = {}
        for k in keys:
             result[k] = self.get_counter(k)
        return result
