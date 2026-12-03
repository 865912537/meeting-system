"""附件相关请求模型。"""
from pydantic import BaseModel, Field


class AttachmentBatchDelete(BaseModel):
    """批量删除附件请求体：ids 为附件 ID 列表。"""
    ids: list[int] = Field(min_length=1, max_length=100)
