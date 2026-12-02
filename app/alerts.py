"""汇总临期、库存、驱虫与自定义提醒，供首页、日历和后台推送共用。"""

from .db import read_settings
from .repo import food_payload, health_payload, reminder_payload, supply_payload
from .utils import days_left, today_str

LEVEL_RANK = {"danger": 0, "warn": 1, "info": 2}

TYPE_LABELS = {
    "deworm_internal": "体内驱虫",
    "deworm_external": "体外驱虫",
    "vaccine": "疫苗",
    "visit": "就诊",
    "exam": "检查",
    "illness": "疾病",
    "medication": "用药",
    "other": "其他健康事件",
}


def bucket(days) -> int:
    """把剩余天数折叠成固定档位，避免每天重复推送同一条提醒。"""
    if days is None:
        return 999
    for threshold in (60, 30, 14, 7, 3, 1, 0):
        if days >= threshold:
            return threshold
    return -1 if days >= -7 else -2


def build_alerts(conn, settings: dict = None, limit: int = 300) -> list:
    settings = settings or read_settings(conn)
    warn_days = int(settings.get("expiry_warn_days") or 30)
    runout_days = int(settings.get("food_runout_days") or 7)
    advance_days = int(settings.get("remind_advance_days") or 7)
    pets = {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM pets")}
    alerts = []

    for row in conn.execute("SELECT * FROM foods"):
        data = food_payload(row, pets.get(row["pet_id"], ""), warn_days, runout_days)
        label = " ".join(x for x in [data["brand"], data["name"]] if x) or "食品"
        if data["expiry_status"] in ("expired", "expiring"):
            left = data["days_left"]
            expired = left is not None and left < 0
            alerts.append({
                "level": "danger" if expired else "warn",
                "category": "food_expiry",
                "title": f"{label} {'已过期' if expired else '即将到期'}",
                "detail": f"有效期至 {data['effective_expiry']}，"
                          + (f"已过期 {abs(left)} 天" if expired else f"还剩 {left} 天"),
                "date": data["effective_expiry"],
                "pet_id": data["pet_id"],
                "pet_name": data["pet_name"],
                "ref_type": "food",
                "ref_id": data["id"],
                "dedupe_key": f"food_expiry:{data['id']}:{bucket(left)}",
            })
        if data["stock_status"] in ("empty", "low"):
            empty = data["stock_status"] == "empty"
            detail = "库存已用完" if empty else (
                f"剩余 {data['quantity']}{data['unit']}，预计 {data['est_days_left']} 天后吃完"
            )
            alerts.append({
                "level": "danger" if empty else "warn",
                "category": "food_stock",
                "title": f"{label} {'已吃完' if empty else '快吃完了'}",
                "detail": detail,
                "date": data["run_out_date"] or today_str(),
                "pet_id": data["pet_id"],
                "pet_name": data["pet_name"],
                "ref_type": "food",
                "ref_id": data["id"],
                "dedupe_key": f"food_stock:{data['id']}:{bucket(data['est_days_left'])}",
            })

    for row in conn.execute("SELECT * FROM supplies"):
        data = supply_payload(row, pets.get(row["pet_id"], ""), warn_days, runout_days)
        label = " ".join(x for x in [data["brand"], data["name"]] if x) or "用品"
        if data["expiry_status"] in ("expired", "expiring"):
            left = data["days_left"]
            expired = left is not None and left < 0
            alerts.append({
                "level": "danger" if expired else "warn",
                "category": "supply_expiry",
                "title": f"{label} {'已过期' if expired else '即将到期'}",
                "detail": f"有效期至 {data['expiry_date']}，"
                          + (f"已过期 {abs(left)} 天" if expired else f"还剩 {left} 天"),
                "date": data["expiry_date"],
                "pet_id": data["pet_id"],
                "pet_name": data["pet_name"],
                "ref_type": "supply",
                "ref_id": data["id"],
                "dedupe_key": f"supply_expiry:{data['id']}:{bucket(left)}",
            })
        if data["stock_status"] in ("empty", "low"):
            empty = data["stock_status"] == "empty"
            alerts.append({
                "level": "danger" if empty else "warn",
                "category": "supply_stock",
                "title": f"{label} {'已用完' if empty else '库存不足'}",
                "detail": f"剩余 {data['quantity']}{data['unit']}"
                          + (f"，低于预警值 {data['low_stock']}{data['unit']}" if data["low_stock"] else ""),
                "date": today_str(),
                "pet_id": data["pet_id"],
                "pet_name": data["pet_name"],
                "ref_type": "supply",
                "ref_id": data["id"],
                "dedupe_key": f"supply_stock:{data['id']}:{bucket(0 if empty else 1)}",
            })

    for row in conn.execute("SELECT * FROM health_records"):
        data = health_payload(row, pets.get(row["pet_id"], ""), advance_days)
        if data["due_status"] not in ("overdue", "soon"):
            continue
        label = TYPE_LABELS.get(data["type"], "健康事件")
        product = " ".join(x for x in [data["brand"], data["product_name"]] if x)
        if data["due_status"] == "overdue":
            title = f"{label}已逾期 {abs(data['days_until_next'])} 天"
            level = "danger"
        else:
            title = f"{label}还有 {data['days_until_next']} 天"
            level = "warn"
        alerts.append({
            "level": level,
            "category": "health",
            "title": title,
            "detail": (product + " · " if product else "") + f"建议日期 {data['computed_next_date']}",
            "date": data["computed_next_date"],
            "pet_id": data["pet_id"],
            "pet_name": data["pet_name"],
            "ref_type": "health",
            "ref_id": data["id"],
            "dedupe_key": f"health:{data['id']}:{data['computed_next_date']}:{bucket(data['days_until_next'])}",
        })

    for row in conn.execute("SELECT * FROM reminders WHERE enabled=1"):
        data = reminder_payload(row, pets.get(row["pet_id"], ""))
        left = data["days_until"]
        if left is None or left > advance_days:
            continue
        alerts.append({
            "level": "danger" if left < 0 else "warn",
            "category": "reminder",
            "title": data["title"],
            "detail": (data["note"] + " · " if data["note"] else "")
                      + (f"已逾期 {abs(left)} 天" if left < 0 else f"还有 {left} 天"),
            "date": data["remind_at"],
            "pet_id": data["pet_id"],
            "pet_name": data["pet_name"],
            "ref_type": "reminder",
            "ref_id": data["id"],
            "dedupe_key": f"reminder:{data['id']}:{data['remind_at']}",
        })

    alerts.sort(key=lambda item: (LEVEL_RANK.get(item["level"], 9), item["date"] or "9999"))
    return alerts[:limit]
