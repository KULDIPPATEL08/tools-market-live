from unittest.mock import AsyncMock

import pytest

from backend.app.services.connectors import webpage, rss


@pytest.mark.asyncio
async def test_page_retains_final_metadata(monkeypatch):
    final = "https://example.org/news"
    fetch = AsyncMock(return_value=("<title>Weekly report</title>", final, 200))
    monkeypatch.setattr(webpage, "read_public_text", fetch)
    record = await webpage.fetch_webpage("https://example.org/")
    assert record["title"] == "Weekly report"
    assert record["original_url"] == final
    assert record["metadata"] == {"status_code": 200, "canonical_url": final}


@pytest.mark.asyncio
async def test_rss_uses_bounded_response(monkeypatch):
    url = "https://example.org/rss"
    xml = '<rss version="2.0"><channel><title>News</title><item><title>Update</title><link>https://example.org/post</link></item></channel></rss>'
    monkeypatch.setattr(rss, "read_public_text", AsyncMock(return_value=(xml, url, 200)))
    records = await rss.fetch_rss_feed(url)
    assert records[0]["title"] == "Update"
