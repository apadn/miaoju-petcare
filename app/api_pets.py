"""宠物档案接口。"""

from datetime import date

from fastapi import APIRouter, HTTPException

from .db import get_db, read_settings
from .repo import apply_update, delete_row, fetch_one, pet_payload
from .schemas import PetCreate, PetOut, PetUpdate
from .utils import now_str, parse_date

router = APIRouter(prefix="/api/pets", tags=["pets"])
ALLOWED = set(PetUpdate.model_fields.keys())


def _validate(values: dict) -> None:
    if "name" in values:
        name = str(values.get("name") or "").strip()
        if not name:
            raise ValueError("宠物名称不能为空")
        values["name"] = name
    birthday = values.get("birthday")
    if birthday:
        parsed = parse_date(birthday)
        if parsed is None:
            raise ValueError("生日格式不正确，应为 YYYY-MM-DD")
        if parsed > date.today():
            raise ValueError("生日不能晚于今天")
        values["birthday"] = parsed.isoformat()
    weight = values.get("weight")
    if weight is not None and (weight <= 0 or weight > 200):
        raise ValueError("体重需在 0~200kg 之间")


@router.get("", response_model=list[PetOut])
def list_pets():
    with get_db() as conn:
        advance = int(read_settings(conn).get("remind_advance_days") or 7)
        rows = conn.execute("SELECT * FROM pets ORDER BY archived ASC, id ASC").fetchall()
        return [pet_payload(conn, row, advance) for row in rows]


@router.get("/{pet_id}", response_model=PetOut)
def get_pet(pet_id: int):
    with get_db() as conn:
        row = fetch_one(conn, "pets", pet_id)
        if not row:
            raise HTTPException(404, "宠物不存在")
        advance = int(read_settings(conn).get("remind_advance_days") or 7)
        return pet_payload(conn, row, advance)


@router.post("", response_model=PetOut)
def create_pet(payload: PetCreate):
    values = payload.model_dump()
    try:
        _validate(values)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    values["created_at"] = now_str()
    columns = ",".join(values.keys())
    placeholders = ",".join("?" for _ in values)
    with get_db() as conn:
        cursor = conn.execute(
            f"INSERT INTO pets({columns}) VALUES({placeholders})", list(values.values())
        )
        row = fetch_one(conn, "pets", cursor.lastrowid)
        return pet_payload(conn, row)


@router.put("/{pet_id}", response_model=PetOut)
def update_pet(pet_id: int, payload: PetUpdate):
    values = payload.model_dump(exclude_unset=True)
    try:
        _validate(values)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    with get_db() as conn:
        if not fetch_one(conn, "pets", pet_id):
            raise HTTPException(404, "宠物不存在")
        apply_update(conn, "pets", pet_id, values, ALLOWED)
        return pet_payload(conn, fetch_one(conn, "pets", pet_id))


@router.delete("/{pet_id}")
def delete_pet(pet_id: int):
    with get_db() as conn:
        if not fetch_one(conn, "pets", pet_id):
            raise HTTPException(404, "宠物不存在")
        deleted = {}
        for table in ("foods", "health_records", "supplies", "daily_logs", "reminders"):
            deleted[table] = conn.execute(
                f"DELETE FROM {table} WHERE pet_id=?", (pet_id,)
            ).rowcount
        delete_row(conn, "pets", pet_id)
        return {"ok": True, "deleted": deleted}
