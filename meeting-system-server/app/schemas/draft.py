"""会议草稿请求模型。"""
from typing import Any

from pydantic import BaseModel, Field, field_validator

ALLOWED_MODES = {"create", "supplement", "edit"}


class DraftSave(BaseModel):
    mode: str = Field(default="create", max_length=20)
    edit_id: int | None = None
    category_id: int | None = None
    # 表单值（日期已由前端序列化为字符串，文件字段不传 File 对象）
    form_data: dict[str, Any] = Field(default_factory=dict)
    # 动态字段定义快照，恢复时用于重新渲染基础信息区
    custom_fields: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("mode")
    @classmethod
    def _valid_mode(cls, v: str) -> str:
        if v not in ALLOWED_MODES:
            raise ValueError(f"不支持的草稿模式：{v}")
        return v
