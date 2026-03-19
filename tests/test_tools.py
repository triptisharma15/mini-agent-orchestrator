import asyncio
import random

import pytest

from app.tools import cancel_order, send_email


@pytest.mark.asyncio
async def test_cancel_order_success(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.5)
    result = await cancel_order("1234")
    assert result["success"] is True
    assert result["order_id"] == "1234"


@pytest.mark.asyncio
async def test_cancel_order_failure(monkeypatch):
    monkeypatch.setattr(random, "random", lambda: 0.1)
    result = await cancel_order("1234")
    assert result["success"] is False
    assert "error" in result


@pytest.mark.asyncio
async def test_send_email():
    result = await send_email("a@b.com", "hello")
    assert result["success"] is True
    assert result["email"] == "a@b.com"


@pytest.mark.asyncio
async def test_send_email_takes_about_one_second():
    t0 = asyncio.get_event_loop().time()
    await send_email("a@b.com", "hi")
    elapsed = asyncio.get_event_loop().time() - t0
    assert elapsed >= 0.9
