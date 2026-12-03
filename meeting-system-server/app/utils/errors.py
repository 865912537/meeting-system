"""类型化业务错误与全局异常处理：客户端只看到规范化的错误结构。"""
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.utils.response import fail

logger = logging.getLogger("meeting-system")


class AppError(Exception):
    status_code = 400
    message = "请求失败"

    def __init__(self, message: str | None = None, status_code: int | None = None):
        self.message = message or self.message
        if status_code is not None:
            self.status_code = status_code
        super().__init__(self.message)


class BadRequestError(AppError):
    status_code = 400
    message = "请求参数错误"


class UnauthorizedError(AppError):
    status_code = 401
    message = "未登录或登录已过期"


class ForbiddenError(AppError):
    status_code = 403
    message = "无权限执行该操作"


class NotFoundError(AppError):
    status_code = 404
    message = "资源不存在"


class ConflictError(AppError):
    status_code = 409
    message = "资源冲突"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content=fail(exc.status_code, exc.message),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=fail(exc.status_code, str(exc.detail)),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError):
        errors = exc.errors()
        detail = errors[0].get("msg", "参数校验失败") if errors else "参数校验失败"
        return JSONResponse(status_code=422, content=fail(422, f"参数校验失败：{detail}"))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        logger.exception(
            "unhandled_error path=%s method=%s error=%s",
            request.url.path, request.method, type(exc).__name__,
        )
        return JSONResponse(status_code=500, content=fail(500, "服务器内部错误"))
