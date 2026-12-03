from datetime import datetime

from pydantic import BaseModel, Field


class LeaderOpinionCreate(BaseModel):
    # 审查单位：ID（部门选择）优先，文本兼容历史；二者至少有一个
    review_unit: str | None = Field(default=None, max_length=200)
    review_unit_id: int | None = None
    content: str = Field(min_length=1)
    feedback_at: datetime | None = None
    reviewer: str | None = Field(default=None, max_length=50)
    reviewer_id: int | None = None


class LeaderOpinionUpdate(BaseModel):
    review_unit: str | None = Field(default=None, max_length=200)
    review_unit_id: int | None = None
    content: str | None = None
    feedback_at: datetime | None = None
    reviewer: str | None = Field(default=None, max_length=50)
    reviewer_id: int | None = None


class FeedbackUnitCreate(BaseModel):
    unit_name: str = Field(min_length=1, max_length=200)
    contact_person: str | None = Field(default=None, max_length=50)
    contact_info: str | None = Field(default=None, max_length=100)
    feedback_at: datetime | None = None
    feedback_method: str | None = Field(default=None, max_length=50)


class FeedbackUnitUpdate(BaseModel):
    unit_name: str | None = Field(default=None, max_length=200)
    contact_person: str | None = Field(default=None, max_length=50)
    contact_info: str | None = Field(default=None, max_length=100)
    feedback_at: datetime | None = None
    feedback_method: str | None = Field(default=None, max_length=50)


class MemberOpinionCreate(BaseModel):
    # 审查单位/审查人：ID（部门/人员选择）优先，文本兼容历史
    review_unit: str | None = Field(default=None, max_length=200)
    review_unit_id: int | None = None
    content: str = Field(min_length=1)
    feedback_at: datetime | None = None
    reviewer: str | None = Field(default=None, max_length=50)
    reviewer_id: int | None = None
    # 补充意见标记：参会人自行追加；creator_id 不再由前端传入，统一记录当前填写人
    is_supplement: bool = False


class MemberOpinionUpdate(BaseModel):
    review_unit: str | None = Field(default=None, max_length=200)
    review_unit_id: int | None = None
    content: str | None = None
    feedback_at: datetime | None = None
    reviewer: str | None = Field(default=None, max_length=50)
    reviewer_id: int | None = None


class ReturnRequest(BaseModel):
    return_reason: str = Field(min_length=1)


class DeptAssignRequest(BaseModel):
    user_ids: list[int] = Field(default_factory=list)


class TransferRequest(BaseModel):
    """参会人意见转交：把当前意见的所有权转给另一用户（本级/下级部门）。"""
    to_user_id: int = Field(..., description="接收人用户ID")
    reason: str | None = Field(default=None, max_length=500, description="转交说明")
