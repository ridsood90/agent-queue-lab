import asyncio

import pytest
from fakes import Crash, RuleBasedClient

from agent_queue_lab.agent import check_answer, run_task
from agent_queue_lab.metrics import percentile, summarize
from agent_queue_lab.workers import run_queue
from agent_queue_lab.store import Store
from agent_queue_lab.tools import Tools, refund_percent
from agent_queue_lab.workload import make_workload


def make_store(n=5):
    store = Store(":memory:")
    orders, tasks = make_workload(n, seed=1)
    store.add_orders(orders)
    store.add_tasks(tasks)
    return store


def run_one(store, client, **kwargs):
    task = store.claim_next()
    options = dict(token_budget=6000, max_steps=8, timeout_s=5.0)
    options.update(kwargs)
    asyncio.run(run_task(client, "m", store, Tools(store), task, **options))
    return store.get_task(task["id"])


# --- tools and workload ---

def test_refund_percent():
    assert refund_percent("damaged", 30) == 100
    assert refund_percent("damaged", 31) == 50
    assert refund_percent("changed_mind", 14) == 80
    assert refund_percent("changed_mind", 15) == 0


def test_tool_errors_are_returned_as_data():
    tools = Tools(make_store())
    assert "error" in tools.call("get_order", {"order_id": 99999})
    assert "error" in tools.call("get_order", {})
    assert "error" in tools.call("get_policy", {"reason": "nope"})
    assert "error" in tools.call("nope", {})
    assert tools.call("compute_refund", {"price": "100", "percent": "50"}) == {"refund": 50.0}


def test_get_policy_applies_the_window():
    tools = Tools(make_store())
    assert tools.call("get_policy", {"reason": "damaged", "days_since_delivery": 45}) == {"percent": 50}
    assert tools.call("get_policy", {"reason": "damaged", "days_since_delivery": 10}) == {"percent": 100}
    assert tools.call("get_policy", {"reason": "changed_mind", "days_since_delivery": 20}) == {"percent": 0}
    assert "error" in tools.call("get_policy", {"reason": "damaged"})


def test_workload_is_repeatable():
    assert make_workload(10, seed=3) == make_workload(10, seed=3)


def test_check_answer():
    assert check_answer("The refund is $1,250.50", 1250.5)
    assert not check_answer("about 12", 100.0)
    assert not check_answer(None, 1.0)


# --- one task ---

def test_task_completes_correctly():
    store = make_store(1)
    task = run_one(store, RuleBasedClient())
    assert task["status"] == "done"
    assert task["steps"] == 4
    assert task["tokens"] == 4 * 120
    assert check_answer(task["answer"], task["expected"])


def test_token_budget_stops_the_task():
    store = make_store(1)
    task = run_one(store, RuleBasedClient(), token_budget=200)
    assert task["status"] == "budget_exceeded"
    assert task["steps"] == 2  # stops before the third call


def test_step_limit_stops_the_task():
    store = make_store(1)
    task = run_one(store, RuleBasedClient(), max_steps=2)
    assert task["status"] == "step_limit"
    assert task["steps"] == 2


def test_timeout_marks_the_task_failed():
    store = make_store(1)
    task = run_one(store, RuleBasedClient(delay=1.0), timeout_s=0.05)
    assert task["status"] == "failed"
    assert "TimeoutError" in task["error"]


def test_task_resumes_from_saved_state():
    store = make_store(1)
    crashing = RuleBasedClient(crash_on_call=3)
    task = store.claim_next()
    with pytest.raises(Crash):
        asyncio.run(run_task(crashing, "m", store, Tools(store), task, 6000, 8, 5.0))
    assert store.get_task(task["id"])["status"] == "running"  # left behind by the "crash"
    assert store.get_task(task["id"])["steps"] == 2  # two steps were saved

    assert store.reset_running() == 1
    fresh = RuleBasedClient()
    task = run_one(store, fresh)
    assert fresh.calls == 2  # only the missing steps ran
    assert task["status"] == "done"
    assert task["resumed"] == 1
    assert check_answer(task["answer"], task["expected"])


# --- queue ---

def test_each_task_is_claimed_once():
    store = make_store(10)
    claimed = []
    while (task := store.claim_next()) is not None:
        claimed.append(task["id"])
    assert sorted(claimed) == list(range(1, 11))


def test_queue_finishes_all_tasks_with_many_workers():
    store = make_store(40)
    client = RuleBasedClient(delay=0.01)
    asyncio.run(run_queue(client, "m", store, Tools(store), workers=8))
    stats = summarize(store.all_tasks(), wall_s=1.0)
    assert stats["done"] == 40
    assert stats["correct"] == 40
    assert client.calls == 40 * 4  # nothing ran twice


def test_queue_resumes_after_a_crash():
    store = make_store(6)
    with pytest.raises(Crash):
        asyncio.run(run_queue(RuleBasedClient(crash_on_call=10), "m", store, Tools(store), workers=1))
    assert store.counts().get("done", 0) < 6

    resumed = asyncio.run(run_queue(RuleBasedClient(), "m", store, Tools(store), workers=2))
    assert resumed == 1
    assert store.counts() == {"done": 6}


def test_percentile():
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert percentile([], 50) == 0.0
