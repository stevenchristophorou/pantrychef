import time

from fastapi import Depends, HTTPException, Request

from app.config import settings
from app.services.cache import Store, get_store


def rate_limit(request: Request, store: Store = Depends(get_store)) -> None:
    """Fixed-window limiter keyed by client IP. Applied to endpoints that cost LLM tokens."""
    client = request.client.host if request.client else "unknown"
    window = int(time.time() // 60)
    count = store.incr_window(f"rl:{client}:{window}", 60)
    if count > settings.rate_limit_per_minute:
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again in a minute.")
