import logging
import redis
import json
from datetime import datetime
from app.core.config import settings

class RedisLogHandler(logging.Handler):
    """
    A logging handler that pushes logs to a Redis list (capped).
    """
    def __init__(self, capacity: int = 100, key: str = "bot_logs"):
        super().__init__()
        self.capacity = capacity
        self.key = key
        # Use sync redis client for logging handler (logging is sync)
        self.redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        self.formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    def emit(self, record):
        try:
            # Filter out noisy celery logs
            if record.name.startswith("celery") and record.levelno < logging.ERROR:
                return
            if record.name.startswith("aiohttp") and record.levelno < logging.ERROR:
                return

            msg = self.format(record)
            # Pipeline for atomicity
            pipe = self.redis_client.pipeline()
            pipe.rpush(self.key, msg)
            pipe.ltrim(self.key, -self.capacity, -1) # Keep last N
            pipe.execute()
        except Exception:
            self.handleError(record)

    def get_logs(self):
        return self.redis_client.lrange(self.key, 0, -1)

# Global instance
# We initialize it lazily or here if settings are ready
try:
    redis_handler = RedisLogHandler(capacity=100)
except Exception as e:
    print(f"Failed to init RedisLogHandler: {e}")
    redis_handler = logging.NullHandler()

