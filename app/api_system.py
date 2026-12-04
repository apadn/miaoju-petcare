"""系统设置、文件上传、商品查询、备份与健康检查。"""

import json
import re
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from . import backup
from .db import (
    BACKUP_DIR,
    DEFAULT_SETTINGS,
    UPLOAD_DIR,
    get_db,
    init_db,
    read_settings,
)
from .lookup import lookup
from .notify import dispatch
from .utils import APP_VERSION, now_str

router = APIRouter(prefix="/api", tags=["system"])

ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_UPLOAD = 8 * 1024 * 1024
SETTING_KEYS = set(DEFAULT_SETTINGS.keys())


@router.get("/health")
def health():
    return {"status": "ok", "time": now_str(), "app": "miaoju-petcare", "version": APP_VERSION}


# ---------------- 设置 ----------------
@router.get("/settings")
def get_settings():
    with get_db() as conn:
        return read_settings(conn)


@router.put("/settings")
def update_settings(payload: dict):
    if not isinstance(payload, dict):
        raise HTTPException(400, "设置内容格式不正确")
    updates = {}
    for key, value in payload.items():
        if key not in SETTING_KEYS:
            continue
        text = "" if value is None else str(value).strip()
        if key in ("bark_url", "webhook_url", "lookup_api") and text and not text.startswith("http"):
            raise HTTPException(400, f"{key} 需以 http:// 或 https:// 开头")
        if key == "webhook_method" and text and text.upper() not in ("GET", "POST"):
            raise HTTPException(400, "Webhook 请求方式只能是 GET 或 POST")
        if key in ("remind_advance_days", "expiry_warn_days", "food_runout_days", "backup_keep"):
            if text:
                if not text.isdigit():
                    raise HTTPException(400, f"{key} 需为正整数")
        if key == "webhook_method":
            text = text.upper()
        updates[key] = text

    with get_db() as conn:
        for key, value in updates.items():
            conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
        return read_settings(conn)


@router.post("/settings/test-notify")
def test_notify(payload: Optional[dict] = None):
    channel = (payload or {}).get("channel", "default")
    with get_db() as conn:
        settings = read_settings(conn)
    results = dispatch(
        settings,
        "喵居宠物管家 · 测试通知",
        "如果你看到这条消息，说明通知渠道已经配置成功 🐾",
        channel,
    )
    return {"results": results}


# ---------------- 上传 ----------------
@router.post("/upload")
async def upload(file: UploadFile = File(...)):
    filename = (file.filename or "").strip()
    if not filename:
        raise HTTPException(400, "文件名不能为空")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "仅支持 jpg / png / webp / gif 图片")
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "上传文件为空")
    if len(raw) > MAX_UPLOAD:
        raise HTTPException(413, "图片不能超过 8MB")
    name = f"{uuid.uuid4().hex}{ext}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / name).write_bytes(raw)
    return {"url": f"/uploads/{name}", "name": filename, "size": len(raw)}


# ---------------- 商品查询 ----------------
@router.get("/lookup")
def lookup_product(q: str):
    query = (q or "").strip()
    if not query:
        raise HTTPException(400, "请输入品牌、商品名称或条码")
    with get_db() as conn:
        settings = read_settings(conn)
    return lookup(query, settings)


# ---------------- 备份 ----------------
def _safe_snapshot(name: str) -> Path:
    if not re.fullmatch(r"[\w\-.]+\.db", name or ""):
        raise HTTPException(400, "备份文件名不合法")
    target = (BACKUP_DIR / name).resolve()
    if target.parent != BACKUP_DIR.resolve():
        raise HTTPException(400, "备份文件名不合法")
    if not target.exists():
        raise HTTPException(404, "备份文件不存在")
    return target


@router.get("/backup/snapshots")
def list_snapshots():
    return backup.list_snapshots()


@router.post("/backup/snapshots")
def create_snapshot():
    return backup.create_snapshot("manual")


@router.get("/backup/snapshots/{name}")
def download_snapshot(name: str):
    target = _safe_snapshot(name)
    return FileResponse(str(target), filename=name, media_type="application/octet-stream")


@router.delete("/backup/snapshots/{name}")
def delete_snapshot(name: str):
    target = _safe_snapshot(name)
    target.unlink()
    return {"ok": True}


@router.get("/backup/export")
def export_backup(format: str = "zip"):
    if format == "json":
        with get_db() as conn:
            payload = backup.export_json(conn)
        filename = f"miaoju-petcare-{now_str().replace(':', '').replace(' ', '-')}.json"
        return JSONResponse(
            content=payload,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    data = backup.export_zip()
    filename = f"miaoju-petcare-{now_str().replace(':', '').replace(' ', '-')}.zip"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/backup/import")
async def import_backup(file: UploadFile = File(...)):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "文件为空")
    name = (file.filename or "").lower()
    try:
        if name.endswith(".zip") or raw[:2] == b"PK":
            result = backup.import_zip(raw)
            init_db()
            return {"ok": True, "type": "zip", **result}
        if name.endswith(".json") or raw[:1] == b"{":
            payload = json.loads(raw.decode("utf-8"))
            with get_db() as conn:
                counts = backup.import_json(conn, payload)
            init_db()
            return {"ok": True, "type": "json", "counts": counts}
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(400, f"导入失败：{exc}")
    raise HTTPException(400, "仅支持 .zip 全量备份或 .json 数据文件")
