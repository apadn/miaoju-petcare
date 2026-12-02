"""日历事件、提醒、提醒规则与统计接口。"""

from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException

from .alerts import TYPE_LABELS, build_alerts
from .db import get_db, read_settings
from .notify import dispatch
from .repo import (
    apply_update,
    ensure_pet,
    fetch_one,
    food_payload,
    health_payload,
    reminder_payload,
    supply_payload,
)
from .schemas import (
    AlertOut,
    EventOut,
    ReminderCreate,
    ReminderOut,
    ReminderUpdate,
)
from .utils import now_str, parse_date

router = APIRouter(prefix="/api", tags=["plan"])
REMINDER_ALLOWED = set(ReminderUpdate.model_fields.keys())

DAILY_LABELS = {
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


def _pet_names(conn) -> dict:
    return {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM pets")}


def _month_keys(start: date, end: date) -> list:
    keys = []
    cursor = date(start.year, start.month, 1)
    while cursor <= end:
        keys.append(cursor.strftime("%Y-%m"))
        cursor = (
            date(cursor.year + 1, 1, 1)
            if cursor.month == 12
            else date(cursor.year, cursor.month + 1, 1)
        )
    return keys


# ---------------- 日历 ----------------
@router.get("/events", response_model=list[EventOut])
def list_events(start: str, end: str, pet_id: Optional[int] = None):
    start_date, end_date = parse_date(start), parse_date(end)
    if not start_date or not end_date:
        raise HTTPException(400, "日期区间格式不正确")
    if start_date > end_date:
        raise HTTPException(400, "开始日期不能晚于结束日期")

    events = []
    with get_db() as conn:
        settings = read_settings(conn)
        warn = int(settings.get("expiry_warn_days") or 30)
        runout = int(settings.get("food_runout_days") or 7)
        pets = _pet_names(conn)

        def add(payload: dict) -> None:
            if pet_id and payload.get("pet_id") and payload["pet_id"] != pet_id:
                return
            events.append(payload)

        for row in conn.execute("SELECT * FROM foods"):
            item = food_payload(row, pets.get(row["pet_id"], ""), warn, runout)
            label = " ".join(x for x in [item["brand"], item["name"]] if x) or "食品"
            if item["purchase_date"] and start <= item["purchase_date"] <= end:
                add({
                    "date": item["purchase_date"],
                    "kind": "food_purchase",
                    "title": f"购入 {label}",
                    "subtitle": f"{item['quantity'] or ''}{item['unit']} · ¥{item['price'] or 0}",
                    "pet_id": item["pet_id"],
                    "pet_name": item["pet_name"],
                    "ref_type": "food",
                    "ref_id": item["id"],
                    "level": "info",
                })
            if item["effective_expiry"] and start <= item["effective_expiry"] <= end:
                add({
                    "date": item["effective_expiry"],
                    "kind": "food_expiry",
                    "title": f"{label} 到期",
                    "subtitle": f"规格 {item['spec'] or '—'}",
                    "pet_id": item["pet_id"],
                    "pet_name": item["pet_name"],
                    "ref_type": "food",
                    "ref_id": item["id"],
                    "level": "danger" if item["expiry_status"] == "expired" else "warn",
                })

        for row in conn.execute("SELECT * FROM supplies"):
            item = supply_payload(row, pets.get(row["pet_id"], ""), warn, runout)
            label = " ".join(x for x in [item["brand"], item["name"]] if x) or "用品"
            if item["purchase_date"] and start <= item["purchase_date"] <= end:
                add({
                    "date": item["purchase_date"],
                    "kind": "supply_purchase",
                    "title": f"购入 {label}",
                    "subtitle": f"¥{item['price'] or 0}",
                    "pet_id": item["pet_id"],
                    "pet_name": item["pet_name"],
                    "ref_type": "supply",
                    "ref_id": item["id"],
                    "level": "info",
                })
            if item["expiry_date"] and start <= item["expiry_date"] <= end:
                add({
                    "date": item["expiry_date"],
                    "kind": "supply_expiry",
                    "title": f"{label} 到期",
                    "subtitle": f"剩余 {item['quantity'] or 0}{item['unit']}",
                    "pet_id": item["pet_id"],
                    "pet_name": item["pet_name"],
                    "ref_type": "supply",
                    "ref_id": item["id"],
                    "level": "danger" if item["expiry_status"] == "expired" else "warn",
                })

        for row in conn.execute("SELECT * FROM health_records"):
            item = health_payload(
                row,
                pets.get(row["pet_id"], ""),
                int(settings.get("remind_advance_days") or 7),
            )
            label = TYPE_LABELS.get(item["type"], "健康事件")
            product = " ".join(x for x in [item["brand"], item["product_name"]] if x)
            if item["date"] and start <= item["date"] <= end:
                add({
                    "date": item["date"],
                    "kind": f"health_{item['type']}",
                    "title": f"{label}｜{product or '记录'}",
                    "subtitle": item["dosage"],
                    "pet_id": item["pet_id"],
                    "pet_name": item["pet_name"],
                    "ref_type": "health",
                    "ref_id": item["id"],
                    "level": "info",
                })
            if item["computed_next_date"] and start <= item["computed_next_date"] <= end:
                add({
                    "date": item["computed_next_date"],
                    "kind": "health_next",
                    "title": f"{label}提醒",
                    "subtitle": product,
                    "pet_id": item["pet_id"],
                    "pet_name": item["pet_name"],
                    "ref_type": "health",
                    "ref_id": item["id"],
                    "level": "danger" if item["due_status"] == "overdue" else "warn",
                })

        for row in conn.execute("SELECT * FROM daily_logs"):
            if not (row["date"] and start <= row["date"] <= end):
                continue
            add({
                "date": row["date"],
                "kind": f"daily_{row['type']}",
                "title": row["title"] or DAILY_LABELS.get(row["type"], "日常记录"),
                "subtitle": row["detail"] or row["note"] or "",
                "pet_id": row["pet_id"],
                "pet_name": pets.get(row["pet_id"], ""),
                "ref_type": "daily",
                "ref_id": row["id"],
                "level": "danger" if row["status"] == "异常" else "info",
            })

        for row in conn.execute("SELECT * FROM reminders WHERE enabled=1"):
            if row["remind_at"] and start <= row["remind_at"] <= end:
                add({
                    "date": row["remind_at"],
                    "kind": "reminder",
                    "title": row["title"],
                    "subtitle": row["note"],
                    "pet_id": row["pet_id"],
                    "pet_name": pets.get(row["pet_id"], ""),
                    "ref_type": "reminder",
                    "ref_id": row["id"],
                    "level": "warn",
                })

    events.sort(key=lambda item: (item["date"], item["kind"]))
    return events[:1000]


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts():
    with get_db() as conn:
        return build_alerts(conn)


# ---------------- 统计 ----------------
@router.get("/stats/summary")
def stats_summary(
    start: Optional[str] = None,
    end: Optional[str] = None,
    pet_id: Optional[int] = None,
):
    if start and end:
        start_date, end_date = parse_date(start), parse_date(end)
        if not start_date or not end_date or start_date > end_date:
            raise HTTPException(400, "统计日期区间不正确")
    else:
        start_date = date.today().replace(day=1)
        if start_date.month == 12:
            next_month = date(start_date.year + 1, 1, 1)
        else:
            next_month = date(start_date.year, start_date.month + 1, 1)
        end_date = next_month - timedelta(days=1)
    start_str, end_str = start_date.isoformat(), end_date.isoformat()

    with get_db() as conn:
        pet_clause = " AND pet_id=?" if pet_id else ""
        pet_params = [pet_id] if pet_id else []

        food_spend = conn.execute(
            f"SELECT COALESCE(SUM(price),0) FROM foods "
            f"WHERE purchase_date BETWEEN ? AND ?{pet_clause}",
            [start_str, end_str, *pet_params],
        ).fetchone()[0]
        supply_spend = conn.execute(
            f"SELECT COALESCE(SUM(price),0) FROM supplies "
            f"WHERE purchase_date BETWEEN ? AND ?{pet_clause}",
            [start_str, end_str, *pet_params],
        ).fetchone()[0]
        health_spend = conn.execute(
            f"SELECT COALESCE(SUM(cost),0) FROM health_records "
            f"WHERE date BETWEEN ? AND ?{pet_clause}",
            [start_str, end_str, *pet_params],
        ).fetchone()[0]

        food_by_category = [
            {
                "category": row["category"],
                "amount": round(row["amount"] or 0, 2),
                "count": row["cnt"],
            }
            for row in conn.execute(
                f"SELECT category, SUM(price) amount, COUNT(*) cnt FROM foods "
                f"WHERE purchase_date BETWEEN ? AND ?{pet_clause} "
                f"GROUP BY category ORDER BY amount DESC",
                [start_str, end_str, *pet_params],
            )
        ]
        supply_by_category = [
            {
                "category": row["category"],
                "amount": round(row["amount"] or 0, 2),
                "count": row["cnt"],
            }
            for row in conn.execute(
                f"SELECT category, SUM(price) amount, COUNT(*) cnt FROM supplies "
                f"WHERE purchase_date BETWEEN ? AND ?{pet_clause} "
                f"GROUP BY category ORDER BY amount DESC",
                [start_str, end_str, *pet_params],
            )
        ]

        brand_totals = defaultdict(float)
        for row in conn.execute(
            f"SELECT brand, SUM(price) amount FROM foods "
            f"WHERE purchase_date BETWEEN ? AND ?{pet_clause} GROUP BY brand",
            [start_str, end_str, *pet_params],
        ):
            brand_totals[row["brand"] or "未填写品牌"] += row["amount"] or 0
        for row in conn.execute(
            f"SELECT brand, SUM(price) amount FROM supplies "
            f"WHERE purchase_date BETWEEN ? AND ?{pet_clause} GROUP BY brand",
            [start_str, end_str, *pet_params],
        ):
            brand_totals[row["brand"] or "未填写品牌"] += row["amount"] or 0
        top_brands = [
            {"brand": brand, "amount": round(amount, 2)}
            for brand, amount in sorted(brand_totals.items(), key=lambda pair: pair[1], reverse=True)[:8]
        ]

        monthly = {
            key: {"month": key, "food": 0.0, "supply": 0.0, "health": 0.0, "total": 0.0}
            for key in _month_keys(start_date, end_date)
        }
        for table, column, field, bucket in (
            ("foods", "purchase_date", "price", "food"),
            ("supplies", "purchase_date", "price", "supply"),
            ("health_records", "date", "cost", "health"),
        ):
            for row in conn.execute(
                f"SELECT substr({column},1,7) m, SUM({field}) amount FROM {table} "
                f"WHERE {column} BETWEEN ? AND ?{pet_clause} GROUP BY m",
                [start_str, end_str, *pet_params],
            ):
                if row["m"] in monthly:
                    monthly[row["m"]][bucket] = round(row["amount"] or 0, 2)
                    monthly[row["m"]]["total"] = round(
                        monthly[row["m"]]["food"]
                        + monthly[row["m"]]["supply"]
                        + monthly[row["m"]]["health"],
                        2,
                    )

        counts = {
            "pets": conn.execute("SELECT COUNT(*) FROM pets WHERE archived=0").fetchone()[0],
            "foods": conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0],
            "supplies": conn.execute("SELECT COUNT(*) FROM supplies").fetchone()[0],
            "health": conn.execute("SELECT COUNT(*) FROM health_records").fetchone()[0],
            "logs": conn.execute("SELECT COUNT(*) FROM daily_logs").fetchone()[0],
        }

    total = round(food_spend + supply_spend + health_spend, 2)
    days = max((end_date - start_date).days + 1, 1)
    return {
        "range": {"start": start_str, "end": end_str, "days": days},
        "total_spend": total,
        "food_spend": round(food_spend, 2),
        "supply_spend": round(supply_spend, 2),
        "health_spend": round(health_spend, 2),
        "daily_avg": round(total / days, 2),
        "counts": counts,
        "food_by_category": food_by_category,
        "supply_by_category": supply_by_category,
        "top_brands": top_brands,
        "monthly": list(monthly.values()),
    }


@router.get("/stats/weight")
def stats_weight(pet_id: Optional[int] = None):
    with get_db() as conn:
        pets = [
            dict(row)
            for row in conn.execute("SELECT id, name, weight, photo FROM pets ORDER BY id")
        ]
        sql = "SELECT * FROM daily_logs WHERE type='weight' AND value IS NOT NULL"
        params = []
        if pet_id:
            sql += " AND pet_id=?"
            params.append(pet_id)
        sql += " ORDER BY date ASC, id ASC"
        points = [
            {
                "id": row["id"],
                "pet_id": row["pet_id"],
                "pet_name": next((p["name"] for p in pets if p["id"] == row["pet_id"]), ""),
                "date": row["date"],
                "value": row["value"],
            }
            for row in conn.execute(sql, params)
        ]
    return {"pets": pets, "points": points}


# ---------------- 自定义提醒 ----------------
def _reminder_out(conn, row):
    pets = _pet_names(conn)
    return reminder_payload(row, pets.get(row["pet_id"], ""))


@router.get("/reminders", response_model=list[ReminderOut])
def list_reminders(enabled: Optional[int] = None):
    with get_db() as conn:
        sql = "SELECT * FROM reminders WHERE 1=1"
        params = []
        if enabled is not None:
            sql += " AND enabled=?"
            params.append(enabled)
        sql += " ORDER BY enabled DESC, remind_at ASC, id DESC"
        return [_reminder_out(conn, row) for row in conn.execute(sql, params)]


@router.post("/reminders", response_model=ReminderOut)
def create_reminder(payload: ReminderCreate):
    values = payload.model_dump()
    try:
        if not str(values.get("title") or "").strip():
            raise ValueError("提醒标题不能为空")
        values["title"] = values["title"].strip()
        if not values.get("remind_at"):
            raise ValueError("提醒日期不能为空")
        parsed = parse_date(values["remind_at"])
        if not parsed:
            raise ValueError("提醒日期格式不正确")
        values["remind_at"] = parsed.isoformat()
        if values.get("repeat_days") is not None and not (0 <= values["repeat_days"] <= 3650):
            raise ValueError("重复周期需在 0~3650 天之间")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    values["created_at"] = now_str()

    with get_db() as conn:
        try:
            ensure_pet(conn, values.get("pet_id"))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        cursor = conn.execute(
            f"INSERT INTO reminders({','.join(values.keys())}) "
            f"VALUES({','.join('?' for _ in values)})",
            list(values.values()),
        )
        return _reminder_out(conn, fetch_one(conn, "reminders", cursor.lastrowid))


@router.put("/reminders/{reminder_id}", response_model=ReminderOut)
def update_reminder(reminder_id: int, payload: ReminderUpdate):
    values = payload.model_dump(exclude_unset=True)
    with get_db() as conn:
        if not fetch_one(conn, "reminders", reminder_id):
            raise HTTPException(404, "提醒不存在")
        try:
            if "title" in values and not str(values["title"] or "").strip():
                raise ValueError("提醒标题不能为空")
            if values.get("remind_at"):
                parsed = parse_date(values["remind_at"])
                if not parsed:
                    raise ValueError("提醒日期格式不正确")
                values["remind_at"] = parsed.isoformat()
            if values.get("repeat_days") is not None and not (0 <= values["repeat_days"] <= 3650):
                raise ValueError("重复周期需在 0~3650 天之间")
            ensure_pet(conn, values.get("pet_id"))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        apply_update(conn, "reminders", reminder_id, values, REMINDER_ALLOWED)
        return _reminder_out(conn, fetch_one(conn, "reminders", reminder_id))


@router.post("/reminders/{reminder_id}/test")
def test_reminder(reminder_id: int):
    with get_db() as conn:
        row = fetch_one(conn, "reminders", reminder_id)
        if not row:
            raise HTTPException(404, "提醒不存在")
        settings = read_settings(conn)
        results = dispatch(
            settings,
            f"[测试] {row['title']}",
            row["note"] or "这是一条来自喵居宠物管家的测试推送。",
            row["channel"],
        )
    return {"results": results}


@router.delete("/reminders/{reminder_id}")
def delete_reminder(reminder_id: int):
    with get_db() as conn:
        if not fetch_one(conn, "reminders", reminder_id):
            raise HTTPException(404, "提醒不存在")
        conn.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))
    return {"ok": True}
