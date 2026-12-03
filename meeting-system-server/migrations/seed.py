"""初始化种子数据：部门、角色、权限、用户、会议类别及演示会议。"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    Attachment, CategoryField, Department, FeedbackUnit, LeaderOpinion, Meeting,
    MeetingCategory, MeetingPersonnel, MemberOpinion, OperationLog,
    OpinionFlowRecord, Permission, ProjectInfo, Role, RolePermission, User, UserRole,
)
from app.utils.security import hash_password


DEPARTMENTS = [
    ("系统管理", "SYSTEM", 1, None),
    ("秩序大队", "ORDER_BRIGADE", 2, 1),
    ("城市道路大队一", "ROAD_BRIGADE_1", 3, 2),
    ("城市道路大队二", "ROAD_BRIGADE_2", 3, 2),
    ("城市道路一中队", "ROAD_SQ_1_1", 4, 3),
    ("城市道路二中队", "ROAD_SQ_1_2", 4, 3),
    ("城市道路三中队", "ROAD_SQ_2_1", 4, 4),
    ("城市道路四中队", "ROAD_SQ_2_2", 4, 4),
]

ROLES = [
    ("系统管理员", "system_admin", "系统最高权限，可管理所有功能"),
    ("管理员", "admin", "秩序大队管理员，可查看操作所有会议"),
    ("上报会议", "reporter", "城市道路大队，可发起和上报会议"),
    ("查看会议", "viewer", "城市道路中队，可查看本中队会议"),
]

PERMISSIONS = [
    ("会议管理", "/", None, "menu", 1),
    ("发起会议", "/meetings/create", None, "menu", 2),
    ("会议补录", "/meetings/supplement", None, "menu", 3),
    ("组织管理", "/org", None, "menu", 4),
    ("部门管理", "/departments", 4, "menu", 1),
    ("用户管理", "/users", 4, "menu", 2),
    ("角色管理", "/roles", 4, "menu", 3),
    ("会议类别", "/meeting-categories", 4, "menu", 4),
    ("系统设置", "/system", None, "menu", 5),
    ("操作日志", "/system/logs", 9, "menu", 1),
    ("系统配置", "/system/config", 9, "menu", 2),
]

# 模块编辑权限：非内置超级管理员必须在角色管理中勾选对应项才可新增/修改/删除
# 会议/反馈的编辑权限挂到「会议管理」菜单（code="/"）下，与其余管理模块一致由角色管理配置。
EDIT_PERMISSIONS = [
    ("部门编辑", "/departments:edit", "/departments", 1),
    ("用户编辑", "/users:edit", "/users", 1),
    ("角色编辑", "/roles:edit", "/roles", 1),
    ("会议类别编辑", "/meeting-categories:edit", "/meeting-categories", 1),
    ("系统配置编辑", "/system/config:edit", "/system/config", 1),
    ("会议编辑", "/meetings:edit", "/", 4),
    ("会议反馈编辑", "/meetings/feedback:edit", "/", 5),
]

# 反馈流转权限：签收/反馈/提交/退回/锁定/解锁/部门指派属于业务流程动作，
# 默认授予全部业务角色以保证流程可用；仍纳入角色权限树，可由管理员按需收回。
FEEDBACK_FLOW_PERMISSION = ("反馈流转", "/meetings/feedback:flow", "/", 6)

# 新增权限的默认授权角色（「普通用户默认无编辑权」）：
# - 会议编辑/反馈编辑：仅两个内置管理员角色默认拥有，普通业务角色默认无编辑权；
#   管理员可在「角色管理 → 权限」中按需授予。
# - 反馈流转：签收/反馈/提交/退回/锁定/部门指派等业务流程动作，所有业务角色均需参与，
#   默认授予以保证既有流程可用；仍纳入权限树，管理员可收回。
NEW_PERMISSION_DEFAULT_ROLES = {
    "/meetings:edit": ("system_admin", "admin"),
    "/meetings/feedback:edit": ("system_admin", "admin"),
    "/meetings/feedback:flow": ("system_admin", "admin", "reporter", "viewer", "Department_Head", "Meeting_person"),
}

CATEGORIES = [
    ("道路审查会议", None, 1, 1),
    ("初步审查", 1, 2, 1),
    ("详细审查", 1, 2, 2),
    ("最终审查", 1, 2, 3),
    ("工程审查会议", None, 1, 2),
    ("设计审查", 5, 2, 1),
    ("施工审查", 5, 2, 2),
    ("验收审查", 5, 2, 3),
    ("规划审查会议", None, 1, 3),
    ("建筑审查", None, 1, 4),
]

# L2/L3 依赖父级 ID，单独按名称解析插入，避免硬编码 ID
# 名称加前缀避免与已有「初步审查」冲突
CATEGORY_CHILDREN = [
    ("建筑初步审查", "建筑审查", 2, 1),
    ("自定义基础数据", "建筑初步审查", 3, 1),
]

# L3「自定义基础数据」类别的自定义字段示例
CATEGORY_FIELDS = [
    ("building_name", "建筑名称", "text", [], True, "请输入建筑名称"),
    ("owner_unit", "业主单位", "text", [], True, "请输入业主单位"),
    ("area_detail", "建筑面积详情", "textarea", [], False, "请输入建筑面积、楼层等详情"),
    ("plan_start_date", "拟启时间", "date", [], False, None),
    ("project_docs", "项目资料", "file", [], False, None),
]

# 用户名, 真实姓名, 部门ID, 角色ID, 电话
USERS = [
    ("admin", "系统管理员", 1, 1, "13800138000"),
    ("wangju", "王局长", 2, 2, "13900139001"),
    ("zhangzong", "张总工", 2, 2, "13900139002"),
    ("wangke", "王科长", 2, 2, "13900139003"),
    ("liudui", "刘大队", 3, 3, "13700137001"),
    ("chenming", "陈明", 3, 3, "13700137002"),
    ("sundui", "孙队长", 5, 4, "13600136001"),
    ("liming", "李明", 5, 4, "13600136002"),
    ("zhaogang", "赵刚", 5, 4, "13600136003"),
    ("zhoufang", "周芳", 6, 4, "13600136004"),
    ("wuming", "吴明", 7, 4, "13600136005"),
]


def _seed_departments(db: Session) -> None:
    if db.query(Department).count():
        return
    for name, code, level, parent_id in DEPARTMENTS:
        db.add(Department(name=name, code=code, level=level, parent_id=parent_id,
                          sort_order=len(name), is_active=True))
    db.commit()


def _seed_roles_permissions(db: Session) -> None:
    if db.query(Role).count():
        return
    for name, code, desc in ROLES:
        db.add(Role(name=name, code=code, description=desc,
                    is_dept_leader=(code == "reporter"),
                    is_meeting_leader=(code == "reporter"), is_active=True))
    db.commit()
    for name, code, parent_id, typ, order in PERMISSIONS:
        db.add(Permission(name=name, code=code, parent_id=parent_id,
                          type=typ, sort_order=order, is_active=True))
    db.commit()
    granted = {1: list(range(1, 12)), 2: list(range(1, 9)), 3: [1, 2, 3], 4: [1]}
    for role_id, pids in granted.items():
        for pid in pids:
            db.add(RolePermission(role_id=role_id, permission_id=pid))
    db.commit()


def _seed_users(db: Session) -> None:
    if db.query(User).count():
        return
    for username, real_name, dept_id, role_id, phone in USERS:
        user = User(username=username, password_hash=hash_password("123456"),
                    real_name=real_name, department_id=dept_id, role_id=role_id,
                    phone=phone, is_active=True)
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role_id))
    db.commit()


def _seed_categories(db: Session) -> None:
    # 用户可能已删除/重建默认类别；只要类别表非空就不再补种，避免把已删除的
    # 父类别重新插入、或用硬编码 parent_id 造成外键失败。
    if db.query(MeetingCategory).count():
        return
    changed = False
    for name, parent_id, level, order in CATEGORIES:
        if db.query(MeetingCategory).filter(MeetingCategory.name == name).count():
            continue
        db.add(MeetingCategory(name=name, parent_id=parent_id, level=level,
                               sort_order=order, is_active=True))
        db.flush()
        changed = True
    db.commit()
    # 子类别按名称解析父级，避免依赖自增 ID；对每个库幂等补充
    for name, parent_name, level, order in CATEGORY_CHILDREN:
        if db.query(MeetingCategory).filter(MeetingCategory.name == name).count():
            continue
        parent = db.query(MeetingCategory).filter(MeetingCategory.name == parent_name).first()
        if not parent:
            continue
        db.add(MeetingCategory(name=name, parent_id=parent.id,
                               level=level, sort_order=order, is_active=True))
        db.flush()
        changed = True
    if changed:
        db.commit()


def _seed_category_fields(db: Session) -> None:
    target = db.query(MeetingCategory).filter(MeetingCategory.name == "自定义基础数据").first()
    if not target or db.query(CategoryField).filter(CategoryField.category_id == target.id).count():
        return
    import json
    for index, (key, label, ftype, options, required, placeholder) in enumerate(CATEGORY_FIELDS):
        db.add(CategoryField(
            category_id=target.id, field_key=key, label=label, field_type=ftype,
            options=json.dumps(options, ensure_ascii=False), required=required,
            placeholder=placeholder, sort_order=index + 1, is_active=True,
        ))
    db.commit()


def _seed_meetings(db: Session) -> None:
    if db.query(Meeting).count():
        return
    now = datetime.now()
    samples = [
        dict(title="XX道路工程初步审查会议", start=now - timedelta(days=2, hours=2),
             end=now - timedelta(days=2), location="3号会议室", review_unit="秩序大队",
             liaison="李明", leader="王局长", category=2, dept=2, creator=2,
             status="feedback_completed", supplement=None,
             leaders=[2, 3], members=[6, 7, 8, 9, 10, 11], road="XX路"),
        dict(title="YY路改造工程专项审查会议", start=now - timedelta(days=5, hours=3),
             end=now - timedelta(days=5), location="1号会议室", review_unit="城市道路大队一",
             liaison="陈明", leader="刘大队", category=6, dept=3, creator=5,
             status="ongoing", supplement=None,
             leaders=[5], members=[7, 8, 9], road="YY路"),
        dict(title="ZZ大道延长线补录审查会议", start=now - timedelta(days=1, hours=1),
             end=now - timedelta(days=1), location="5号会议室", review_unit="城市道路一中队",
             liaison="赵刚", leader="孙队长", category=2, dept=5, creator=7,
             status="pending_review", supplement="原会议通知遗漏，会后补录",
             leaders=[7], members=[8, 9], road="ZZ大道"),
    ]
    # 演示会议依赖固定的用户/部门/类别 ID；用户自行删改过基础数据后这些 ID 可能已不存在，
    # 此时若强行补种会触发外键约束导致应用无法启动，故依赖不全时直接跳过。
    needed_user_ids = {uid for s in samples
                       for uid in ([s["creator"]] + s["leaders"] + s["members"])}
    needed_dept_ids = {s["dept"] for s in samples}
    needed_category_ids = {s["category"] for s in samples}
    if not needed_user_ids <= {r[0] for r in db.query(User.id).all()}:
        return
    if not needed_dept_ids <= {r[0] for r in db.query(Department.id).all()}:
        return
    if not needed_category_ids <= {r[0] for r in db.query(MeetingCategory.id).all()}:
        return

    for s in samples:
        meeting = Meeting(
            title=s["title"], meeting_time_start=s["start"], meeting_time_end=s["end"],
            location=s["location"], review_unit=s["review_unit"], liaison=s["liaison"],
            assigned_leader=s["leader"], category_id=s["category"], supplement_reason=s["supplement"],
            status=s["status"], creator_id=s["creator"], department_id=s["dept"],
        )
        db.add(meeting)
        db.flush()
        for uid in s["leaders"]:
            db.add(MeetingPersonnel(meeting_id=meeting.id, user_id=uid, role_type="leader"))
        for uid in s["members"]:
            db.add(MeetingPersonnel(meeting_id=meeting.id, user_id=uid, role_type="member"))
        db.add(ProjectInfo(
            meeting_id=meeting.id, road_name=s["road"], owner_unit="市交通局",
            design_unit="市政设计院", build_attribute="新建", road_grade="主干路",
            design_mileage=3.5, start_point="A路口", end_point="B路口",
            plan_start_date=(now + timedelta(days=30)).date(), build_period="12个月",
        ))
        db.add(LeaderOpinion(
            meeting_id=meeting.id, review_unit=s["review_unit"],
            content="经审查，该道路工程设计方案基本可行，建议按程序推进后续工作。",
            feedback_at=s["end"], reviewer=s["leader"],
        ))
        db.add(FeedbackUnit(
            meeting_id=meeting.id, unit_name="秩序大队", contact_person="王科长",
            contact_info="13900139003", feedback_at=s["end"], feedback_method="书面",
        ))
        for idx, uid in enumerate(s["members"][:3]):
            status = "locked" if idx == 0 and meeting.status == "feedback_completed" else (
                "received" if idx == 1 else "pending")
            participant = "feedbacked" if status == "locked" else (
                "pending_feedback" if status == "received" else "pending_sign")
            member_dept = db.query(User).filter(User.id == uid).first().department_id
            db.add(MemberOpinion(
                meeting_id=meeting.id, review_unit=db.query(Department).filter(
                    Department.id == member_dept).first().name,
                content="建议完善人行道宽度及无障碍设施设计，补充排水专项说明。",
                feedback_at=s["end"] if status != "pending" else None,
                reviewer=db.query(User).filter(User.id == uid).first().real_name,
                status=status, participant_status=participant,
                creator_id=uid, department_id=member_dept,
            ))
    db.commit()


def _seed_edit_permissions(db: Session) -> None:
    """幂等补充模块编辑/流转权限，并按 NEW_PERMISSION_DEFAULT_ROLES 授权（存量库同样生效）。"""
    all_defs = list(EDIT_PERMISSIONS) + [FEEDBACK_FLOW_PERMISSION]
    for name, code, parent_code, order in all_defs:
        row = db.query(Permission).filter(Permission.code == code).first()
        if not row:
            parent = db.query(Permission).filter(Permission.code == parent_code).first()
            row = Permission(name=name, code=code, parent_id=parent.id if parent else None,
                             type="action", sort_order=order, is_active=True)
            db.add(row)
            db.flush()
        # 旧库里已有的 5 个编辑权限保持原有授权（仅内置管理员角色），不额外扩散；
        # 新增的会议/反馈权限按默认角色表授权。
        for role_code in NEW_PERMISSION_DEFAULT_ROLES.get(code, ("system_admin", "admin")):
            role = db.query(Role).filter(Role.code == role_code).first()
            if role and not db.query(RolePermission).filter(
                RolePermission.role_id == role.id, RolePermission.permission_id == row.id).first():
                db.add(RolePermission(role_id=role.id, permission_id=row.id))
    db.commit()


def _purge_orphan_flow_records(db: Session) -> None:
    """修复历史数据：意见已删除但流转记录残留的行会误拦账号删除。"""
    orphan_ids = [
        r[0] for r in db.query(OpinionFlowRecord.id)
        .outerjoin(MemberOpinion, OpinionFlowRecord.opinion_id == MemberOpinion.id)
        .filter(MemberOpinion.id.is_(None)).all()
    ]
    if orphan_ids:
        db.query(OpinionFlowRecord).filter(OpinionFlowRecord.id.in_(orphan_ids)).delete(
            synchronize_session=False)
        db.commit()


def seed_all() -> None:
    db = SessionLocal()
    try:
        _purge_orphan_flow_records(db)
        _seed_departments(db)
        _seed_roles_permissions(db)
        _seed_edit_permissions(db)
        _seed_users(db)
        _seed_categories(db)
        _seed_category_fields(db)
        _seed_meetings(db)
    finally:
        db.close()
