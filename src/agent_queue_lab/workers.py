"""Run many tasks at once: N workers, each repeatedly claiming the next pending task."""

import asyncio

from .agent import run_task


async def _worker(client, model, store, tools, token_budget, max_steps, timeout_s):
    while True:
        task = store.claim_next()
        if task is None:
            return
        await run_task(client, model, store, tools, task, token_budget, max_steps, timeout_s)


async def run_queue(client, model, store, tools, workers=4, token_budget=6000, max_steps=8,
                    timeout_s=60.0) -> int:
    """Process every pending task. Returns how many unfinished tasks were resumed."""
    resumed = store.reset_running()
    await asyncio.gather(
        *(
            _worker(client, model, store, tools, token_budget, max_steps, timeout_s)
            for _ in range(workers)
        )
    )
    return resumed
