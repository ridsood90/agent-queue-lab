"""The three tools the agent can call, plus the refund rules they are based on."""

POLICIES = {
    "damaged": {"window_days": 30, "percent_within_window": 100, "percent_after_window": 50},
    "changed_mind": {"window_days": 14, "percent_within_window": 80, "percent_after_window": 0},
}


def refund_percent(reason: str, days_since_delivery: int) -> int:
    """The correct percentage. Used to build tasks with a known right answer."""
    policy = POLICIES[reason]
    if days_since_delivery <= policy["window_days"]:
        return policy["percent_within_window"]
    return policy["percent_after_window"]


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": "Look up an order. Returns price and days_since_delivery.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_policy",
            "description": (
                "Get the refund percent for a reason (damaged or changed_mind) and the "
                "days_since_delivery from get_order. The policy window is applied for you."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string"},
                    "days_since_delivery": {"type": "integer"},
                },
                "required": ["reason", "days_since_delivery"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_refund",
            "description": "Compute refund = price * percent / 100.",
            "parameters": {
                "type": "object",
                "properties": {"price": {"type": "number"}, "percent": {"type": "number"}},
                "required": ["price", "percent"],
            },
        },
    },
]


class Tools:
    def __init__(self, store):
        self.store = store

    def call(self, name: str, args: dict) -> dict:
        """Run a tool. Errors are returned as data so the model can read them and recover."""
        try:
            if name == "get_order":
                order = self.store.get_order(int(args["order_id"]))
                return order or {"error": "order not found"}
            if name == "get_policy":
                reason = str(args["reason"])
                if reason not in POLICIES:
                    return {"error": "unknown reason", "known": list(POLICIES)}
                return {"percent": refund_percent(reason, int(args["days_since_delivery"]))}
            if name == "compute_refund":
                price, percent = float(args["price"]), float(args["percent"])
                return {"refund": round(price * percent / 100, 2)}
            return {"error": f"unknown tool {name}"}
        except (KeyError, TypeError, ValueError) as exc:
            return {"error": f"bad arguments: {exc}"}
