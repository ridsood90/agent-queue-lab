import math

from .agent import check_answer


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = math.ceil(p / 100 * len(ordered))
    return ordered[max(rank - 1, 0)]


def summarize(tasks: list[dict], wall_s: float) -> dict:
    n = len(tasks)
    done = [t for t in tasks if t["status"] == "done"]
    correct = [t for t in done if check_answer(t["answer"], t["expected"])]
    times = [t["elapsed_s"] for t in tasks if t["status"] in ("done", "budget_exceeded", "step_limit")]
    return {
        "tasks": n,
        "done": len(done),
        "correct": len(correct),
        "budget_exceeded": sum(t["status"] == "budget_exceeded" for t in tasks),
        "step_limit": sum(t["status"] == "step_limit" for t in tasks),
        "failed": sum(t["status"] == "failed" for t in tasks),
        "resumed": sum(t["resumed"] > 0 for t in tasks),
        "avg_steps": round(sum(t["steps"] for t in tasks) / n, 2) if n else 0.0,
        "avg_tokens": round(sum(t["tokens"] for t in tasks) / n) if n else 0,
        "total_tokens": sum(t["tokens"] for t in tasks),
        "p50_task_s": round(percentile(times, 50), 2),
        "p95_task_s": round(percentile(times, 95), 2),
        "wall_s": round(wall_s, 1),
        "tasks_per_min": round(n / wall_s * 60, 1) if wall_s else 0.0,
    }
