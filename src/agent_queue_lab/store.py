"""SQLite storage: the task queue, the saved conversation of each task, and the order data."""

import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    order_id INTEGER PRIMARY KEY,
    item TEXT NOT NULL,
    price REAL NOT NULL,
    days_since_delivery INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    question TEXT NOT NULL,
    expected REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    messages TEXT NOT NULL DEFAULT '[]',
    steps INTEGER NOT NULL DEFAULT 0,
    tokens INTEGER NOT NULL DEFAULT 0,
    elapsed_s REAL NOT NULL DEFAULT 0,
    resumed INTEGER NOT NULL DEFAULT 0,
    answer TEXT,
    error TEXT
);
"""

# pending -> running -> one of: done, budget_exceeded, step_limit, failed


class Store:
    def __init__(self, path: str = "agents.db"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    # --- setup ---
    def add_orders(self, orders: list[tuple]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO orders VALUES (?, ?, ?, ?)", orders)
        self.db.commit()

    def add_tasks(self, tasks: list[tuple[str, float]]) -> None:
        self.db.executemany("INSERT INTO tasks (question, expected) VALUES (?, ?)", tasks)
        self.db.commit()

    def get_order(self, order_id: int) -> dict | None:
        row = self.db.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
        return dict(row) if row else None

    def task_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]

    # --- queue ---
    def claim_next(self) -> dict | None:
        """Take the next pending task and mark it running, in one statement."""
        row = self.db.execute(
            "UPDATE tasks SET status = 'running' "
            "WHERE id = (SELECT id FROM tasks WHERE status = 'pending' ORDER BY id LIMIT 1) "
            "RETURNING id"
        ).fetchone()
        self.db.commit()
        return self.get_task(row["id"]) if row else None

    def reset_running(self) -> int:
        """After a crash or Ctrl+C, tasks left 'running' go back to 'pending' to be resumed."""
        cur = self.db.execute(
            "UPDATE tasks SET status = 'pending', resumed = resumed + 1 WHERE status = 'running'"
        )
        self.db.commit()
        return cur.rowcount

    # --- progress ---
    def get_task(self, task_id: int) -> dict:
        row = self.db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        task = dict(row)
        task["messages"] = json.loads(task["messages"])
        return task

    def all_tasks(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM tasks ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def save_progress(self, task_id: int, messages: list, steps: int, tokens: int, elapsed_s: float):
        self.db.execute(
            "UPDATE tasks SET messages = ?, steps = ?, tokens = ?, elapsed_s = ? WHERE id = ?",
            (json.dumps(messages), steps, tokens, elapsed_s, task_id),
        )
        self.db.commit()

    def finish(self, task_id: int, status: str, answer: str | None = None, error: str | None = None):
        self.db.execute(
            "UPDATE tasks SET status = ?, answer = ?, error = ? WHERE id = ?",
            (status, answer, error, task_id),
        )
        self.db.commit()

    def counts(self) -> dict[str, int]:
        rows = self.db.execute("SELECT status, COUNT(*) AS n FROM tasks GROUP BY status").fetchall()
        return {r["status"]: r["n"] for r in rows}
