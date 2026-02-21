from celery import Celery
import asyncio
from app.core.config import settings
from app.services.engine import ExecutionService

celery_app = Celery("tradingbot", broker=settings.CELERY_BROKER_URL)
celery_app.conf.update(
    result_backend=settings.CELERY_RESULT_BACKEND,
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    beat_schedule={
        'run-strategy-cycle': {
            'task': 'app.workers.celery_app.run_cycle_task',
            'schedule': 10.0, # Run every 10 seconds for better feedback
        },
    }
)

# Setup Logging for Worker
from celery.signals import after_setup_logger
from app.core.logging import redis_handler
import logging

@after_setup_logger.connect
def setup_loggers(logger, *args, **kwargs):
    if redis_handler not in logger.handlers:
        logger.addHandler(redis_handler)
        logger.setLevel(logging.INFO)

@celery_app.task
def run_cycle_task():
    # Bridge async execution service from sync celery task
    # Check Redis for active status (shared state)
    import redis
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        active = r.get("bot_active")
        if active != "true":
            return
    except Exception as e:
        print(f"Redis Error in Worker: {e}")
        return
        
    # Sync Config from DB/Redis
    try:
        from app.db.session import AsyncSessionLocal
        from app.db.models import BotSetting
        from sqlalchemy import select
        import json
        
        async def sync_config():
            async with AsyncSessionLocal() as db:
                result = await db.execute(select(BotSetting))
                db_settings = result.scalars().all()
                for s in db_settings:
                    if hasattr(settings, s.key):
                        try:
                            val = json.loads(s.value)
                            setattr(settings, s.key, val)
                        except:
                            pass
        
        loop = asyncio.get_event_loop()
        loop.run_until_complete(sync_config())
        # print(f"Worker Config Synced: MaxPos={settings.MAX_OPEN_POSITIONS}") 
    except Exception as e:
        print(f"Config Sync Error: {e}")

    # Heartbeat
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True)
        count = r.incr("cycle_count")
        if count % 6 == 0:
             logger = logging.getLogger(__name__)
             logger.info(f"Bot Active: Scanning {len(settings.TRADING_SYMBOLS)} symbols... (Cycle {count})")
    except:
        pass

    service = ExecutionService()
    # We run cycle for all symbols
    for symbol in settings.TRADING_SYMBOLS:
        loop.run_until_complete(service.run_cycle(symbol))
