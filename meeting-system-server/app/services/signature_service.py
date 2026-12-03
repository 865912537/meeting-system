"""会议签收：被指派的部门或人员首次查看会议即自动签收。"""
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Department, Meeting, MeetingSignature, User
from app.utils.permission import get_user_department_subtree, is_super_admin


def sync_signatures(db: Session, meeting_id: int) -> None:
    """按当前参会人员/参会部门同步签收对象；保留已签收状态，清理已移除的对象。"""
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        return

    targets: set[tuple[str, int]] = set()
    for p in meeting.personnel or []:
        targets.add(("user", p.user_id))
    for a in meeting.dept_assignments or []:
        targets.add(("dept", a.department_id))

    existing = {
        (s.target_type, s.target_id): s
        for s in db.query(MeetingSignature).filter(MeetingSignature.meeting_id == meeting_id).all()
    }
    # 清理不再是指派对象的签收记录
    for key, row in existing.items():
        if key not in targets:
            db.delete(row)
    # 新增缺失的签收对象
    for key in targets:
        if key not in existing:
            db.add(MeetingSignature(meeting_id=meeting_id, target_type=key[0], target_id=key[1]))
    db.flush()


def signature_list(db: Session, meeting_id: int) -> tuple[list[dict], bool]:
    """返回签收清单与是否全部签收。"""
    rows = (
        db.query(MeetingSignature)
        .filter(MeetingSignature.meeting_id == meeting_id)
        .order_by(MeetingSignature.id).all()
    )
    result = []
    for s in rows:
        name = None
        if s.target_type == "user":
            u = db.query(User).filter(User.id == s.target_id).first()
            name = u.real_name if u else None
        else:
            d = db.query(Department).filter(Department.id == s.target_id).first()
            name = d.name if d else None
        signer = db.query(User).filter(User.id == s.signer_id).first() if s.signer_id else None
        result.append({
            "target_type": s.target_type,
            "target_id": s.target_id,
            "name": name,
            "signed": bool(s.signed_at),
            "signer_name": signer.real_name if signer else None,
            "signed_at": s.signed_at.isoformat() if s.signed_at else None,
        })
    all_signed = bool(result) and all(x["signed"] for x in result)
    return result, all_signed


def auto_sign(db: Session, user: User, meeting_id: int) -> tuple[list[dict], bool]:
    """当前用户查看会议时，自动签收其对应的参会人/参会部门记录。"""
    sync_signatures(db, meeting_id)
    rows = (
        db.query(MeetingSignature)
        .filter(MeetingSignature.meeting_id == meeting_id, MeetingSignature.signed_at.is_(None))
        .all()
    )
    my_depts = set(get_user_department_subtree(db, user)) if not is_super_admin(user) else set()
    changed = False
    for s in rows:
        matched = False
        if s.target_type == "user":
            matched = s.target_id == user.id
        elif s.target_type == "dept":
            matched = s.target_id in my_depts
        if matched:
            s.signed_at = datetime.now()
            s.signer_id = user.id
            changed = True
    if changed:
        db.commit()
    return signature_list(db, meeting_id)
