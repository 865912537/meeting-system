from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class ProjectInfoInput(BaseModel):
    road_name: str | None = Field(default=None, max_length=200)
    owner_unit: str | None = Field(default=None, max_length=200)
    design_unit: str | None = Field(default=None, max_length=200)
    build_attribute: str | None = Field(default=None, max_length=50)
    road_grade: str | None = Field(default=None, max_length=50)
    design_mileage: float | str | None = None
    start_point: str | None = Field(default=None, max_length=200)
    end_point: str | None = Field(default=None, max_length=200)
    plan_start_date: date | str | None = None
    build_period: str | None = Field(default=None, max_length=100)
    custom_data: dict[str, Any] | None = None


class MeetingCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    meeting_time_start: datetime
    meeting_time_end: datetime
    location: str = Field(min_length=1, max_length=200)
    review_unit: str = Field(min_length=1, max_length=200)
    liaison: str | None = Field(default=None, max_length=50)
    assigned_leader: str | None = Field(default=None, max_length=50)
    category_id: int
    supplement_reason: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, max_length=20)
    leader_ids: list[int] = []
    member_ids: list[int] = []
    # 参会部门：会议无法明确参会人时先指定部门，由部门负责人后续指派具体人员
    member_dept_ids: list[int] = []
    project_info: ProjectInfoInput | None = None


class MeetingUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    meeting_time_start: datetime | None = None
    meeting_time_end: datetime | None = None
    location: str | None = Field(default=None, max_length=200)
    review_unit: str | None = Field(default=None, max_length=200)
    liaison: str | None = Field(default=None, max_length=50)
    assigned_leader: str | None = Field(default=None, max_length=50)
    category_id: int | None = None
    supplement_reason: str | None = Field(default=None, max_length=500)
    status: str | None = Field(default=None, max_length=20)
    leader_ids: list[int] | None = None
    member_ids: list[int] | None = None
    member_dept_ids: list[int] | None = None
    project_info: ProjectInfoInput | None = None


class StatusUpdate(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class LeaderHandover(BaseModel):
    """会议负责人整体移交：把当前负责人及名下负责人意见一并交给接收人。"""
    to_user_id: int
    reason: str | None = Field(default=None, max_length=500)
