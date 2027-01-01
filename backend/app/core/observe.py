"""Low-cardinality, per-process operational metrics. Never log payloads here."""
from collections import Counter, deque
from secrets import token_hex
from time import monotonic
import logging
from fastapi import Request, HTTPException

log = logging.getLogger("scoutboard.operations")


def install(app, production):
    totals = Counter()
    durations = deque(maxlen=1000)
    errors = deque(maxlen=30)

    @app.middleware("http")
    async def instrument(request: Request, call_next):
        start = monotonic()
        status = 500
        trace_id = token_hex(12)
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = trace_id
            return response
        finally:
            elapsed = round((monotonic() - start) * 1000, 1)
            durations.append(elapsed)
            totals[str(status)] += 1
            if status >= 500:
                route = getattr(request.scope.get("route"), "path", "unknown")
                event = dict(id=trace_id, route=route, status=status, ms=elapsed)
                errors.append(event)
                log.error("request_failure %s", event)

    @app.get("/api/operations")
    async def operations(request: Request):
        if not production or getattr(request.state, "workspace", None) != "owner":
            raise HTTPException(403, "Owner access required")
        values = sorted(list(durations))
        from backend.app.core.config import settings
        from backend.app.api.workspaces import queue
        backlog = None
        if settings.REDIS_URL:
            from redis.exceptions import RedisError
            try:
                from starlette.concurrency import run_in_threadpool
                backlog = await run_in_threadpool(lambda: len(queue()))
            except RedisError:
                backlog = "unavailable"
        return {"status_counts": dict(totals), "recent_5xx": list(errors),
                "queued": backlog, "window": len(values),
                "p95_ms": values[int(.95 * (len(values)-1))] if values else None}
