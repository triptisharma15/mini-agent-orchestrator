import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.schemas import Step


FIXED_PLAN = [
    Step(id="step_1", tool="cancel_order", params={"order_id": "9921"}, depends_on=[]),
    Step(id="step_2", tool="send_email", params={"email": "u@x.com", "message": "Done"}, depends_on=["step_1"]),
]


async def _mock_cancel_ok(**kw):
    return {"success": True, "order_id": kw["order_id"]}


async def _mock_cancel_fail(**kw):
    return {"success": False, "error": "fail"}


async def _mock_email(**kw):
    return {"success": True, "email": kw["email"]}


@pytest.mark.asyncio
async def test_process_success(monkeypatch):
    async def fake_plan(req):
        return list(FIXED_PLAN)

    monkeypatch.setattr("app.main.plan", fake_plan)
    monkeypatch.setattr("app.orchestrator.TOOL_REGISTRY", {
        "cancel_order": _mock_cancel_ok,
        "send_email": _mock_email,
    })

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/process", json={"request": "cancel order 9921"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "request_id" in data
    assert len(data["steps"]) == 2


@pytest.mark.asyncio
async def test_process_failure_skips_email(monkeypatch):
    async def fake_plan(req):
        return list(FIXED_PLAN)

    monkeypatch.setattr("app.main.plan", fake_plan)
    monkeypatch.setattr("app.orchestrator.TOOL_REGISTRY", {
        "cancel_order": _mock_cancel_fail,
        "send_email": _mock_email,
    })

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/process", json={"request": "cancel order 9921"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is False
    steps = {s["step_id"]: s for s in data["steps"]}
    assert steps["step_1"]["status"] == "failed"
    assert steps["step_2"]["status"] == "skipped"
