"""结构化 JSON 日志，贯穿请求 ID。"""
import contextvars
import json
import logging
import uuid

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)


def setup_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()

    class JsonFormatter(logging.Formatter):
        def format(self, record: logging.LogRecord) -> str:
            return json.dumps({
                "level": record.levelname,
                "logger": record.name,
                "request_id": request_id_var.get(),
                "message": record.getMessage(),
            }, ensure_ascii=False)

    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)


def new_request_id() -> str:
    value = uuid.uuid4().hex[:16]
    request_id_var.set(value)
    return value


def log_info(message: str, **fields) -> None:
    logging.getLogger("meeting-system").info(
        "%s %s", message, json.dumps(fields, ensure_ascii=False, default=str)
    )


def log_error(message: str, **fields) -> None:
    logging.getLogger("meeting-system").error(
        "%s %s", message, json.dumps(fields, ensure_ascii=False, default=str)
    )
