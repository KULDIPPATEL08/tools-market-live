"""Bounded HTTP fetch for user-selected RSS and HTML sources."""
from urllib.parse import urljoin

import httpx
from starlette.concurrency import run_in_threadpool

from .config import settings
from .ssrf import is_safe_url


async def read_public_text(url: str, headers: dict) -> tuple[str, str, int]:
    async with httpx.AsyncClient(timeout=settings.REQUEST_TIMEOUT_SECONDS,
                                 follow_redirects=False, headers=headers) as client:
        for _ in range(5):
            allowed, reason = await run_in_threadpool(is_safe_url, url)
            if not allowed:
                raise ValueError(f"Source check failed: {reason}")
            async with client.stream("GET", url) as response:
                if response.has_redirect_location:
                    url = urljoin(str(response.url), response.headers["location"])
                    continue
                response.raise_for_status()
                content = bytearray()
                async for block in response.aiter_bytes(chunk_size=65536):
                    if len(content) + len(block) > settings.MAX_CONTENT_LENGTH_BYTES:
                        raise ValueError("Source exceeds configured size limit")
                    content.extend(block)
                return (content.decode(response.encoding or "utf-8", errors="replace"),
                        str(response.url), response.status_code)
    raise ValueError("Too many redirects")
