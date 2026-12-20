import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
create table if not exists settings(key text primary key, value text);
create table if not exists photos(id integer primary key, filename text, sort integer, created_at text,
  focus_x real default 0.5, focus_y real default 0.5);
create table if not exists symbols(id integer primary key,
  market text check(market in ('tw','us','crypto')), code text, name text,
  quantity real default 0, sort integer);
create table if not exists schedule(id integer primary key, start text, end text, weekdays text, page text);
create table if not exists device_status(id integer primary key check(id=1), payload text, seen_at text);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns introduced after a database was first created."""
    cols = {r[1] for r in conn.execute("pragma table_info(photos)")}
    for col in ("focus_x", "focus_y"):
        if col not in cols:
            conn.execute(f"alter table photos add column {col} real default 0.5")


@contextmanager
def transaction(conn: sqlite3.Connection):
    """Group writes so readers never see a half-replaced table."""
    if conn.in_transaction:
        yield
        return
    conn.execute("begin immediate")
    try:
        yield
    except BaseException:
        conn.execute("rollback")
        raise
    conn.execute("commit")


def get_setting(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("select value from settings where key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute("insert into settings(key,value) values(?,?) on conflict(key) do update set value=excluded.value",
                 (key, json.dumps(value)))
