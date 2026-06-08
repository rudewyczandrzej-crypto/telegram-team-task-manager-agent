import os
import psycopg
from psycopg.rows import dict_row


def get_connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL не знайдено")
    return psycopg.connect(url, row_factory=dict_row)


def init_db():
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id SERIAL PRIMARY KEY,
                    telegram_chat_id BIGINT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    assignee TEXT,
                    due_date TEXT,
                    priority TEXT,
                    status TEXT DEFAULT 'open',
                    source_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            conn.commit()


def create_task(chat_id: int, data: dict, source_message: str):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO tasks (
                    telegram_chat_id, title, description, assignee,
                    due_date, priority, status, source_message
                )
                VALUES (%s,%s,%s,%s,%s,%s,'open',%s)
                RETURNING id;
            """, (
                chat_id,
                data.get("title"),
                data.get("description"),
                data.get("assignee"),
                data.get("due_date"),
                data.get("priority"),
                source_message,
            ))
            row = cur.fetchone()
            conn.commit()
            return row["id"]


def get_task(task_id: int, chat_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM tasks WHERE id=%s AND telegram_chat_id=%s;", (task_id, chat_id))
            return cur.fetchone()


def list_tasks(chat_id: int, status: str | None = None, limit: int = 50):
    with get_connection() as conn:
        with conn.cursor() as cur:
            if status:
                cur.execute("SELECT * FROM tasks WHERE telegram_chat_id=%s AND status=%s ORDER BY id DESC LIMIT %s;", (chat_id, status, limit))
            else:
                cur.execute("SELECT * FROM tasks WHERE telegram_chat_id=%s ORDER BY id DESC LIMIT %s;", (chat_id, limit))
            return cur.fetchall()


def update_status(task_id: int, chat_id: int, status: str):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE tasks SET status=%s, updated_at=CURRENT_TIMESTAMP
                WHERE id=%s AND telegram_chat_id=%s RETURNING id;
            """, (status, task_id, chat_id))
            row = cur.fetchone()
            conn.commit()
            return row is not None


def report(chat_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status, COUNT(*) AS count FROM tasks WHERE telegram_chat_id=%s GROUP BY status ORDER BY status;", (chat_id,))
            by_status = cur.fetchall()
            cur.execute("SELECT assignee, COUNT(*) AS count FROM tasks WHERE telegram_chat_id=%s GROUP BY assignee ORDER BY count DESC;", (chat_id,))
            by_assignee = cur.fetchall()
            return {"by_status": by_status, "by_assignee": by_assignee}


def clear_all(chat_id: int):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM tasks WHERE telegram_chat_id=%s;", (chat_id,))
            conn.commit()
