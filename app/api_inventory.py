"""食品与宠物用品库存接口。"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException

from .db import get_db, read_settings
from .repo import (
    apply_update,
    ensure_pet,
    fetch_one,
    food_payload,
    supply_payload,
)
from .schemas import (
    FoodConsume,
    FoodCreate,
    FoodOpen,
    FoodOut,
    FoodUpdate,
    SupplyAdjust,
    SupplyCreate,
    SupplyOut,
    SupplyUpdate,
)
from .utils import add_days, now_str, parse_date

router = APIRouter(prefix="/api", tags=["inventory"])
FOOD_ALLOWED = set(FoodUpdate.model_fields.keys())
SUPPLY_ALLOWED = set(SupplyUpdate.model_fields.keys())

DATE_LABELS = {
    "purchase_date": "购买",
    "production_date": "生产",
    "expiry_date": "到期",
    "opened_date": "开封",
}


def _normalize_dates(values: dict) -> None:
    for field, label in DATE_LABELS.items():
        if field not in values:
            continue
        raw = values[field]
        if not raw:
            values[field] = ""
            continue
        parsed = parse_date(raw)
        if parsed is None:
            raise ValueError(f"{label}日期格式不正确，应为 YYYY-MM-DD")
        if field in ("purchase_date", "production_date", "opened_date") and parsed > date.today():
            raise ValueError(f"{label}日期不能晚于今天")
        values[field] = parsed.isoformat()

    production = parse_date(values.get("production_date"))
    expiry = parse_date(values.get("expiry_date"))
    if production and expiry and expiry < production:
        raise ValueError("到期日期不能早于生产日期")


def _check_numbers(values: dict) -> None:
    for field, label in (
        ("price", "价格"),
        ("quantity", "数量"),
        ("daily_consumption", "每日消耗"),
        ("low_stock", "库存预警值"),
        ("shelf_life_days", "保质期天数"),
        ("days_after_open", "开封后限用天数"),
    ):
        if values.get(field) is not None and values[field] < 0:
            raise ValueError(f"{label}不能为负数")


# ---------------- 食品 ----------------
@router.get("/foods", response_model=list[FoodOut])
def list_foods(
    pet_id: Optional[int] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    q: Optional[str] = None,
):
    with get_db() as conn:
        settings = read_settings(conn)
        warn = int(settings.get("expiry_warn_days") or 30)
        runout = int(settings.get("food_runout_days") or 7)
        pets = {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM pets")}

        sql = "SELECT * FROM foods WHERE 1=1"
        params = []
        if pet_id:
            sql += " AND pet_id=?"
            params.append(pet_id)
        if category:
            sql += " AND category=?"
            params.append(category)
        if q:
            sql += " AND (brand LIKE ? OR name LIKE ? OR barcode LIKE ? OR spec LIKE ?)"
            like = f"%{q}%"
            params.extend([like, like, like, like])
        sql += " ORDER BY id DESC"

        items = [
            food_payload(row, pets.get(row["pet_id"], ""), warn, runout)
            for row in conn.execute(sql, params)
        ]

        if status == "expiring":
            items = [item for item in items if item["expiry_status"] in ("expiring", "expired")]
        elif status == "expired":
            items = [item for item in items if item["expiry_status"] == "expired"]
        elif status == "low":
            items = [item for item in items if item["stock_status"] in ("low", "empty")]
        elif status == "opened":
            items = [item for item in items if item["is_opened"]]
        return items


@router.get("/foods/{food_id}", response_model=FoodOut)
def get_food(food_id: int):
    with get_db() as conn:
        row = fetch_one(conn, "foods", food_id)
        if not row:
            raise HTTPException(404, "食品不存在")
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return food_payload(
            row,
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.post("/foods", response_model=FoodOut)
def create_food(payload: FoodCreate):
    values = payload.model_dump()
    try:
        ensure_pet_values = values.get("pet_id")
        _normalize_dates(values)
        _check_numbers(values)
        if not str(values.get("name") or "").strip():
            raise ValueError("商品名称不能为空")
        values["name"] = values["name"].strip()
        if not values.get("expiry_date") and values.get("production_date") and values.get("shelf_life_days"):
            values["expiry_date"] = add_days(values["production_date"], int(values["shelf_life_days"]))
    except ValueError as exc:
        raise HTTPException(400, str(exc))

    values["created_at"] = now_str()
    with get_db() as conn:
        try:
            ensure_pet(conn, ensure_pet_values)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        cursor = conn.execute(
            f"INSERT INTO foods({','.join(values.keys())}) VALUES({','.join('?' for _ in values)})",
            list(values.values()),
        )
        row = fetch_one(conn, "foods", cursor.lastrowid)
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return food_payload(
            row,
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.put("/foods/{food_id}", response_model=FoodOut)
def update_food(food_id: int, payload: FoodUpdate):
    values = payload.model_dump(exclude_unset=True)
    with get_db() as conn:
        existing = fetch_one(conn, "foods", food_id)
        if not existing:
            raise HTTPException(404, "食品不存在")
        try:
            _normalize_dates(values)
            _check_numbers(values)
            if "name" in values:
                if not str(values["name"] or "").strip():
                    raise ValueError("商品名称不能为空")
                values["name"] = values["name"].strip()
            ensure_pet(conn, values.get("pet_id"))
            if "expiry_date" not in values:
                production = values.get("production_date", existing["production_date"])
                shelf = values.get("shelf_life_days", existing["shelf_life_days"])
                if production and shelf:
                    values["expiry_date"] = add_days(production, int(shelf))
        except ValueError as exc:
            raise HTTPException(400, str(exc))

        apply_update(conn, "foods", food_id, values, FOOD_ALLOWED)
        row = fetch_one(conn, "foods", food_id)
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return food_payload(
            row,
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.post("/foods/{food_id}/open", response_model=FoodOut)
def open_food(food_id: int, payload: FoodOpen):
    with get_db() as conn:
        row = fetch_one(conn, "foods", food_id)
        if not row:
            raise HTTPException(404, "食品不存在")
        opened = payload.opened_date or date.today().isoformat()
        if parse_date(opened) is None:
            raise HTTPException(400, "开封日期格式不正确")
        days = payload.days_after_open if payload.days_after_open is not None else row["days_after_open"]
        conn.execute(
            "UPDATE foods SET opened_date=?, days_after_open=? WHERE id=?",
            (parse_date(opened).isoformat(), days, food_id),
        )
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return food_payload(
            fetch_one(conn, "foods", food_id),
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.post("/foods/{food_id}/consume", response_model=FoodOut)
def consume_food(food_id: int, payload: FoodConsume):
    if payload.amount <= 0:
        raise HTTPException(400, "消耗数量需大于 0")
    with get_db() as conn:
        row = fetch_one(conn, "foods", food_id)
        if not row:
            raise HTTPException(404, "食品不存在")
        quantity = row["quantity"] if row["quantity"] is not None else 0
        conn.execute(
            "UPDATE foods SET quantity=? WHERE id=?", (max(0, quantity - payload.amount), food_id)
        )
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return food_payload(
            fetch_one(conn, "foods", food_id),
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.delete("/foods/{food_id}")
def delete_food(food_id: int):
    with get_db() as conn:
        if not fetch_one(conn, "foods", food_id):
            raise HTTPException(404, "食品不存在")
        conn.execute("DELETE FROM foods WHERE id=?", (food_id,))
    return {"ok": True}


# ---------------- 用品 ----------------
@router.get("/supplies", response_model=list[SupplyOut])
def list_supplies(
    pet_id: Optional[int] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    q: Optional[str] = None,
):
    with get_db() as conn:
        settings = read_settings(conn)
        warn = int(settings.get("expiry_warn_days") or 30)
        runout = int(settings.get("food_runout_days") or 7)
        pets = {row["id"]: row["name"] for row in conn.execute("SELECT id, name FROM pets")}

        sql = "SELECT * FROM supplies WHERE 1=1"
        params = []
        if pet_id:
            sql += " AND pet_id=?"
            params.append(pet_id)
        if category:
            sql += " AND category=?"
            params.append(category)
        if q:
            sql += " AND (brand LIKE ? OR name LIKE ? OR spec LIKE ?)"
            like = f"%{q}%"
            params.extend([like, like, like])
        sql += " ORDER BY id DESC"

        items = [
            supply_payload(row, pets.get(row["pet_id"], ""), warn, runout)
            for row in conn.execute(sql, params)
        ]
        if status == "expiring":
            items = [item for item in items if item["expiry_status"] in ("expiring", "expired")]
        elif status == "expired":
            items = [item for item in items if item["expiry_status"] == "expired"]
        elif status == "low":
            items = [item for item in items if item["stock_status"] in ("low", "empty")]
        return items


@router.post("/supplies", response_model=SupplyOut)
def create_supply(payload: SupplyCreate):
    values = payload.model_dump()
    pet_ref = values.get("pet_id")
    try:
        _normalize_dates(values)
        _check_numbers(values)
        if not str(values.get("name") or "").strip():
            raise ValueError("用品名称不能为空")
        values["name"] = values["name"].strip()
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    values["created_at"] = now_str()

    with get_db() as conn:
        try:
            ensure_pet(conn, pet_ref)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        cursor = conn.execute(
            f"INSERT INTO supplies({','.join(values.keys())}) VALUES({','.join('?' for _ in values)})",
            list(values.values()),
        )
        row = fetch_one(conn, "supplies", cursor.lastrowid)
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return supply_payload(
            row,
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.put("/supplies/{supply_id}", response_model=SupplyOut)
def update_supply(supply_id: int, payload: SupplyUpdate):
    values = payload.model_dump(exclude_unset=True)
    with get_db() as conn:
        if not fetch_one(conn, "supplies", supply_id):
            raise HTTPException(404, "用品不存在")
        try:
            _normalize_dates(values)
            _check_numbers(values)
            if "name" in values:
                if not str(values["name"] or "").strip():
                    raise ValueError("用品名称不能为空")
                values["name"] = values["name"].strip()
            ensure_pet(conn, values.get("pet_id"))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        apply_update(conn, "supplies", supply_id, values, SUPPLY_ALLOWED)
        row = fetch_one(conn, "supplies", supply_id)
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return supply_payload(
            row,
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.post("/supplies/{supply_id}/adjust", response_model=SupplyOut)
def adjust_supply(supply_id: int, payload: SupplyAdjust):
    with get_db() as conn:
        row = fetch_one(conn, "supplies", supply_id)
        if not row:
            raise HTTPException(404, "用品不存在")
        quantity = row["quantity"] if row["quantity"] is not None else 0
        conn.execute(
            "UPDATE supplies SET quantity=? WHERE id=?",
            (max(0, quantity + payload.delta), supply_id),
        )
        settings = read_settings(conn)
        pets = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM pets")}
        return supply_payload(
            fetch_one(conn, "supplies", supply_id),
            pets.get(row["pet_id"], ""),
            int(settings.get("expiry_warn_days") or 30),
            int(settings.get("food_runout_days") or 7),
        )


@router.delete("/supplies/{supply_id}")
def delete_supply(supply_id: int):
    with get_db() as conn:
        if not fetch_one(conn, "supplies", supply_id):
            raise HTTPException(404, "用品不存在")
        conn.execute("DELETE FROM supplies WHERE id=?", (supply_id,))
    return {"ok": True}
