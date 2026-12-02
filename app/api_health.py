"""健康记录与日常护理记录接口。"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException

from .db import get_db, read_settings
from .repo import (
    apply_update,
    daily_payload,
    ensure_pet,
    fetch_one,
    health_payload,
)
from .schemas import (
    DailyCreate,
    DailyOut,
    DailyUpdate,
    HealthCreate,
    HealthOut,
    HealthUpdate,
)
from .utils import add_days, now_str, parse_date

router = APIRouter(prefix="/api", tags=["health"])
HEALTH_ALLOWED = set(HealthUpdate.model_fields.keys())
DAILY_ALLOWED = set(DailyUpdate.model_fields.keys())

HEALTH_TYPES = {
    "deworm_internal",
    "deworm_external",
    "vaccine",
    "visit",
    "exam",
    "illness",
    "medication",
    "other",
}
DAILY_TYPES = {"bath", "brush", "nail", "ear", "litter", "weight", "food", "poop", "mood", "abnormal", "other"}


def _validate_health(values: dict) -> None:
    if "type" in values and values["type"] not in HEALTH_TYPES:
        raise ValueError("健康记录类型不正确")
    if "date" in values:
        raw = values["date"] or date.today().isoformat()
        parsed = parse_date(raw)
        if parsed is None:
            raise ValueError("记录日期格式不正确")
        if parsed > date.today():
            raise ValueError("记录日期不能晚于今天")
        values["date"] = parsed.isoformat()
    if "next_date" in values and values["next_date"]:
        parsed = parse_date(values["next_date"])
        if parsed is None:
            raise ValueError("下次日期格式不正确")
        values["next_date"] = parsed.isoformat()
    for field, label, upper in (
        ("cycle_days", "周期天数", 3650),
        ("remind_days", "提前提醒天数", 365),
    ):
        if values.get(field) is not None and not (0 <= values[field] <= upper):
            raise ValueError(f"{label}需在 0~{upper} 之间")
    if values.get("cost") is not None and values["cost"] < 0:
        raise ValueError("费用不能为负数")


def _health_out(conn, row):
    settings = read_settings(conn)
    pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
    return health_payload(
        row, pets.get(row["pet_id"], ""), int(settings.get("remind_advance_days") or 7)
    )


@router.get("/health-records", response_model=list[HealthOut])
def list_health(
    pet_id: Optional[int] = None,
    type: Optional[str] = None,
    q: Optional[str] = None,
    status: Optional[str] = None,
):
    with get_db() as conn:
        sql = "SELECT * FROM health_records WHERE 1=1"
        params = []
        if pet_id:
            sql += " AND pet_id=?"
            params.append(pet_id)
        if type:
            sql += " AND type=?"
            params.append(type)
        if q:
            sql += " AND (brand LIKE ? OR product_name LIKE ? OR dosage LIKE ? OR note LIKE ?)"
            like = f"%{q}%"
            params.extend([like, like, like, like])
        sql += " ORDER BY date DESC, id DESC"

        items = [_health_out(conn, row) for row in conn.execute(sql, params)]
        if status == "upcoming":
            items = [item for item in items if item["due_status"] in ("soon", "overdue")]
        elif status == "overdue":
            items = [item for item in items if item["due_status"] == "overdue"]
        elif status == "planned":
            items = [item for item in items if item["computed_next_date"]]
        return items


@router.post("/health-records", response_model=HealthOut)
def create_health(payload: HealthCreate):
    values = payload.model_dump()
    pet_ref = values.get("pet_id")
    try:
        _validate_health(values)
        if not values.get("date"):
            values["date"] = date.today().isoformat()
        if not values.get("next_date") and values.get("cycle_days"):
            values["next_date"] = add_days(values["date"], int(values["cycle_days"]))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    values["created_at"] = now_str()

    with get_db() as conn:
        try:
            ensure_pet(conn, pet_ref)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        cursor = conn.execute(
            f"INSERT INTO health_records({','.join(values.keys())}) VALUES({','.join('?' for _ in values)})",
            list(values.values()),
        )
        return _health_out(conn, fetch_one(conn, "health_records", cursor.lastrowid))


@router.put("/health-records/{record_id}", response_model=HealthOut)
def update_health(record_id: int, payload: HealthUpdate):
    values = payload.model_dump(exclude_unset=True)
    with get_db() as conn:
        existing = fetch_one(conn, "health_records", record_id)
        if not existing:
            raise HTTPException(404, "健康记录不存在")
        try:
            _validate_health(values)
            ensure_pet(conn, values.get("pet_id"))
            base_date = values.get("date", existing["date"])
            cycle = values.get("cycle_days", existing["cycle_days"])
            if "next_date" not in values and base_date and cycle:
                values["next_date"] = add_days(base_date, int(cycle))
            next_date = values.get("next_date", existing["next_date"])
            if next_date and base_date and parse_date(next_date) and parse_date(base_date):
                if parse_date(next_date) < parse_date(base_date):
                    raise ValueError("下次日期不能早于记录日期")
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        apply_update(conn, "health_records", record_id, values, HEALTH_ALLOWED)
        return _health_out(conn, fetch_one(conn, "health_records", record_id))


@router.delete("/health-records/{record_id}")
def delete_health(record_id: int):
    with get_db() as conn:
        if not fetch_one(conn, "health_records", record_id):
            raise HTTPException(404, "健康记录不存在")
        conn.execute("DELETE FROM health_records WHERE id=?", (record_id,))
    return {"ok": True}


# ---------------- 日常 ----------------
def _daily_out(conn, row):
    pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
    return daily_payload(row, pets.get(row["pet_id"], ""))


def _validate_daily(values: dict) -> None:
    if "type" in values and values["type"] not in DAILY_TYPES:
        raise ValueError("日常记录类型不正确")
    if "date" in values:
        raw = values["date"] or date.today().isoformat()
        parsed = parse_date(raw)
        if parsed is None:
            raise ValueError("记录日期格式不正确")
        if parsed > date.today():
            raise ValueError("记录日期不能晚于今天")
        values["date"] = parsed.isoformat()
    if values.get("value") is not None and values.get("type") == "weight":
        if not (0 < values["value"] <= 200):
            raise ValueError("体重需在 0~200kg 之间")


DEFAULT_TITLES = {
    "bath": "洗澡",
    "brush": "梳毛",
    "nail": "剪指甲",
    "ear": "清洁耳朵",
    "litter": "清理猫砂盆",
    "weight": "称体重",
    "food": "饮食记录",
    "poop": "排便记录",
    "mood": "精神状态",
    "abnormal": "异常情况",
    "other": "日常记录",
}


@router.get("/daily", response_model=list[DailyOut])
def list_daily(
    pet_id: Optional[int] = None,
    type: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    limit: int = 200,
):
    with get_db() as conn:
        sql = "SELECT * FROM daily_logs WHERE 1=1"
        params = []
        if pet_id:
            sql += " AND pet_id=?"
            params.append(pet_id)
        if type:
            sql += " AND type=?"
            params.append(type)
        if start:
            sql += " AND date>=?"
            params.append(start)
        if end:
            sql += " AND date<=?"
            params.append(end)
        sql += " ORDER BY date DESC, id DESC LIMIT ?"
        params.append(max(1, min(int(limit), 1000)))
        return [_daily_out(conn, row) for row in conn.execute(sql, params)]


@router.post("/daily", response_model=DailyOut)
def create_daily(payload: DailyCreate):
    values = payload.model_dump()
    try:
        _validate_daily(values)
        if not values.get("date"):
            values["date"] = date.today().isoformat()
        if not str(values.get("title") or "").strip():
            values["title"] = DEFAULT_TITLES.get(values["type"], "日常记录")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    values["created_at"] = now_str()

    with get_db() as conn:
        try:
            ensure_pet(conn, values.get("pet_id"))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        cursor = conn.execute(
            f"INSERT INTO daily_logs({','.join(values.keys())}) VALUES({','.join('?' for _ in values)})",
            list(values.values()),
        )
        if values["type"] == "weight" and values.get("value") and values.get("pet_id"):
            conn.execute(
                "UPDATE pets SET weight=? WHERE id=?", (values["value"], values["pet_id"])
            )
        return _daily_out(conn, fetch_one(conn, "daily_logs", cursor.lastrowid))


@router.put("/daily/{log_id}", response_model=DailyOut)
def update_daily(log_id: int, payload: DailyUpdate):
    values = payload.model_dump(exclude_unset=True)
    with get_db() as conn:
        if not fetch_one(conn, "daily_logs", log_id):
            raise HTTPException(404, "日常记录不存在")
        try:
            _validate_daily(values)
            ensure_pet(conn, values.get("pet_id"))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        apply_update(conn, "daily_logs", log_id, values, DAILY_ALLOWED)
        row = fetch_one(conn, "daily_logs", log_id)
        if row["type"] == "weight" and row["value"] and row["pet_id"]:
            conn.execute("UPDATE pets SET weight=? WHERE id=?", (row["value"], row["pet_id"]))
        return _daily_out(conn, row)


@router.delete("/daily/{log_id}")
def delete_daily(log_id: int):
    with get_db() as conn:
        if not fetch_one(conn, "daily_logs", log_id):
            raise HTTPException(404, "日常记录不存在")
        conn.execute("DELETE FROM daily_logs WHERE id=?", (log_id,))
    return {"ok": True}
