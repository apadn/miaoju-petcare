"""喵居 · 宠物日常管理系统 入口。"""

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import api_health, api_inventory, api_pets, api_plan, api_system
from .db import UPLOAD_DIR, init_db, init_dirs
from .scheduler import scheduler_loop

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

init_dirs()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    task = asyncio.create_task(scheduler_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="喵居宠物管家", version="1.0.0", lifespan=lifespan)

app.include_router(api_pets.router)
app.include_router(api_inventory.router)
app.include_router(api_health.router)
app.include_router(api_plan.router)
app.include_router(api_system.router)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    icon = STATIC_DIR / "icons" / "favicon.ico"
    if icon.exists():
        return FileResponse(str(icon), media_type="image/x-icon")
    return Response(status_code=204)


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(
        str(STATIC_DIR / "manifest.webmanifest"),
        media_type="application/manifest+json",
    )
