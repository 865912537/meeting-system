"""ORM 对象序列化辅助。"""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import DeclarativeBase


def serialize(obj, fields: list[str] | None = None) -> dict | None:
    """将 SQLAlchemy 对象转换为可 JSON 序列化的字典。"""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj
    names = fields or [c.key for c in obj.__table__.columns]
    result = {}
    for name in names:
        value = getattr(obj, name, None)
        if isinstance(value, (datetime, date)):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        result[name] = value
    return result


def serialize_list(items, fields: list[str] | None = None) -> list[dict]:
    return [serialize(item, fields) for item in items]
