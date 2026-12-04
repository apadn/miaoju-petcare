"""喵居 · 宠物日常管理系统 入口。"""

import asyncio
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import api_health, api_inventory, api_pets, api_plan, api_system, auth
from .db import UPLOAD_DIR, get_db, init_db, init_dirs
from .scheduler import scheduler_loop
from .utils import APP_VERSION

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


app = FastAPI(title="喵居宠物管家", version=APP_VERSION, lifespan=lifespan)


@app.middleware("http")
async def auth_guard(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path != "/api/health" and not path.startswith("/api/auth/"):
        with get_db() as conn:
            if not auth.is_authenticated(request, conn):
                return JSONResponse({"detail": "未登录"}, status_code=401)
    return await call_next(request)


app.include_router(auth.router)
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
