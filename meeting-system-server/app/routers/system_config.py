"""系统配置接口（业务字典与参数）。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SystemConfig, User
from app.utils.deps import get_current_user, require_permission
from app.utils.response import ok

router = APIRouter(prefix="/system-config", tags=["系统配置"])

DEFAULT_CONFIG = {
    "meeting_types": "正常会议,补录会议",
    "build_attributes": "新建,改建,扩建,其他",
    "road_grades": "主干路,次干路,支路,快速路,其他",
    "feedback_methods": "书面,电话,邮件,现场",
    "max_attachment_size_mb": "10",
    "max_attachment_count": "10",
    "token_expire_minutes": "480",
    "system_name": "道路审查会议管理系统",
}


class ConfigUpdate(BaseModel):
    configs: dict[str, str]


@router.get("")
def get_config(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = dict(DEFAULT_CONFIG)
    for row in db.query(SystemConfig).all():
        result[row.config_key] = row.config_value
    return ok(result)


@router.put("")
def update_config(
    data: ConfigUpdate,
    _: User = Depends(require_permission("/system/config:edit")),
    db: Session = Depends(get_db),
):
    for key, value in data.configs.items():
        row = db.query(SystemConfig).filter(SystemConfig.config_key == key).first()
        if row:
            row.config_value = value
        else:
            db.add(SystemConfig(config_key=key, config_value=value, description="自定义配置项"))
    db.commit()
    result = dict(DEFAULT_CONFIG)
    for row in db.query(SystemConfig).all():
        result[row.config_key] = row.config_value
    return ok(result, "系统配置保存成功")
