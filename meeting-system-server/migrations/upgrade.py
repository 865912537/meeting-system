"""幂等升级：为已有数据库补充新列，不破坏历史数据。"""
from sqlalchemy import inspect, text

from app.database import engine


def _columns(table: str) -> set[str]:
    return {col["name"] for col in inspect(engine).get_columns(table)}


def upgrade() -> None:
    changes = []
    had_user_roles = inspect(engine).has_table("user_roles")
    with engine.begin() as conn:
        pi_cols = _columns("project_infos") if inspect(engine).has_table("project_infos") else set()
        if pi_cols and "custom_data" not in pi_cols:
            conn.execute(text("ALTER TABLE project_infos ADD COLUMN custom_data TEXT DEFAULT '{}'"))
            changes.append("project_infos.custom_data")

        att_cols = _columns("attachments") if inspect(engine).has_table("attachments") else set()
        if att_cols and "field_key" not in att_cols:
            conn.execute(text("ALTER TABLE attachments ADD COLUMN field_key VARCHAR(50)"))
            changes.append("attachments.field_key")

        mp_cols = _columns("meeting_personnel") if inspect(engine).has_table("meeting_personnel") else set()
        if mp_cols and "dept_assignment_id" not in mp_cols:
            conn.execute(text(
                "ALTER TABLE meeting_personnel ADD COLUMN dept_assignment_id INTEGER "
                "REFERENCES meeting_dept_assignments(id)"
            ))
            changes.append("meeting_personnel.dept_assignment_id")

        mo_cols = _columns("member_opinions") if inspect(engine).has_table("member_opinions") else set()
        if mo_cols and "dept_assignment_id" not in mo_cols:
            conn.execute(text(
                "ALTER TABLE member_opinions ADD COLUMN dept_assignment_id INTEGER "
                "REFERENCES meeting_dept_assignments(id)"
            ))
            changes.append("member_opinions.dept_assignment_id")

        # 审查单位/审查人关联 ID（部门选择 + 参会人选择），文本字段保留用于兼容历史数据
        lo_cols = _columns("leader_opinions") if inspect(engine).has_table("leader_opinions") else set()
        for col in ("review_unit_id", "reviewer_id", "creator_id"):
            if lo_cols and col not in lo_cols:
                ref = "departments" if col == "review_unit_id" else "users"
                conn.execute(text(
                    f"ALTER TABLE leader_opinions ADD COLUMN {col} INTEGER REFERENCES {ref}(id)"
                ))
                changes.append(f"leader_opinions.{col}")
        for col in ("review_unit_id", "reviewer_id"):
            if mo_cols and col not in mo_cols:
                ref = "departments" if col == "review_unit_id" else "users"
                conn.execute(text(
                    f"ALTER TABLE member_opinions ADD COLUMN {col} INTEGER REFERENCES {ref}(id)"
                ))
                changes.append(f"member_opinions.{col}")

        # 参会负责人意见流转：状态轨与签收信息。已有记录默认视为已签收、待反馈。
        leader_flow_cols = {
            "status": "VARCHAR(20) DEFAULT 'pending'",
            "participant_status": "VARCHAR(20) DEFAULT 'signed'",
            "signed_at": "DATETIME",
            "signed_by": "INTEGER REFERENCES users(id)",
        }
        for col, ddl in leader_flow_cols.items():
            if lo_cols and col not in lo_cols:
                conn.execute(text(f"ALTER TABLE leader_opinions ADD COLUMN {col} {ddl}"))
                changes.append(f"leader_opinions.{col}")
        if lo_cols:
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_leader_opinions_status ON leader_opinions(status)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_leader_opinions_participant_status ON leader_opinions(participant_status)"))

        # 流转记录增加意见类型，避免参会人意见与负责人意见 id 重叠时串记录
        fr_cols = _columns("opinion_flow_records") if inspect(engine).has_table("opinion_flow_records") else set()
        if fr_cols and "opinion_type" not in fr_cols:
            conn.execute(text("ALTER TABLE opinion_flow_records ADD COLUMN opinion_type VARCHAR(20) DEFAULT 'member'"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_opinion_flow_records_type ON opinion_flow_records(opinion_type)"))
            changes.append("opinion_flow_records.opinion_type")

        # 补充意见标记：参会人自行追加的意见（区别于部门负责人指派生成的意见）
        if mo_cols and "is_supplement" not in mo_cols:
            conn.execute(text("ALTER TABLE member_opinions ADD COLUMN is_supplement BOOLEAN DEFAULT 0"))
            changes.append("member_opinions.is_supplement")

        # 会议负责人整体移交：当前负责人字段，默认回填为发起人
        m_cols = _columns("meetings") if inspect(engine).has_table("meetings") else set()
        if m_cols and "current_leader_id" not in m_cols:
            conn.execute(text(
                "ALTER TABLE meetings ADD COLUMN current_leader_id INTEGER REFERENCES users(id)"
            ))
            conn.execute(text("UPDATE meetings SET current_leader_id = creator_id "
                              "WHERE current_leader_id IS NULL"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_meetings_current_leader_id "
                              "ON meetings(current_leader_id)"))
            changes.append("meetings.current_leader_id")

        # 会议签收表：被指派的部门/人员首次查看会议即自动签收
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS meeting_signatures ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE, "
            "target_type VARCHAR(10) NOT NULL, "
            "target_id INTEGER NOT NULL, "
            "signer_id INTEGER REFERENCES users(id), "
            "signed_at DATETIME, created_at DATETIME, "
            "CONSTRAINT uq_meeting_signature UNIQUE(meeting_id, target_type, target_id))"
        ))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_meeting_signatures_meeting ON meeting_signatures(meeting_id)"))
        # 历史会议回填签收对象：参会人员 + 参会部门
        conn.execute(text(
            "INSERT OR IGNORE INTO meeting_signatures(meeting_id, target_type, target_id, created_at) "
            "SELECT meeting_id, 'user', user_id, CURRENT_TIMESTAMP FROM meeting_personnel"
        ))
        conn.execute(text(
            "INSERT OR IGNORE INTO meeting_signatures(meeting_id, target_type, target_id, created_at) "
            "SELECT meeting_id, 'dept', department_id, CURRENT_TIMESTAMP FROM meeting_dept_assignments"
        ))
        changes.append("meeting_signatures table")

        role_cols = _columns("roles") if inspect(engine).has_table("roles") else set()
        if role_cols and "is_dept_leader" not in role_cols:
            conn.execute(text("ALTER TABLE roles ADD COLUMN is_dept_leader BOOLEAN DEFAULT 0"))
            # 仅首次升级时给「上报会议」默认标记，之后用户在角色管理中的调整不会被覆盖
            conn.execute(text("UPDATE roles SET is_dept_leader = 1 WHERE code = 'reporter'"))
            changes.append("roles.is_dept_leader")

        if role_cols and "is_meeting_leader" not in role_cols:
            conn.execute(text("ALTER TABLE roles ADD COLUMN is_meeting_leader BOOLEAN DEFAULT 0"))
            # 默认允许「上报会议」角色用户作为参会负责人，可在角色管理中调整
            conn.execute(text("UPDATE roles SET is_meeting_leader = 1 WHERE code = 'reporter'"))
            changes.append("roles.is_meeting_leader")

        # 用户多角色关联表：建表并把原有 role_id 作为每个用户的主角色回填
        conn.execute(text(
            "CREATE TABLE IF NOT EXISTS user_roles ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
            "role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE, "
            "created_at DATETIME, CONSTRAINT uq_user_role UNIQUE(user_id, role_id))"
        ))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_roles_user_id ON user_roles(user_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_roles_role_id ON user_roles(role_id)"))
        if not had_user_roles:
            changes.append("user_roles table")
        if inspect(engine).has_table("users"):
            conn.execute(text(
                "INSERT OR IGNORE INTO user_roles(user_id, role_id, created_at) "
                "SELECT id, role_id, CURRENT_TIMESTAMP FROM users WHERE role_id IS NOT NULL"
            ))
    if changes:
        print("[upgrade] added columns:", ", ".join(changes))
