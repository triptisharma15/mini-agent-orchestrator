import logging
import uuid

from fastapi import FastAPI, HTTPException

from app.orchestrator import execute
from app.planner import PlanningError, plan
from app.schemas import ProcessRequest, ProcessResponse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Mini Agent Orchestrator",
    description="Event-driven order-processing agent with LLM planning and tool execution",
)


@app.post("/process", response_model=ProcessResponse)
async def process_request(body: ProcessRequest) -> ProcessResponse:
    request_id = str(uuid.uuid4())
    logger.info(">>> New request %s: %s", request_id, body.request)

    # --- 1. Plan ---
    try:
        steps = await plan(body.request)
    except PlanningError as exc:
        logger.error("Planning failed for %s: %s", request_id, exc)
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    logger.info("Plan for %s: %s", request_id, [s.id for s in steps])

    # --- 2. Execute ---
    results = await execute(steps)

    # --- 3. Build response ---
    success = all(r.status == "completed" for r in results)

    if success:
        message = "All steps completed successfully."
    else:
        failed = [r for r in results if r.status == "failed"]
        skipped = [r for r in results if r.status == "skipped"]
        parts: list[str] = []
        for f in failed:
            parts.append(f"Step '{f.step_id}' ({f.tool}) failed: {f.error}")
        if skipped:
            names = ", ".join(r.step_id for r in skipped)
            parts.append(f"Skipped dependent step(s): {names}")
        message = " | ".join(parts)

    logger.info("<<< Request %s done — success=%s", request_id, success)

    return ProcessResponse(
        request_id=request_id,
        success=success,
        message=message,
        steps=results,
    )
