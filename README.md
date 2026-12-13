# agent-queue-lab

Run many small agent tasks in parallel from a queue, with a token budget per task and
state that survives a restart. Local open model (Qwen3 8B) through Ollama, no API cost.

## What an agent does here

Each task is a refund question, for example "Order 1007: refund, reason: damaged. How much?".
The agent calls three tools (`get_order`, `get_policy`, `compute_refund`) and answers with an
amount. Every task has a known correct answer, so the run reports accuracy as well as speed.

## How it works

- **Queue:** a SQLite table. Workers claim the next pending task in one statement, so no task
  runs twice.
- **Budget:** each task stops at a token budget or a step limit. Status is `budget_exceeded`
  or `step_limit`. The budget is checked between steps, so a task can pass it by one call.
- **Resume:** the conversation is saved after every step. After Ctrl+C or a crash, tasks that
  were running go back to pending and continue from their last saved step.
- **Errors:** a tool error is returned to the model as data, so it can try again.

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ollama pull qwen3:8b
pytest
PYTHONPATH=src python scripts/run_agents.py --fresh --n 20 --workers 4
```

Start `ollama serve` with `OLLAMA_NUM_PARALLEL=4` if you want the model to serve several
requests at once (see llm-load-lab).

Resume test: start a run with `--fresh --n 100`, press Ctrl+C after ~20 seconds, then run
`PYTHONPATH=src python scripts/run_agents.py --workers 4` without `--fresh`.

## Notes

- Token counts come from Ollama's `prompt_eval_count` and `eval_count`. When the server reuses
  cached prompt tokens, `prompt_eval_count` can be lower than the real context size, so the
  budget undercounts. Treat it as an approximation.

## Results

Qwen3 8B through Ollama (`OLLAMA_NUM_PARALLEL=4`), 4 workers, token budget 6000, thinking off,
MacBook Air M5 (24 GB). One run each, so treat the numbers as indicative.

| 100 tasks | Before the tool fix | After the tool fix |
|---|---|---|
| Correct | 52 / 100 | **100 / 100** |
| Avg steps (model calls) per task | 4.0 | 3.64 |
| Avg tokens per task | 1,792 | 1,649 |
| p50 / p95 task time | 8.5 s / 9.4 s | 9.2 s / 13.2 s |
| Throughput | not comparable (run was resumed) | 25.7 tasks/min, 233.8 s wall |

**What the fix was.** The model was handed the policy rules and had to compare
`days_since_delivery` with `window_days` itself. The 8B model got that comparison wrong about
half the time, usually passing the full refund percent for an order past the window.
`get_policy` now takes the days, applies the window in Python and returns the final percent,
so the model only copies a number. The tokens dropped a little because the model no longer
reads the whole rule table.

**Resume.** A 100-task run was stopped with Ctrl+C at 72 done. Rerunning without `--fresh`
reset the 4 interrupted tasks, finished the remaining 28 and ended with 100 done and
`resumed 4`. Running it a third time did nothing, because every task was already `done`.

**Not shown.** The token budget and step limit were never hit in real runs, because the tasks
are small (about 1,650 tokens). Those paths are covered by the tests only.
