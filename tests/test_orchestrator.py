import pytest

from app.schemas import Step
from app.orchestrator import execute


def _make_plan(cancel_succeeds: bool = True) -> list[Step]:
    return [
        Step(
            id="step_1",
            tool="cancel_order",
            params={"order_id": "9921"},
            depends_on=[],
        ),
        Step(
            id="step_2",
            tool="send_email",
            params={"email": "u@x.com", "message": "Cancelled"},
            depends_on=["step_1"],
        ),
    ]


async def _mock_cancel_success(**kwargs):
    return {"success": True, "order_id": kwargs["order_id"]}


async def _mock_cancel_failure(**kwargs):
    return {"success": False, "error": "Simulated failure"}


async def _mock_send_email(**kwargs):
    return {"success": True, "email": kwargs["email"]}


@pytest.mark.asyncio
async def test_all_steps_completed(monkeypatch):
    monkeypatch.setattr("app.orchestrator.TOOL_REGISTRY", {
        "cancel_order": _mock_cancel_success,
        "send_email": _mock_send_email,
    })
    results = await execute(_make_plan())
    assert all(r.status == "completed" for r in results)
    assert len(results) == 2


@pytest.mark.asyncio
async def test_cancel_failure_skips_email(monkeypatch):
    monkeypatch.setattr("app.orchestrator.TOOL_REGISTRY", {
        "cancel_order": _mock_cancel_failure,
        "send_email": _mock_send_email,
    })
    results = await execute(_make_plan())
    by_id = {r.step_id: r for r in results}
    assert by_id["step_1"].status == "failed"
    assert by_id["step_2"].status == "skipped"


@pytest.mark.asyncio
async def test_unknown_tool():
    steps = [Step(id="s1", tool="cancel_order", params={"order_id": "1"})]
    # Remove the tool from registry via monkeypatch
    import app.orchestrator as orch
    original = orch.TOOL_REGISTRY
    orch.TOOL_REGISTRY = {}
    try:
        results = await execute(steps)
        assert results[0].status == "failed"
        assert "Unknown tool" in (results[0].error or "")
    finally:
        orch.TOOL_REGISTRY = original
