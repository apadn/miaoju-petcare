"""行数据 → 响应字典的派生逻辑，所有列表接口共用。"""

from datetime import date, timedelta
from typing import Optional

from .utils import (
    add_days,
    age_text,
    date_str,
    days_left,
    expiry_status,
    parse_date,
    stock_status,
    today_str,
)


def pet_map(conn) -> dict:
    return {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM pets")}


def food_payload(row, pet_name: str = "", warn_days: int = 30, runout_days: int = 7) -> dict:
    data = dict(row)
    expiry = parse_date(data.get("expiry_date"))
    if expiry is None:
        produced = parse_date(data.get("production_date"))
        shelf = data.get("shelf_life_days")
        if produced and shelf:
            expiry = produced + timedelta(days=int(shelf))

    opened = parse_date(data.get("opened_date"))
    effective = expiry
    if opened and data.get("days_after_open"):
        opened_expiry = opened + timedelta(days=int(data["days_after_open"]))
        effective = min(effective, opened_expiry) if effective else opened_expiry

    data["effective_expiry"] = effective.isoformat() if effective else ""
    left = (effective - date.today()).days if effective else None
    data["days_left"] = left
    data["expiry_status"] = expiry_status(left, warn_days)

    quantity = data.get("quantity")
    daily = data.get("daily_consumption")
    est_days: Optional[int] = None
    if quantity is not None and daily and daily > 0:
        est_days = max(0, int(quantity // daily))
    data["est_days_left"] = est_days
    data["run_out_date"] = (
        (date.today() + timedelta(days=est_days)).isoformat() if est_days is not None else ""
    )
    data["stock_status"] = stock_status(quantity, est_days, runout_days)
    data["is_opened"] = bool(opened)
    data["pet_name"] = pet_name
    return data


def health_payload(row, pet_name: str = "", advance_days: int = 7) -> dict:
    data = dict(row)
    base = parse_date(data.get("date"))
    nxt = parse_date(data.get("next_date"))
    if nxt is None and base and data.get("cycle_days"):
        nxt = base + timedelta(days=int(data["cycle_days"]))
    data["computed_next_date"] = nxt.isoformat() if nxt else ""
    until = (nxt - date.today()).days if nxt else None
    data["days_until_next"] = until
    remind = data.get("remind_days")
    if remind is None:
        remind = advance_days
    if until is None:
        due = "none"
    elif until < 0:
        due = "overdue"
    elif until <= int(remind):
        due = "soon"
    else:
        due = "ok"
    data["due_status"] = due
    data["pet_name"] = pet_name
    return data


def supply_payload(row, pet_name: str = "", warn_days: int = 30, runout_days: int = 7) -> dict:
    data = dict(row)
    expiry = parse_date(data.get("expiry_date"))
    left = (expiry - date.today()).days if expiry else None
    data["days_left"] = left
    data["expiry_status"] = expiry_status(left, warn_days)
    quantity = data.get("quantity")
    low = data.get("low_stock")
    status = stock_status(quantity, None, runout_days)
    if quantity is not None and low is not None and quantity > 0 and quantity <= low:
        status = "low"
    data["stock_status"] = status
    data["pet_name"] = pet_name
    return data


def daily_payload(row, pet_name: str = "") -> dict:
    data = dict(row)
    data["pet_name"] = pet_name
    return data


def reminder_payload(row, pet_name: str = "") -> dict:
    data = dict(row)
    left = days_left(data.get("remind_at"))
    data["days_until"] = left
    data["pet_name"] = pet_name
    return data


def pet_payload(conn, row, advance_days: int = 7) -> dict:
    data = dict(row)
    pid = data["id"]
    data["age_text"] = age_text(data.get("birthday"))

    def count(table: str) -> int:
        return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE pet_id=?", (pid,)).fetchone()[0]

    last = conn.execute(
        "SELECT MAX(date) AS d FROM daily_logs WHERE pet_id=?", (pid,)
    ).fetchone()["d"]

    data["stats"] = {
        "foods": count("foods"),
        "supplies": count("supplies"),
        "health": count("health_records"),
        "logs": count("daily_logs"),
    }
    data["last_log_date"] = last or ""

    records = conn.execute(
        "SELECT * FROM health_records WHERE pet_id=? AND type IN "
        "('deworm_internal','deworm_external','vaccine')",
        (pid,),
    ).fetchall()
    dew, vac = [], []
    for item in records:
        payload = health_payload(item, advance_days=advance_days)
        target = payload["computed_next_date"]
        if not target:
            continue
        if item["type"] == "vaccine":
            vac.append(target)
        else:
            dew.append(target)
    today = today_str()
    data["next_deworm"] = min([d for d in dew if d >= today], default="")
    data["next_vaccine"] = min([d for d in vac if d >= today], default="")
    return data


def apply_update(conn, table: str, pk: int, values: dict, allowed: set) -> int:
    fields = {key: value for key, value in values.items() if key in allowed}
    if not fields:
        return 0
    assignments = ",".join(f"{key}=?" for key in fields)
    cursor = conn.execute(
        f"UPDATE {table} SET {assignments} WHERE id=?", [*fields.values(), pk]
    )
    return cursor.rowcount


def fetch_one(conn, table: str, pk: int):
    return conn.execute(f"SELECT * FROM {table} WHERE id=?", (pk,)).fetchone()


def ensure_pet(conn, pet_id) -> None:
    if pet_id in (None, "", 0):
        return
    if not conn.execute("SELECT 1 FROM pets WHERE id=?", (pet_id,)).fetchone():
        raise ValueError("关联的宠物不存在")


def delete_row(conn, table: str, pk: int) -> int:
    return conn.execute(f"DELETE FROM {table} WHERE id=?", (pk,)).rowcount


def validate_on_or_before_today(value: str, label: str) -> None:
    """业务日期不得晚于今天；非法格式同样拒绝。"""
    if not value:
        return
    parsed = parse_date(value)
    if parsed is None:
        raise ValueError(f"{label}日期格式不正确，应为 YYYY-MM-DD")
    if parsed > date.today():
        raise ValueError(f"{label}日期不能晚于今天")


def validate_range(start: str, end: str, label: str = "日期") -> None:
    a, b = parse_date(start), parse_date(end)
    if not a or not b:
        raise ValueError(f"{label}区间格式不正确")
    if a > b:
        raise ValueError(f"{label}开始日期不能晚于结束日期")
