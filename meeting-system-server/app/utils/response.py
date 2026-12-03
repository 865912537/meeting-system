"""统一 JSON 响应封装：{code, message, data}。"""
from typing import Any


def ok(data: Any = None, message: str = "success", code: int = 200) -> dict:
    return {"code": code, "message": message, "data": data}


def paginated(items: list, total: int, page: int, page_size: int) -> dict:
    return ok({
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


def fail(code: int, message: str, data: Any = None) -> dict:
    return {"code": code, "message": message, "data": data}
