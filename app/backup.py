"""备份与数据导入导出：快照、ZIP 全量备份、JSON 数据交换。"""

import io
import json
import sqlite3
import time
import zipfile
from datetime import datetime
from pathlib import Path

from .db import BACKUP_DIR, DB_PATH, DATA_DIR, UPLOAD_DIR, init_dirs

TABLES = ["users", "pets", "foods", "health_records", "supplies", "daily_logs", "reminders", "settings"]
SQLITE_HEADER = b"SQLite format 3\x00"


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def create_snapshot(prefix: str = "manual") -> dict:
    init_dirs()
    name = f"{prefix}-{_timestamp()}.db"
    target = BACKUP_DIR / name
    counter = 1
    while target.exists():
        name = f"{prefix}-{_timestamp()}-{counter}.db"
        target = BACKUP_DIR / name
        counter += 1

    source = sqlite3.connect(str(DB_PATH), timeout=15)
    dest = sqlite3.connect(str(target))
    try:
        source.backup(dest)
    finally:
        dest.close()
        source.close()
    return _snapshot_info(target)


def _snapshot_info(path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.name,
        "size": stat.st_size,
        "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "mtime": stat.st_mtime,
    }


def list_snapshots() -> list:
    init_dirs()
    files = sorted(BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [_snapshot_info(path) for path in files]


def prune(keep: int = 14) -> None:
    keep = max(1, int(keep))
    files = sorted(BACKUP_DIR.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[keep:]:
        try:
            path.unlink()
        except OSError:
            pass


def last_snapshot_age_hours() -> float:
    files = list(BACKUP_DIR.glob("*.db"))
    if not files:
        return 9999.0
    newest = max(path.stat().st_mtime for path in files)
    return (time.time() - newest) / 3600.0


def export_zip() -> bytes:
    init_dirs()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if DB_PATH.exists():
            archive.write(DB_PATH, "petcare.db")
        for path in UPLOAD_DIR.glob("*"):
            if path.is_file():
                archive.write(path, f"uploads/{path.name}")
        meta = {
            "app": "miaoju-petcare",
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        archive.writestr("meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
    return buffer.getvalue()


def import_zip(data: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        db_name = "petcare.db" if "petcare.db" in names else next(
            (n for n in names if n.endswith(".db")), None
        )
        if not db_name:
            raise ValueError("压缩包内未找到 petcare.db")
        db_bytes = archive.read(db_name)
        if not db_bytes.startswith(SQLITE_HEADER):
            raise ValueError("备份中的数据库文件格式不正确")

        init_dirs()
        temp = DATA_DIR / "import-temp.db"
        temp.write_bytes(db_bytes)
        try:
            source = sqlite3.connect(str(temp))
            dest = sqlite3.connect(str(DB_PATH), timeout=15)
            try:
                source.backup(dest)
            finally:
                dest.close()
                source.close()
        finally:
            temp.unlink(missing_ok=True)

        restored_images = 0
        for name in names:
            if not name.startswith("uploads/") or name.endswith("/"):
                continue
            filename = Path(name).name
            if not filename or filename != name.split("/")[-1]:
                continue
            target = UPLOAD_DIR / filename
            target.write_bytes(archive.read(name))
            restored_images += 1
    return {"restored_images": restored_images}


def export_json(conn) -> dict:
    payload = {
        "app": "miaoju-petcare",
        "version": 1,
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tables": {},
    }
    for table in TABLES:
        rows = conn.execute(f"SELECT * FROM {table}").fetchall()
        payload["tables"][table] = [dict(row) for row in rows]
    return payload


def _columns(conn, table: str) -> list:
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]


def import_json(conn, payload: dict) -> dict:
    tables = payload.get("tables") if isinstance(payload, dict) else None
    if not isinstance(tables, dict):
        raise ValueError("JSON 结构不正确，缺少 tables 字段")

    counts = {}
    for table in TABLES:
        rows = tables.get(table)
        if not isinstance(rows, list):
            continue
        valid = set(_columns(conn, table))
        conn.execute(f"DELETE FROM {table}")
        inserted = 0
        for row in rows:
            if not isinstance(row, dict):
                continue
            filtered = {key: value for key, value in row.items() if key in valid}
            if not filtered:
                continue
            keys = list(filtered.keys())
            placeholders = ",".join("?" for _ in keys)
            sql = f"INSERT INTO {table}({','.join(keys)}) VALUES({placeholders})"
            conn.execute(sql, [filtered[key] for key in keys])
            inserted += 1
        counts[table] = inserted
    return counts
