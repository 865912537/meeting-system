"""部门层级权限：数据可见范围、意见操作权限、会议操作权限。

内置超级管理员：users 表中 id=1 且 username='admin' 的记录，
是系统唯一的最高权限账号，绕过所有角色/权限码判断且不依赖角色表。
"""
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import Department, Meeting, User

SUPER_ADMIN_ID = 1
SUPER_ADMIN_USERNAME = "admin"
# 内置角色：仅超级管理员可授予/修改（编码可能被超级管理员改掉，故同时按 ID 锁定）
PROTECTED_ROLE_CODES = ("system_admin", "admin")
PROTECTED_ROLE_IDS = (1, 2)


def is_super_admin(user: User | None) -> bool:
    """是否为内置超级管理员（必须同时满足 id=1 与 username=admin）。"""
    return bool(
        user is not None
        and user.id == SUPER_ADMIN_ID
        and user.username == SUPER_ADMIN_USERNAME
    )


def has_role(user: User, *codes: str) -> bool:
    """用户拥有任一指定角色编码即通过；内置超级管理员始终通过。"""
    if is_super_admin(user):
        return True
    return bool(set(codes) & set(user.role_codes))


def is_meeting_leader(user: User) -> bool:
    """是否具备参会负责人权限：角色勾选标记，或管理员角色。"""
    return has_role(user, "system_admin", "admin") or any(
        bool(getattr(r, "is_meeting_leader", False)) for r in user.all_roles
    )


def meeting_leader_id(meeting: Meeting) -> int:
    """会议当前负责人 ID：未移交时回退到发起人，兼容历史数据。"""
    return meeting.current_leader_id or meeting.creator_id


def get_user_department(db: Session, user: User) -> Department | None:
    if user.department is not None:
        return user.department
    return db.query(Department).filter(Department.id == user.department_id).first()


def get_user_dept_level(db: Session, user: User) -> int:
    dept = get_user_department(db, user)
    return dept.level if dept else 99


def get_visible_department_ids(db: Session, user: User) -> list[int]:
    """可见部门范围：1/2级全部；3级本级+子部门；4级仅本级。"""
    dept = get_user_department(db, user)
    if not dept:
        return []
    if dept.level in (1, 2):
        return [d.id for d in db.query(Department).all()]
    if dept.level == 3:
        return _get_subtree_ids(db, dept.id)
    return [dept.id]


def get_user_department_subtree(db: Session, user: User) -> list[int]:
    """当前用户所属部门及其全部下级部门（所有层级统一规则，不按 level 放宽）。

    用于会议「参会负责人/参会部门/参会人」的选择范围校验；
    超管在根部门时子树即为全部部门。
    """
    dept = get_user_department(db, user)
    if not dept:
        return []
    return _get_subtree_ids(db, dept.id)


def _get_subtree_ids(db: Session, dept_id: int) -> list[int]:
    ids = [dept_id]
    children = db.query(Department).filter(Department.parent_id == dept_id).all()
    for child in children:
        ids.extend(_get_subtree_ids(db, child.id))
    return ids


def get_visible_meeting_ids(db: Session, user: User) -> list[int] | None:
    """会议可见范围（列表过滤用）：
    - 内置超级管理员：返回 None 表示不限制（可见全部会议）；
    - 其他用户（含系统管理员/管理员角色）：可见「自己发起的」∪「本部门及以下部门发起的」会议。
    """
    if is_super_admin(user):
        return None
    dept = get_user_department(db, user)
    subtree_ids = _get_subtree_ids(db, dept.id) if dept else []
    rows = db.query(Meeting.id).filter(or_(
        Meeting.creator_id == user.id,
        Meeting.current_leader_id == user.id,
        Meeting.department_id.in_(subtree_ids or [-1]),
    )).all()
    return [r[0] for r in rows]


def can_view_meeting(db: Session, user: User, meeting: Meeting) -> bool:
    """单场会议可见性判断，与 get_visible_meeting_ids 规则一致。"""
    if is_super_admin(user):
        return True
    if meeting.creator_id == user.id:
        return True
    if meeting.current_leader_id == user.id:
        return True
    dept = get_user_department(db, user)
    if not dept:
        return False
    return meeting.department_id in _get_subtree_ids(db, dept.id)


def expand_department_subtrees(db: Session, dept_ids: list[int] | None) -> set[int]:
    """将一组部门扩展为「这些部门及其所有下级部门」的 ID 集合。"""
    result: set[int] = set()
    for did in dept_ids or []:
        result.update(_get_subtree_ids(db, did))
    return result


def can_operate_opinion(db: Session, user: User, opinion_dept_level: int) -> bool:
    """退回/锁定权限：一二级可操作全部；三级仅可操作四级；其余需层级更高。"""
    if has_role(user, "system_admin", "admin"):
        return True
    return get_user_dept_level(db, user) < opinion_dept_level


def can_create_meeting(user: User) -> bool:
    return has_role(user, "system_admin", "admin", "reporter")


def can_edit_meeting(db: Session, user: User, meeting: Meeting) -> bool:
    if has_role(user, "system_admin", "admin"):
        return True
    return meeting.creator_id == user.id and can_create_meeting(user)


def can_delete_meeting(user: User) -> bool:
    return has_role(user, "system_admin")


def can_sign_opinion(user: User, opinion_creator_id: int) -> bool:
    return opinion_creator_id == user.id
