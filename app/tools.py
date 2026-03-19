import asyncio
import random
from typing import Any, Callable, Coroutine


async def cancel_order(order_id: str) -> dict[str, Any]:
    """Simulate cancelling an order. 20% random failure rate."""
    await asyncio.sleep(0.5)
    if random.random() < 0.2:
        return {
            "success": False,
            "error": "Order cancellation failed. Service unavailable.",
        }
    return {
        "success": True,
        "order_id": order_id,
        "message": f"Order {order_id} cancelled successfully.",
    }


async def send_email(email: str, message: str) -> dict[str, Any]:
    """Simulate sending an email (1-second async delay)."""
    await asyncio.sleep(1)
    return {
        "success": True,
        "email": email,
        "message": f"Email sent to {email}.",
    }


ToolFn = Callable[..., Coroutine[Any, Any, dict[str, Any]]]

TOOL_REGISTRY: dict[str, ToolFn] = {
    "cancel_order": cancel_order,
    "send_email": send_email,
}
