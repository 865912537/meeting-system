from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_id: int | None = None
    level: int = Field(default=1, ge=1, le=3)
    sort_order: int = 0
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=100)
    parent_id: int | None = None
    level: int | None = Field(default=None, ge=1, le=3)
    sort_order: int | None = None
    is_active: bool | None = None
