"""A rule-based stand-in for the model, so tests and simulations need no Ollama."""

import asyncio
import json
import re


class Crash(BaseException):
    """Simulates the process dying. Not an Exception, so the agent does not catch it."""


class RuleBasedClient:
    """Follows the refund steps correctly: get_order, get_policy, compute_refund, answer."""

    def __init__(self, delay=0.0, tokens=(100, 20), crash_on_call=None):
        self.delay = delay
        self.tokens = tokens
        self.crash_on_call = crash_on_call
        self.calls = 0

    async def chat(self, model, messages, tools=None, **kwargs):
        self.calls += 1
        if self.crash_on_call == self.calls:
            raise Crash()
        await asyncio.sleep(self.delay)

        question = next(m["content"] for m in messages if m["role"] == "user")
        results = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
        if len(results) == 0:
            call = ("get_order", {"order_id": int(re.search(r"Order (\d+)", question).group(1))})
        elif len(results) == 1:
            call = ("get_policy", {"reason": re.search(r"reason: (\w+)", question).group(1)})
        elif len(results) == 2:
            order, policy = results
            within = order["days_since_delivery"] <= policy["window_days"]
            percent = policy["percent_within_window" if within else "percent_after_window"]
            call = ("compute_refund", {"price": order["price"], "percent": percent})
        else:
            return self._reply(str(results[2]["refund"]))
        name, arguments = call
        return self._reply("", [{"function": {"name": name, "arguments": arguments}}])

    def _reply(self, content, tool_calls=None):
        message = {"content": content}
        if tool_calls:
            message["tool_calls"] = tool_calls
        return {
            "message": message,
            "prompt_eval_count": self.tokens[0],
            "eval_count": self.tokens[1],
        }
