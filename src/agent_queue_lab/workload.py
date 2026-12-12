"""Generate orders and refund questions. Every question has a known correct answer."""

import random

from .tools import POLICIES, refund_percent

ITEMS = ["headphones", "backpack", "desk lamp", "keyboard", "water bottle", "monitor stand"]


def make_workload(n: int, seed: int = 0) -> tuple[list[tuple], list[tuple[str, float]]]:
    """Return (orders, tasks). orders: (order_id, item, price, days). tasks: (question, expected)."""
    rng = random.Random(seed)
    orders, tasks = [], []
    for i in range(n):
        order_id = 1000 + i
        price = float(rng.randint(20, 300))
        days = rng.randint(1, 60)
        reason = rng.choice(list(POLICIES))
        orders.append((order_id, rng.choice(ITEMS), price, days))
        expected = round(price * refund_percent(reason, days) / 100, 2)
        question = (
            f"Order {order_id}: the customer asks for a refund, reason: {reason}. "
            "How much should they get? Reply with the amount only."
        )
        tasks.append((question, expected))
    return orders, tasks
