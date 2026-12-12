"""The agent loop for one task: call the model, run its tools, save progress, repeat."""

import asyncio
import json
import re
import time

from .tools import TOOL_SCHEMAS

SYSTEM_PROMPT = (
    "You are a refund assistant. Use the tools: get_order for the price and days_since_delivery, "
    "get_policy for the rules of the reason, compute_refund to calculate. "
    "If days_since_delivery <= window_days use percent_within_window, otherwise percent_after_window. "
    "Finish with the refund amount only."
)


def check_answer(answer: str | None, expected: float) -> bool:
    """Take the last number in the answer and compare it with the expected amount."""
    numbers = re.findall(r"-?\d+(?:\.\d+)?", (answer or "").replace(",", ""))
    return bool(numbers) and abs(float(numbers[-1]) - expected) < 0.01


async def run_task(client, model, store, tools, task, token_budget, max_steps, timeout_s):
    """Run one task to the end. State is saved after every step, so a restart resumes it."""
    task_id = task["id"]
    messages = task["messages"] or [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task["question"]},
    ]
    steps, tokens = task["steps"], task["tokens"]
    base_elapsed, start = task["elapsed_s"], time.perf_counter()

    def save():
        store.save_progress(task_id, messages, steps, tokens, base_elapsed + time.perf_counter() - start)

    while True:
        if steps >= max_steps:
            save()
            store.finish(task_id, "step_limit")
            return
        if tokens >= token_budget:
            save()
            store.finish(task_id, "budget_exceeded")
            return

        try:
            response = await asyncio.wait_for(
                client.chat(
                    model=model,
                    messages=messages,
                    tools=TOOL_SCHEMAS,
                    options={"temperature": 0},
                    think=False,
                ),
                timeout_s,
            )
        except Exception as exc:  # timeout, connection error, server error
            save()
            store.finish(task_id, "failed", error=f"{type(exc).__name__}: {exc}")
            return

        steps += 1
        tokens += (response.get("prompt_eval_count") or 0) + (response.get("eval_count") or 0)

        message = response["message"]
        calls = message.get("tool_calls") or []
        entry = {"role": "assistant", "content": message.get("content") or ""}
        if calls:
            entry["tool_calls"] = [
                {
                    "function": {
                        "name": c["function"]["name"],
                        "arguments": dict(c["function"]["arguments"]),
                    }
                }
                for c in calls
            ]
        messages.append(entry)

        if not calls:
            save()
            store.finish(task_id, "done", answer=entry["content"])
            return

        for call in entry["tool_calls"]:
            name, args = call["function"]["name"], call["function"]["arguments"]
            result = tools.call(name, args)
            messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result)})
        save()  # one save per step: model reply and tool results together
