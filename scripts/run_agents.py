"""Run many refund-agent tasks from a SQLite queue with a local Ollama model.

Examples:
    PYTHONPATH=src python scripts/run_agents.py --fresh --n 20 --workers 4
    PYTHONPATH=src python scripts/run_agents.py --fresh --n 100 --workers 4
    # press Ctrl+C part-way, then run the same command without --fresh to resume:
    PYTHONPATH=src python scripts/run_agents.py --workers 4
"""

import argparse
import asyncio
import os
import time

import ollama

from agent_queue_lab.metrics import summarize
from agent_queue_lab.workers import run_queue
from agent_queue_lab.store import Store
from agent_queue_lab.tools import Tools
from agent_queue_lab.workload import make_workload


async def show_progress(store, total):
    while True:
        await asyncio.sleep(5)
        print(f"  progress: {store.counts()} of {total}", flush=True)


async def main(args) -> None:
    if args.fresh and os.path.exists(args.db):
        os.remove(args.db)
    store = Store(args.db)
    if store.task_count() == 0:
        orders, tasks = make_workload(args.n, args.seed)
        store.add_orders(orders)
        store.add_tasks(tasks)
        print(f"Queued {args.n} new tasks in {args.db}")
    else:
        print(f"Found {store.task_count()} tasks in {args.db}: {store.counts()}")

    client = ollama.AsyncClient()
    # Warm-up so model loading is not counted in task times.
    await client.chat(model=args.model, messages=[{"role": "user", "content": "hi"}], think=False)

    total = store.task_count()
    progress = asyncio.create_task(show_progress(store, total))
    start = time.perf_counter()
    resumed = await run_queue(
        client, args.model, store, Tools(store),
        workers=args.workers, token_budget=args.token_budget,
        max_steps=args.max_steps, timeout_s=args.timeout,
    )
    wall_s = time.perf_counter() - start
    progress.cancel()

    print(f"\nResumed {resumed} unfinished tasks at start.")
    for key, value in summarize(store.all_tasks(), wall_s).items():
        print(f"{key:16}{value}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="qwen3:8b")
    parser.add_argument("--db", default="agents.db")
    parser.add_argument("--n", type=int, default=20, help="tasks to create if the queue is empty")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--token-budget", type=int, default=6000)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=60.0, help="seconds per model call")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--fresh", action="store_true", help="delete the database first")
    asyncio.run(main(parser.parse_args()))
