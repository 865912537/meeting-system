"""会议类别自定义字段定义的请求模型。"""
from typing import Any

from pydantic import BaseModel, Field, field_validator

ALLOWED_TYPES = {"text", "textarea", "date", "file", "select"}


class FieldItem(BaseModel):
    """单条字段定义，新建时可不带 id，保存时由服务端生成。"""
    id: int | None = None
    field_key: str | None = Field(default=None, max_length=50)
    label: str = Field(min_length=1, max_length=100)
    field_type: str = Field(default="text")
    options: list[str] = Field(default_factory=list)
    required: bool = False
    placeholder: str | None = Field(default=None, max_length=200)
    sort_order: int = 0
    is_active: bool = True

    @field_validator("field_key")
    @classmethod
    def _valid_key(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None  # 由服务端自动生成
        key = v.strip()
        if not key.isidentifier():
            raise ValueError("字段标识只能包含字母、数字和下划线，且不能以数字开头")
        return key

    @field_validator("field_type")
    @classmethod
    def _valid_type(cls, v: str) -> str:
        if v not in ALLOWED_TYPES:
            raise ValueError(f"不支持的字段类型：{v}")
        return v

    @field_validator("options")
    @classmethod
    def _valid_options(cls, v: list[str]) -> list[str]:
        if len(v) > 50:
            raise ValueError("选项数量不能超过 50 个")
        return [str(x) for x in v]


class FieldsSave(BaseModel):
    fields: list[FieldItem] = Field(default_factory=list)


class CustomDataIn(BaseModel):
    """自定义字段值：key -> 值，文件字段对应附件 ID 列表。"""
    values: dict[str, Any] = Field(default_factory=dict)
