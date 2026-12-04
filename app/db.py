"""SQLite 数据层：目录、连接、建表与幂等迁移。"""

import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("DATA_DIR") or (BASE_DIR / "data")).resolve()
DB_PATH = DATA_DIR / "petcare.db"
UPLOAD_DIR = DATA_DIR / "uploads"
BACKUP_DIR = DATA_DIR / "backups"

PRIVATE_SETTINGS = {"auth_secret"}

# 所有可配置项与默认值；GET /api/settings 永远返回完整键集合
DEFAULT_SETTINGS = {
    "notify_enabled": "0",
    "bark_url": "",
    "webhook_url": "",
    "webhook_method": "POST",
    "remind_advance_days": "7",
    "expiry_warn_days": "30",
    "food_runout_days": "7",
    "auto_backup": "1",
    "backup_keep": "14",
    "lookup_api": "",
    "currency": "¥",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    species TEXT NOT NULL DEFAULT '猫',
    breed TEXT NOT NULL DEFAULT '',
    gender TEXT NOT NULL DEFAULT '',
    birthday TEXT NOT NULL DEFAULT '',
    weight REAL,
    photo TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    archived INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS foods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id INTEGER,
    category TEXT NOT NULL DEFAULT '主粮',
    brand TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    spec TEXT NOT NULL DEFAULT '',
    barcode TEXT NOT NULL DEFAULT '',
    price REAL,
    purchase_date TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL DEFAULT '',
    production_date TEXT NOT NULL DEFAULT '',
    shelf_life_days INTEGER,
    expiry_date TEXT NOT NULL DEFAULT '',
    opened_date TEXT NOT NULL DEFAULT '',
    days_after_open INTEGER,
    quantity REAL,
    unit TEXT NOT NULL DEFAULT 'g',
    daily_consumption REAL,
    image TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS health_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id INTEGER,
    type TEXT NOT NULL DEFAULT 'deworm_internal',
    brand TEXT NOT NULL DEFAULT '',
    product_name TEXT NOT NULL DEFAULT '',
    dosage TEXT NOT NULL DEFAULT '',
    date TEXT NOT NULL DEFAULT '',
    cycle_days INTEGER,
    next_date TEXT NOT NULL DEFAULT '',
    remind_days INTEGER,
    cost REAL,
    note TEXT NOT NULL DEFAULT '',
    attachment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS supplies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id INTEGER,
    category TEXT NOT NULL DEFAULT '药品',
    brand TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    spec TEXT NOT NULL DEFAULT '',
    price REAL,
    purchase_date TEXT NOT NULL DEFAULT '',
    production_date TEXT NOT NULL DEFAULT '',
    expiry_date TEXT NOT NULL DEFAULT '',
    quantity REAL,
    unit TEXT NOT NULL DEFAULT '件',
    low_stock REAL,
    image TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id INTEGER,
    type TEXT NOT NULL DEFAULT 'other',
    date TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    value REAL,
    product TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '正常',
    note TEXT NOT NULL DEFAULT '',
    photo TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pet_id INTEGER,
    title TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'custom',
    remind_at TEXT NOT NULL DEFAULT '',
    repeat_days INTEGER,
    channel TEXT NOT NULL DEFAULT 'default',
    enabled INTEGER NOT NULL DEFAULT 1,
    note TEXT NOT NULL DEFAULT '',
    last_sent TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    channel TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_foods_pet ON foods(pet_id);
CREATE INDEX IF NOT EXISTS idx_health_pet ON health_records(pet_id);
CREATE INDEX IF NOT EXISTS idx_health_date ON health_records(date);
CREATE INDEX IF NOT EXISTS idx_supplies_pet ON supplies(pet_id);
CREATE INDEX IF NOT EXISTS idx_logs_pet ON daily_logs(pet_id);
CREATE INDEX IF NOT EXISTS idx_logs_date ON daily_logs(date);
"""

# 旧库自动补列：{表名: {列名: 列定义}}
MIGRATIONS = {
    "pets": {"archived": "INTEGER NOT NULL DEFAULT 0"},
    "foods": {
        "barcode": "TEXT NOT NULL DEFAULT ''",
        "days_after_open": "INTEGER",
        "daily_consumption": "REAL",
        "image": "TEXT NOT NULL DEFAULT ''",
    },
    "health_records": {
        "cycle_days": "INTEGER",
        "remind_days": "INTEGER",
        "cost": "REAL",
        "attachment": "TEXT NOT NULL DEFAULT ''",
    },
    "supplies": {
        "production_date": "TEXT NOT NULL DEFAULT ''",
        "low_stock": "REAL",
        "image": "TEXT NOT NULL DEFAULT ''",
    },
    "daily_logs": {
        "value": "REAL",
        "product": "TEXT NOT NULL DEFAULT ''",
        "status": "TEXT NOT NULL DEFAULT '正常'",
        "photo": "TEXT NOT NULL DEFAULT ''",
    },
    "reminders": {
        "repeat_days": "INTEGER",
        "channel": "TEXT NOT NULL DEFAULT 'default'",
        "last_sent": "TEXT NOT NULL DEFAULT ''",
    },
}


def init_dirs() -> None:
    for folder in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: dict) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    for name, ddl in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def init_db() -> None:
    init_dirs()
    with get_db() as conn:
        conn.executescript(SCHEMA)
        for table, columns in MIGRATIONS.items():
            try:
                _ensure_columns(conn, table, columns)
            except sqlite3.OperationalError:
                # 表尚未创建时忽略，下一次启动会再补
                pass
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, value)
            )
        if not conn.execute(
            "SELECT 1 FROM settings WHERE key = 'auth_secret'"
        ).fetchone():
            conn.execute(
                "INSERT INTO settings(key, value) VALUES('auth_secret', ?)",
                (secrets.token_hex(32),),
            )


def read_settings(conn: sqlite3.Connection) -> dict:
    values = dict(DEFAULT_SETTINGS)
    for row in conn.execute("SELECT key, value FROM settings"):
        if row["key"] not in PRIVATE_SETTINGS:
            values[row["key"]] = row["value"]
    return values
