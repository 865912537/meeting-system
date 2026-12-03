"""FastAPI 应用入口。"""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.routers import (
    attachments, auth, category_fields, departments, drafts, feedback, logs,
    meeting_categories, meetings, roles, system_config, users,
)
from app.utils.errors import register_exception_handlers
from app.utils.logging_utils import log_error, new_request_id, setup_logging
from app.utils.response import ok

setup_logging()
init_db()

app = FastAPI(title="道路审查会议管理系统", version="v5.1", docs_url="/docs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = new_request_id()
    try:
        response = await call_next(request)
    except Exception:
        log_error("request_failed", path=request.url.path, method=request.method)
        raise
    response.headers["X-Request-ID"] = request_id
    return response


register_exception_handlers(app)

PREFIX = "/api/v1"
for router in (
    auth.router, departments.router, meeting_categories.router, category_fields.router, users.router,
    roles.router, meetings.router, drafts.router, feedback.router, attachments.router,
    logs.router, system_config.router,
):
    app.include_router(router, prefix=PREFIX)

settings.upload_path.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_path), name="uploads")


@app.get("/health", include_in_schema=False)
def health():
    return JSONResponse(ok({"status": "ok"}))


@app.get("/ready", include_in_schema=False)
def ready():
    return JSONResponse(ok({"status": "ready"}))


# 前端生产构建产物：构建后复制到 meeting-system-server/web。
# API、上传文件、文档与健康检查路由均在本段之前注册，不会被 SPA 回退拦截。
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "web"


@app.get("/{full_path:path}", include_in_schema=False)
def frontend_app(full_path: str):
    """托管前端静态文件，并对 SPA 前端路由回退到 index.html。"""
    reserved = ("api", "uploads", "docs", "redoc", "openapi.json")
    first = full_path.split("/", 1)[0]
    if first in reserved:
        raise HTTPException(status_code=404, detail="Not Found")

    root = FRONTEND_DIR.resolve()
    candidate = (root / full_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not Found")

    if candidate.is_file():
        return FileResponse(candidate)
    index = root / "index.html"
    if index.is_file():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="前端构建产物不存在，请先执行前端构建并复制到 web 目录")
