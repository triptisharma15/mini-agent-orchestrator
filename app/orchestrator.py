import asyncio
import logging
import time
from typing import Any

from app.schemas import Step, StepResult
from app.tools import TOOL_REGISTRY

logger = logging.getLogger(__name__)


def _transition(step_result: StepResult, new_status: str, **kwargs: Any) -> None:
    old = step_result.status
    step_result.status = new_status  # type: ignore[assignment]
    for key, value in kwargs.items():
        setattr(step_result, key, value)
    logger.info(
        "[%s] %s -> %s", step_result.step_id, old, new_status,
    )


async def execute(steps: list[Step]) -> list[StepResult]:
    """Run a DAG of Steps respecting dependencies and short-circuiting on failure."""
    results: dict[str, StepResult] = {
        step.id: StepResult(step_id=step.id, tool=step.tool)
        for step in steps
    }
    step_map: dict[str, Step] = {s.id: s for s in steps}

    terminal_states = {"completed", "failed", "skipped"}

    while True:
        all_done = all(r.status in terminal_states for r in results.values())
        if all_done:
            break

        ready: list[Step] = []
        for step in steps:
            r = results[step.id]
            if r.status != "pending":
                continue
            deps_met = all(
                results[dep_id].status == "completed" for dep_id in step.depends_on
            )
            if deps_met:
                ready.append(step)

        # Mark pending steps whose dependencies have failed as skipped
        for step in steps:
            r = results[step.id]
            if r.status != "pending":
                continue
            for dep_id in step.depends_on:
                if results[dep_id].status in ("failed", "skipped"):
                    _transition(
                        r,
                        "skipped",
                        error=f"Dependency '{dep_id}' {results[dep_id].status}",
                    )
                    break

        if not ready:
            remaining = [
                r.step_id for r in results.values() if r.status not in terminal_states
            ]
            if remaining:
                logger.warning("No progress possible; stuck steps: %s", remaining)
            break

        # Execute all ready steps concurrently
        async def _run(step: Step) -> None:
            r = results[step.id]
            tool_fn = TOOL_REGISTRY.get(step.tool)
            if tool_fn is None:
                _transition(r, "failed", error=f"Unknown tool '{step.tool}'")
                return

            _transition(r, "running")
            t0 = time.perf_counter()
            try:
                tool_result = await tool_fn(**step.params)
            except Exception as exc:
                elapsed = (time.perf_counter() - t0) * 1000
                _transition(
                    r, "failed", error=str(exc), duration_ms=round(elapsed, 2),
                )
                return

            elapsed = (time.perf_counter() - t0) * 1000
            if tool_result.get("success"):
                _transition(
                    r, "completed", result=tool_result, duration_ms=round(elapsed, 2),
                )
            else:
                _transition(
                    r,
                    "failed",
                    result=tool_result,
                    error=tool_result.get("error", "Tool returned failure"),
                    duration_ms=round(elapsed, 2),
                )

        await asyncio.gather(*[_run(s) for s in ready])

    return list(results.values())
