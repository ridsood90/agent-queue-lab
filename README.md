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

To be filled in after the first runs.
