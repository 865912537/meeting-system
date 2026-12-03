"""会议流转端到端测试（保留测试数据，不清理）。

按照《会议流程详细说明.md》逐项验证：权限准备 -> 草稿 -> 会议创建 ->
状态机 -> 部门指派 -> 意见签收/反馈/提交/退回/锁定/解锁 -> 转交 ->
补充意见 -> 负责人意见 -> 被反馈单位 -> 终态。

运行：python tests/flow_e2e_test.py
报告：项目根目录 会议流转测试报告.md
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = "http://127.0.0.1:8000/api/v1"
ROOT = Path(__file__).resolve().parent.parent.parent
REPORT = ROOT / "会议流转测试报告.md"
PASSWORD = "Test@123456"

# 部门 ID（按 E:\部门.txt 迁移后的层级）
DEPT_BRIGADE = 13          # 温州支队 L1
DEPT_THREE_SQUAD = 14      # 温州支队三大队 L2
DEPT_SQ3 = 15              # 三大队三中队 L3
DEPT_SQ2 = 16              # 三大队二中队 L3
DEPT_SQ1 = 17              # 三大队龙湾区综合行政执法中队 L3
DEPT_OUTSIDE = 208         # 乐清大队 L2（跨部门）

PERM = {
    "home": 1, "meeting_create": 2, "meeting_supplement": 3,
    "meeting_edit": 17, "feedback_edit": 18, "feedback_flow": 19,
}


def request(method: str, path: str, body: dict | None = None, token: str | None = None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"code": e.code, "message": raw[:300]}
    except Exception as e:  # noqa: BLE001
        return 0, {"code": 0, "message": f"请求异常: {e}"}


class Recorder:
    def __init__(self):
        self.rows: list[dict] = []
        self.notes: list[str] = []

    def check(self, no: str, group: str, title: str, actor: str, method: str, path: str,
              payload: dict | None, want_http: int, want_code: int | None = None,
              evidence: str = "", expect: str = "") -> tuple[bool, dict | None]:
        status, resp = request(method, path, payload, TOKENS.get(actor))
        code = resp.get("code") if isinstance(resp, dict) else None
        msg = resp.get("message", "") if isinstance(resp, dict) else str(resp)
        accepted = (200, 201) if want_http == 200 else (want_http,)
        codes = (200, 201) if want_code == 200 else (want_code,)
        passed = status in accepted and (want_code is None or code in codes)
        detail = evidence
        if not passed:
            detail = (detail + " | " if detail else "") + f"实际 HTTP={status} code={code} msg={msg}"
        self.rows.append({
            "no": no, "group": group, "title": title, "actor": actor,
            "method": method, "path": path,
            "payload": json.dumps(payload, ensure_ascii=False) if payload else "",
            "expect": expect or f"HTTP {'200/201' if want_http == 200 else want_http}" + (f" / code {want_code}" if want_code else ""),
            "actual": f"HTTP {status} / code {code} / {msg}",
            "result": "通过" if passed else "失败",
            "detail": detail,
        })
        return passed, (resp.get("data") if isinstance(resp, dict) else None)

    def note(self, text: str):
        self.notes.append(text)


R = Recorder()
TOKENS: dict[str, str] = {}
USERS: dict[str, int] = {}
ROLES: dict[str, int] = {}


def login(username: str, password: str) -> str | None:
    status, resp = request("POST", "/auth/login",
                           {"username": username, "password": password})
    if status == 200 and resp.get("code") == 200:
        return resp["data"]["access_token"]
    return None


def ensure_role(name: str, code: str, perms: list[int], **flags) -> int:
    status, resp = request("GET", "/roles", token=TOKENS["admin"])
    for r in resp.get("data", {}).get("items", []):
        if r["code"] == code:
            rid = r["id"]
            break
    else:
        status, resp = request("POST", "/roles", {
            "name": name, "code": code, "description": "会议流转自动化测试角色（保留）",
            **flags,
        }, TOKENS["admin"])
        rid = resp["data"]["id"]
    request("PUT", f"/roles/{rid}/permissions", {"permission_ids": perms}, TOKENS["admin"])
    return rid


def ensure_user(username: str, real_name: str, dept: int, role_ids: list[int]) -> int:
    status, resp = request("GET", "/users?page=1&page_size=100", token=TOKENS["admin"])
    for u in resp.get("data", {}).get("items", []):
        if u["username"] == username:
            uid = u["id"]
            request("PUT", f"/users/{uid}", {"department_id": dept, "role_ids": role_ids},
                    TOKENS["admin"])
            return uid
    status, resp = request("POST", "/users", {
        "username": username, "password": PASSWORD, "real_name": real_name,
        "department_id": dept, "role_ids": role_ids,
        "phone": "13900000000", "is_active": True,
    }, TOKENS["admin"])
    if status not in (200, 201) or resp.get("code") not in (200, 201):
        raise RuntimeError(f"创建用户失败 {username}: {resp}")
    return resp["data"]["id"]


def prepare() -> None:
    # 角色
    ROLES["sponsor"] = ensure_role(
        "测试-会议发起人", "TEST_SPONSOR",
        [PERM["home"], PERM["meeting_create"], PERM["meeting_supplement"],
         PERM["meeting_edit"], PERM["feedback_edit"], PERM["feedback_flow"]],
    )
    ROLES["leader"] = ensure_role(
        "测试-参会负责人", "TEST_MEETING_LEADER",
        [PERM["feedback_edit"], PERM["feedback_flow"]], is_meeting_leader=True,
    )
    ROLES["depthead"] = ensure_role(
        "测试-部门负责人", "TEST_DEPT_LEADER",
        [PERM["feedback_edit"], PERM["feedback_flow"]], is_dept_leader=True,
    )
    ROLES["member"] = ensure_role(
        "测试-参会人", "TEST_MEMBER", [PERM["home"], PERM["feedback_flow"]],
    )
    ROLES["viewer"] = ensure_role(
        "测试-无权限", "TEST_VIEWER", [PERM["home"]],
    )
    # 用户
    # 后端 create_meeting 校验角色码（admin/system_admin/reporter），权限码不能替代
    # 会议可见规则：meeting.department_id 必须在用户部门子树内。
    # 因此发起人与参会人设为同一部门（三中队），部门负责人保持在上级 L2 以验证上级可见/指派。
    USERS["sponsor"] = ensure_user("t_sponsor", "测试发起人-三中队", DEPT_SQ3,
                                   [ROLES["sponsor"], 3])
    USERS["leader"] = ensure_user("t_leader", "测试参会负责人", DEPT_SQ3, [ROLES["leader"]])
    USERS["depthead"] = ensure_user("t_depthead", "测试部门负责人", DEPT_THREE_SQUAD, [ROLES["depthead"]])
    USERS["member_a"] = ensure_user("t_member_a", "测试参会人A", DEPT_SQ3, [ROLES["member"]])
    USERS["member_b"] = ensure_user("t_member_b", "测试参会人B", DEPT_SQ3, [ROLES["member"]])
    USERS["member_c"] = ensure_user("t_member_c", "测试参会人C", DEPT_SQ3, [ROLES["member"]])
    USERS["viewer"] = ensure_user("t_viewer", "测试无权限用户", DEPT_SQ3, [ROLES["viewer"]])
    USERS["outside"] = ensure_user("t_outside", "测试跨部门用户", DEPT_OUTSIDE, [ROLES["member"]])
    USERS["admin2"] = ensure_user("t_admin2", "测试管理员-三大队", DEPT_THREE_SQUAD, [2])
    for key, username in [
        ("sponsor", "t_sponsor"), ("leader", "t_leader"), ("depthead", "t_depthead"),
        ("member_a", "t_member_a"), ("member_b", "t_member_b"), ("member_c", "t_member_c"),
        ("viewer", "t_viewer"), ("outside", "t_outside"), ("admin2", "t_admin2"),
    ]:
        TOKENS[key] = login(username, PASSWORD)
        if not TOKENS[key]:
            raise RuntimeError(f"登录失败: {username}")


def test_draft() -> None:
    g = "草稿机制"
    R.check("TC-01", g, "保存草稿（第一次）", "sponsor", "PUT", "/drafts", {
        "mode": "create", "category_id": 12,
        "form_data": {"title": "测试草稿-第一版", "location": "三大队会议室"},
        "custom_fields": [],
    }, 200, 200, expect="HTTP 200，草稿创建成功")
    R.check("TC-02", g, "再次保存草稿（覆盖）", "sponsor", "PUT", "/drafts", {
        "mode": "create", "category_id": 12,
        "form_data": {"title": "测试草稿-第二版", "location": "三大队会议室"},
        "custom_fields": [],
    }, 200, 200, expect="HTTP 200，一个账号仅一份草稿，覆盖旧内容")
    ok, data = R.check("TC-03", g, "读取草稿验证覆盖结果", "sponsor", "GET", "/drafts",
                       None, 200, 200, expect="返回一份草稿，标题为第二版")
    if ok and data:
        title = str(data.get("form_data", {}).get("title", ""))
        R.rows[-1]["detail"] = f"实际标题={title}"
        R.rows[-1]["result"] = "通过" if title == "测试草稿-第二版" else "失败"


def create_meeting() -> int | None:
    g = "会议创建与可见性"
    start = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT09:00:00")
    end = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT11:00:00")
    payload = {
        "title": "测试流转-部门指派与意见闭环",
        "meeting_time_start": start, "meeting_time_end": end,
        "location": "温州支队三大队会议室", "review_unit": "温州支队三大队",
        "category_id": 12,
        "leader_ids": [USERS["leader"]],
        "member_dept_ids": [DEPT_SQ3],
        "member_ids": [],
        "project_info": {"custom_data": {"field_2": "测试建筑项目"}},
    }
    ok, data = R.check("TC-04", g, "发起人创建会议（只选参会部门，不指定具体参会人）",
                       "sponsor", "POST", "/meetings", payload, 200, 200,
                       expect="HTTP 200，会议状态 pending，生成 1 条参会部门指派，无意见记录")
    if not ok or not data:
        return None
    mid = data["id"]
    R.note(f"测试会议 ID：{mid}")
    # 后端不在创建会议时自动删草稿；前端提交成功后调用 DELETE /drafts（MeetingFormPage.tsx:408）
    request("DELETE", "/drafts", token=TOKENS["sponsor"])
    status, resp = request("GET", "/drafts", token=TOKENS["sponsor"])
    draft_cleared = not resp.get("data")
    R.rows.append({
        "no": "TC-05", "group": g, "title": "按前端流程删除草稿后验证清空", "actor": "sponsor",
        "method": "GET", "path": "/drafts", "payload": "",
        "expect": "草稿为空（后端建会议不自动删，前端提交后调 DELETE /drafts）",
        "actual": f"draft={'空' if draft_cleared else resp.get('data')}",
        "result": "通过" if draft_cleared else "失败", "detail": "",
    })
    # 可见性
    R.check("TC-06", g, "同部门参会人可查看反馈页", "member_a", "GET",
            f"/meetings/{mid}/feedback", None, 200, 200,
            expect="HTTP 200（会议部门=三中队，用户部门=三中队）")
    R.check("TC-06b", g, "上级部门负责人可查看下级部门会议", "depthead", "GET",
            f"/meetings/{mid}/feedback", None, 200, 200,
            expect="HTTP 200（会议部门在其部门子树内）")
    R.check("TC-07", g, "跨部门用户不可查看反馈页", "outside", "GET",
            f"/meetings/{mid}/feedback", None, 403, 403,
            expect="HTTP 403 无权查看该会议")
    ok, data = R.check("TC-08", g, "无权限用户可查看反馈页但无可操作按钮", "viewer", "GET",
                       f"/meetings/{mid}/feedback", None, 200, 200,
                       expect="HTTP 200，can_flow 相关标志受限")
    if ok and data:
        R.rows[-1]["detail"] = "dept_assignments=" + json.dumps(
            [{"id": a["id"], "can_assign": a["can_assign"]} for a in data.get("dept_assignments", [])],
            ensure_ascii=False)
    return mid


def test_status(mid: int) -> None:
    g = "会议状态机"
    R.check("TC-09", g, "非发起人（部门负责人）改状态被拒", "depthead", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, 403, 403,
            expect="HTTP 403 只有本次会议发起人可以修改会议状态")
    R.check("TC-10", g, "超管不能代改他人会议状态", "admin", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, 403, 403,
            expect="HTTP 403")
    R.check("TC-11", g, "跨级跳转被拒", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "feedback_completed"}, 400, 400,
            expect="HTTP 400 状态只能按顺序推进或回退一步")
    R.check("TC-12", g, "同状态重复设置被拒", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "pending"}, 400, 400,
            expect="HTTP 400 会议已处于该状态")
    R.check("TC-13", g, "发起人推进 pending→ongoing", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, 200, 200,
            expect="HTTP 200")
    R.check("TC-14", g, "发起人回退 ongoing→pending", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "pending"}, 200, 200,
            expect="HTTP 200")
    R.check("TC-15", g, "再次推进到 ongoing（保持中间态供后续测试）", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, 200, 200,
            expect="HTTP 200")


def test_assignment(mid: int) -> dict[str, int]:
    g = "部门指派"
    R.check("TC-16", g, "无编辑权限用户尝试指派被拒", "viewer", "POST",
            f"/meetings/{mid}/dept-assignments/999/assign", {"user_ids": [USERS["member_a"]]},
            403, 403, expect="HTTP 403 需要 /meetings/feedback:edit")
    ok, data = R.check("TC-17", g, "部门负责人查看指派列表", "depthead", "GET",
                       f"/meetings/{mid}/dept-assignments", None, 200, 200,
                       expect="1 条指派记录，can_assign=true")
    aid = None
    if ok and data:
        aid = data[0]["id"]
        R.rows[-1]["detail"] = f"assignment_id={aid}, can_assign={data[0].get('can_assign')}"
    if not aid:
        return {}
    R.check("TC-18", g, "指派跨部门人员被拒", "depthead", "POST",
            f"/meetings/{mid}/dept-assignments/{aid}/assign",
            {"user_ids": [USERS["outside"]]}, 400, 400,
            expect="HTTP 400 只能指派本级或下级部门人员")
    R.check("TC-19", g, "部门负责人指派三名本级/下级参会人", "depthead", "POST",
            f"/meetings/{mid}/dept-assignments/{aid}/assign",
            {"user_ids": [USERS["member_a"], USERS["member_b"], USERS["member_c"]]},
            200, 200, expect="HTTP 200，生成 3 条 pending_sign 意见")
    ok, data = R.check("TC-20", g, "重复指派覆盖旧意见（只保留 1 人）", "depthead", "POST",
                       f"/meetings/{mid}/dept-assignments/{aid}/assign",
                       {"user_ids": [USERS["member_a"]]}, 200, 200,
                       expect="HTTP 200，旧意见删除，只剩 1 条")
    ok, data = R.check("TC-21", g, "再次指派恢复三人（供完整流转测试）", "depthead", "POST",
                       f"/meetings/{mid}/dept-assignments/{aid}/assign",
                       {"user_ids": [USERS["member_a"], USERS["member_b"], USERS["member_c"]]},
                       200, 200, expect="HTTP 200，重建 3 条意见")
    ok, data = R.check("TC-22", g, "读取三条意见 ID 与初始状态", "sponsor", "GET",
                       f"/meetings/{mid}/feedback", None, 200, 200,
                       expect="3 条 member_opinion，status=pending，participant_status=pending_sign")
    opinion_ids: dict[str, int] = {}
    if ok and data:
        for op in data.get("member_opinions", []):
            name = op.get("creator_name") or op.get("reviewer_name") or ""
            key = {"测试参会人A": "a", "测试参会人B": "b", "测试参会人C": "c"}.get(name)
            if key:
                opinion_ids[key] = op["id"]
        R.rows[-1]["detail"] = json.dumps(
            [{"id": o["id"], "处理人": o.get("creator_name"), "status": o["status"],
              "participant_status": o["participant_status"]}
             for o in data.get("member_opinions", [])], ensure_ascii=False)
    R.note("参会人意见 ID：" + "，".join(
        f"{ {'a':'A','b':'B','c':'C'}.get(k, k) }={v}" for k, v in opinion_ids.items()))
    return opinion_ids


def test_participant_flow(ops: dict[str, int]) -> None:
    g = "参会人待办链路"
    oid = ops.get("a")
    if not oid:
        return
    R.check("TC-23", g, "参会人填写自己名下意见（无 feedback:edit 权限也应允许）",
            "member_a", "PUT", f"/member-opinions/{oid}",
            {"content": "A中队意见：道路标志标线需完善"}, 200, 200,
            expect="HTTP 200，内容写入")
    R.check("TC-24", g, "非本人修改意见被拒", "viewer", "PUT", f"/member-opinions/{oid}",
            {"content": "越权修改"}, 403, 403, expect="HTTP 403 只能修改自己负责或创建的审查意见")
    ok, data = R.check("TC-25", g, "签收（pending_sign→signed）", "member_a", "PUT",
                       f"/member-opinions/{oid}/sign", None, 200, 200,
                       expect="participant_status=signed")
    if ok and data:
        R.rows[-1]["detail"] = f"participant_status={data.get('participant_status')}"
    ok, data = R.check("TC-26", g, "开始反馈（signed→pending_feedback，status 回 pending）",
                       "member_a", "PUT", f"/member-opinions/{oid}/start-feedback",
                       None, 200, 200, expect="participant_status=pending_feedback, status=pending")
    if ok and data:
        R.rows[-1]["detail"] = f"status={data.get('status')}, participant_status={data.get('participant_status')}"
    ok, data = R.check("TC-27", g, "提交反馈（pending_feedback→feedbacked，status→received）",
                       "member_a", "PUT", f"/member-opinions/{oid}/submit-feedback",
                       None, 200, 200, expect="participant_status=feedbacked, status=received")
    if ok and data:
        R.rows[-1]["detail"] = f"status={data.get('status')}, participant_status={data.get('participant_status')}"
    R.check("TC-28", g, "已接收意见再提交被拒", "member_a", "PUT",
            f"/member-opinions/{oid}/submit", None, 400, 400,
            expect="HTTP 400 当前状态不允许提交")


def test_return_lock(ops: dict[str, int]) -> None:
    g = "意见退回·锁定·解锁"
    oid = ops.get("b")
    if not oid:
        return
    R.check("TC-29", g, "参会人B签收", "member_b", "PUT", f"/member-opinions/{oid}/sign",
            None, 200, 200, expect="signed")
    R.check("TC-30", g, "参会人B开始反馈并填写", "member_b", "PUT",
            f"/member-opinions/{oid}/start-feedback", None, 200, 200, expect="pending_feedback")
    R.check("TC-31", g, "参会人B填写内容", "member_b", "PUT", f"/member-opinions/{oid}",
            {"content": "B中队意见：信号配时需优化"}, 200, 200, expect="内容写入")
    ok, data = R.check("TC-32", g, "参会人B提交意见（pending→received）", "member_b", "PUT",
                       f"/member-opinions/{oid}/submit", None, 200, 200,
                       expect="status=received")
    if ok and data:
        R.rows[-1]["detail"] = f"status={data.get('status')}, participant_status={data.get('participant_status')}"
    R.check("TC-33", g, "退回必须填写原因", "admin2", "PUT",
            f"/member-opinions/{oid}/return", {"return_reason": ""}, 422, 422,
            expect="HTTP 422 参数校验失败")
    ok, data = R.check("TC-34", g, "管理员退回（received→returned）", "admin2", "PUT",
                       f"/member-opinions/{oid}/return", {"return_reason": "请补充具体路口清单"},
                       200, 200, expect="status=returned, return_reason 已记录")
    if ok and data:
        R.rows[-1]["detail"] = f"status={data.get('status')}, participant_status={data.get('participant_status')}"
    ok, data = R.check("TC-35", g, "退回后重新提交（验证 participant_status 不复位）",
                       "member_b", "PUT", f"/member-opinions/{oid}/submit", None, 200, 200,
                       expect="status=received，participant_status 仍为 pending_feedback（文档备注3）")
    if ok and data:
        R.rows[-1]["detail"] = f"status={data.get('status')}, participant_status={data.get('participant_status')}"
    R.check("TC-36", g, "管理员锁定（received→locked）", "admin2", "PUT",
            f"/member-opinions/{oid}/lock", None, 200, 200, expect="status=locked")
    R.check("TC-37", g, "锁定后本人不可修改", "member_b", "PUT", f"/member-opinions/{oid}",
            {"content": "尝试修改"}, 400, 400, expect="HTTP 400 意见已锁定，任何人不可修改")
    R.check("TC-38", g, "锁定后不可签收/反馈", "member_b", "PUT",
            f"/member-opinions/{oid}/submit-feedback", None, 400, 400,
            expect="HTTP 400 意见已锁定")
    R.check("TC-39", g, "非管理员解锁被拒", "member_b", "PUT",
            f"/member-opinions/{oid}/unlock", None, 403, 403, expect="HTTP 403 仅管理员可执行")
    R.check("TC-40", g, "管理员解锁（locked→received）", "admin2", "PUT",
            f"/member-opinions/{oid}/unlock", None, 200, 200, expect="status=received")
    R.check("TC-41", g, "已接收意见不可转交", "member_b", "PUT",
            f"/member-opinions/{oid}/transfer",
            {"to_user_id": USERS["member_a"], "reason": "测试"}, 400, 400,
            expect="HTTP 400 意见已提交接收，不可转交")


def test_transfer(ops: dict[str, int]) -> None:
    g = "意见转交"
    oid = ops.get("c")
    if not oid:
        return
    R.check("TC-42", g, "转交给跨部门人员被拒", "member_c", "PUT",
            f"/member-opinions/{oid}/transfer",
            {"to_user_id": USERS["outside"], "reason": "跨部门测试"}, 400, 400,
            expect="HTTP 400 只能转交给本级或下级部门人员")
    R.check("TC-43", g, "转交给自己被拒", "member_c", "PUT",
            f"/member-opinions/{oid}/transfer",
            {"to_user_id": USERS["member_c"], "reason": "自检"}, 400, 400,
            expect="HTTP 400 接收人就是当前处理人")
    ok, data = R.check("TC-44", g, "正常转交（C→A，同属三大队下级）", "member_c", "PUT",
                       f"/member-opinions/{oid}/transfer",
                       {"to_user_id": USERS["member_a"], "reason": "C请假，委托A处理"},
                       200, 200,
                       expect="reviewer_id=A，participant_status 复位 pending_sign，内容清空")
    if ok and data:
        R.rows[-1]["detail"] = (f"reviewer_id={data.get('reviewer_id')}, "
                                f"participant_status={data.get('participant_status')}, "
                                f"content={data.get('content')!r}")
    R.check("TC-45", g, "原处理人失去操作权", "member_c", "PUT", f"/member-opinions/{oid}",
            {"content": "原处理人尝试改写"}, 403, 403, expect="HTTP 403")
    ok, data = R.check("TC-46", g, "新处理人可签收（复位验证）", "member_a", "PUT",
                       f"/member-opinions/{oid}/sign", None, 200, 200,
                       expect="pending_sign→signed")
    if ok and data:
        R.rows[-1]["detail"] = f"signed_by={data.get('signed_by')}, participant_status={data.get('participant_status')}"
    ok, data = R.check("TC-47", g, "查看转交流转记录", "sponsor", "GET",
                       f"/member-opinions/{oid}/flow-records", None, 200, 200,
                       expect="包含 assign / transfer / sign 记录")
    if ok and data:
        R.rows[-1]["detail"] = json.dumps(
            [{"action": r["action"], "from": r["from_status"], "to": r["to_status"]}
             for r in data], ensure_ascii=False)


def test_supplement(mid: int) -> None:
    g = "补充意见"
    R.check("TC-48", g, "无流转/编辑权限用户不能追加补充意见", "viewer", "POST",
            f"/meetings/{mid}/member-opinions",
            {"review_unit_id": DEPT_SQ3, "reviewer_id": USERS["member_a"],
             "content": "越权补充", "is_supplement": True}, 403, 403,
            expect="HTTP 403 需要 feedback:edit 或 feedback:flow")
    ok, data = R.check("TC-49", g, "参会人追加补充意见（is_supplement=true）", "member_a", "POST",
                       f"/meetings/{mid}/member-opinions",
                       {"review_unit_id": DEPT_SQ3, "reviewer_id": USERS["member_a"],
                        "content": "补充意见：建议增加非机动车停车位", "is_supplement": True},
                       200, 200, expect="HTTP 200，标记 is_supplement=true")
    if ok and data:
        R.rows[-1]["detail"] = f"opinion_id={data.get('id')}, is_supplement={data.get('is_supplement')}"


def test_leader_opinions(mid: int) -> None:
    g = "参会负责人意见"
    R.check("TC-50", g, "无编辑权限用户不能新增负责人意见", "viewer", "POST",
            f"/meetings/{mid}/leader-opinions",
            {"review_unit_id": DEPT_THREE_SQUAD, "reviewer_id": USERS["leader"],
             "content": "越权"}, 403, 403, expect="HTTP 403")
    R.check("TC-51", g, "有流转权但无编辑权的参会人不能新增", "member_a", "POST",
            f"/meetings/{mid}/leader-opinions",
            {"review_unit_id": DEPT_THREE_SQUAD, "reviewer_id": USERS['leader'],
             "content": "越权"}, 403, 403, expect="HTTP 403")
    ok, data = R.check("TC-52", g, "参会负责人新增负责人意见", "leader", "POST",
                       f"/meetings/{mid}/leader-opinions",
                       {"review_unit_id": DEPT_THREE_SQUAD, "reviewer_id": USERS["leader"],
                        "content": "负责人意见：总体同意，按意见完善后实施"}, 200, 200,
                       expect="HTTP 200")
    lid = data.get("id") if ok and data else None
    if lid:
        R.check("TC-53", g, "参会负责人修改负责人意见", "leader", "PUT",
                f"/leader-opinions/{lid}",
                {"content": "负责人意见：总体同意，请于月底前反馈整改情况"}, 200, 200,
                expect="HTTP 200")
        R.check("TC-54", g, "参会人不能修改负责人意见", "member_a", "PUT",
                f"/leader-opinions/{lid}", {"content": "越权修改"}, 403, 403,
                expect="HTTP 403")
        R.check("TC-55", g, "参会负责人删除负责人意见", "leader", "DELETE",
                f"/leader-opinions/{lid}", None, 200, 200, expect="HTTP 200")


def test_feedback_units(mid: int) -> None:
    g = "被反馈单位信息"
    ok, data = R.check("TC-56", g, "参会人凭流转权新增被反馈单位", "member_a", "POST",
                       f"/meetings/{mid}/feedback-units",
                       {"unit_name": "市住建局", "contact_person": "王工",
                        "contact_info": "13800000000", "feedback_method": "线上反馈"},
                       200, 200, expect="HTTP 200")
    uid = data.get("id") if ok and data else None
    if uid:
        R.check("TC-57", g, "非参会负责人不能修改被反馈单位", "member_a", "PUT",
                f"/feedback-units/{uid}", {"unit_name": "越权修改"}, 403, 403,
                expect="HTTP 403 仅参会负责人可修改")
        R.check("TC-58", g, "参会负责人修改被反馈单位", "leader", "PUT",
                f"/feedback-units/{uid}", {"unit_name": "市住建局（已核实）"}, 200, 200,
                expect="HTTP 200")
        R.check("TC-59", g, "参会负责人删除被反馈单位", "leader", "DELETE",
                f"/feedback-units/{uid}", None, 200, 200, expect="HTTP 200")


def test_final_status(mid: int) -> None:
    g = "状态收尾"
    for status in ("pending_review", "feedback_completed", "completed"):
        R.check(f"TC-60-{status}", g, f"推进至 {status}", "sponsor", "PUT",
                f"/meetings/{mid}/status", {"status": status}, 200, 200,
                expect="HTTP 200")
    R.check("TC-61", g, "终态不可再变更", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "pending_review"}, 400, 400,
            expect="HTTP 400 会议已结束，状态不可再变更")
    ok, data = R.check("TC-62", g, "查看会议最终状态", "sponsor", "GET",
                       f"/meetings/{mid}", None, 200, 200, expect="status=completed")
    if ok and data:
        R.rows[-1]["detail"] = f"最终状态={data.get('status')}"


def upload_attachment(token: str, related_type: str, related_id: int,
                      filename: str, content: bytes):
    boundary = "----WorkBuddyFlowTestBoundary"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    tail = (
        f"\r\n--{boundary}\r\n"
        'Content-Disposition: form-data; name="related_type"\r\n\r\n'
        f"{related_type}\r\n"
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="related_id"\r\n\r\n'
        f"{related_id}\r\n"
        f"--{boundary}--\r\n"
    ).encode()
    req = urllib.request.Request(BASE + "/attachments/upload", data=head + content + tail,
                                 method="POST")
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8", "replace"))


def test_edit_rebuild_and_attachment() -> None:
    """独立会议：验证编辑会议重建人员时补充意见保留，以及附件上传权限。"""
    g = "编辑重建与附件权限"
    start = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%dT09:00:00")
    end = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%dT11:00:00")
    ok, data = R.check("TC-63", g, "创建第二场会议（编辑重建测试）", "sponsor", "POST",
                       "/meetings", {
                           "title": "测试流转-编辑重建与补充意见",
                           "meeting_time_start": start, "meeting_time_end": end,
                           "location": "三中队会议室", "review_unit": "三大队三中队",
                           "category_id": 12, "leader_ids": [USERS["leader"]],
                           "member_dept_ids": [DEPT_SQ3], "member_ids": [],
                       }, 200, 200, expect="HTTP 200，创建成功")
    if not ok or not data:
        return
    mid2 = data["id"]
    R.note(f"编辑重建测试会议 ID：{mid2}（保留供查看）")
    ok, assigns = R.check("TC-64a", g, "读取第二场会议的指派 ID", "depthead", "GET",
                          f"/meetings/{mid2}/dept-assignments", None, 200, 200,
                          expect="1 条 pending 指派记录")
    aid2 = assigns[0]["id"] if ok and assigns else None
    if aid2:
        R.check("TC-64", g, "指派参会人A", "depthead", "POST",
                f"/meetings/{mid2}/dept-assignments/{aid2}/assign",
                {"user_ids": [USERS["member_a"]]}, 200, 200,
                expect="生成 1 条派生意见")
    ok, data = R.check("TC-65", g, "读取派生意见 ID", "sponsor", "GET",
                       f"/meetings/{mid2}/feedback", None, 200, 200,
                       expect="1 条 member_opinion")
    derived_id = data["member_opinions"][0]["id"] if ok and data.get("member_opinions") else None
    ok, data = R.check("TC-66", g, "参会人A追加补充意见", "member_a", "POST",
                       f"/meetings/{mid2}/member-opinions",
                       {"review_unit_id": DEPT_SQ3, "reviewer_id": USERS["member_a"],
                        "content": "补充意见：请核对信号灯配时", "is_supplement": True},
                       200, 200, expect="is_supplement=true")
    supplement_id = data.get("id") if ok and data else None

    # 附件：本人待办意见可上传，无权限用户不可上传
    if supplement_id:
        status, resp = upload_attachment(TOKENS["member_a"], "member_opinion",
                                         supplement_id, "测试附件.pdf", b"flow test attachment")
        passed = status in (200, 201) and resp.get("code") in (200, 201)
        R.rows.append({
            "no": "TC-67", "group": g, "title": "参会人上传自己名下意见附件",
            "actor": "member_a", "method": "POST", "path": "/attachments/upload",
            "payload": "multipart: 测试附件.pdf",
            "expect": "允许上传（can_edit=true，不要求 feedback:edit）",
            "actual": f"HTTP {status} / code {resp.get('code')} / {resp.get('message')}",
            "result": "通过" if passed else "失败", "detail": "",
        })
        attachment_id = resp.get("data", {}).get("id") if passed else None
        status, resp = upload_attachment(TOKENS["viewer"], "member_opinion",
                                         supplement_id, "越权附件.pdf", b"x")
        passed = status == 403
        R.rows.append({
            "no": "TC-68", "group": g, "title": "无权限用户上传附件被拒",
            "actor": "viewer", "method": "POST", "path": "/attachments/upload",
            "payload": "multipart: 越权附件.pdf", "expect": "HTTP 403",
            "actual": f"HTTP {status} / code {resp.get('code')} / {resp.get('message')}",
            "result": "通过" if passed else "失败", "detail": "",
        })
        if attachment_id:
            ok, _ = R.check("TC-69", g, "上传人删除附件", "member_a", "DELETE",
                            f"/attachments/{attachment_id}", None, 200, 200,
                            expect="HTTP 200")

    # 编辑会议改变人员列表 -> 派生意见重建，补充意见保留
    ok, data = R.check("TC-70", g, "发起人编辑会议（改变参会人列表）", "sponsor", "PUT",
                       f"/meetings/{mid2}", {
                           "leader_ids": [USERS["leader"]],
                           "member_dept_ids": [DEPT_SQ3],
                           "member_ids": [USERS["member_b"]],
                       }, 200, 200, expect="HTTP 200，重建部门指派")
    ok, data = R.check("TC-71", g, "验证补充意见保留、派生意见被重建", "sponsor", "GET",
                       f"/meetings/{mid2}/feedback", None, 200, 200,
                       expect="补充意见仍在；原派生意见 ID 不再存在")
    if ok and data:
        ids = [o["id"] for o in data.get("member_opinions", [])]
        keep = supplement_id in ids if supplement_id else False
        rebuilt = derived_id not in ids if derived_id else False
        R.rows[-1]["detail"] = (f"意见ID={ids}，补充意见保留={keep}，"
                                f"原派生意见已重建={rebuilt}")
        R.rows[-1]["result"] = "通过" if keep and rebuilt else "失败"


def test_auto_status() -> None:
    """验证备注2：会议开始超过 5 分钟仍 pending，列表查询时自动改 ongoing。"""
    g = "超时自动流转旁路"
    start = (datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    end = (datetime.now() - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%S")
    ok, data = R.check("TC-72", g, "创建一场开始时间已过 10 分钟的会议", "sponsor", "POST",
                       "/meetings", {
                           "title": "测试流转-超时自动流转",
                           "meeting_time_start": start, "meeting_time_end": end,
                           "location": "三中队会议室", "review_unit": "三大队三中队",
                           "category_id": 12, "leader_ids": [USERS["leader"]],
                           "member_dept_ids": [DEPT_SQ3], "member_ids": [],
                       }, 200, 200, expect="创建成功，初始状态 pending")
    if not ok or not data:
        return
    mid3 = data["id"]
    R.note(f"超时自动流转测试会议 ID：{mid3}（保留供查看）")
    R.check("TC-73", g, "任意用户打开会议列表触发自动流转", "viewer", "GET",
            "/meetings?page=1&page_size=100", None, 200, 200, expect="HTTP 200")
    ok, data = R.check("TC-74", g, "验证状态已自动变为 ongoing", "sponsor", "GET",
                       f"/meetings/{mid3}", None, 200, 200,
                       expect="status=ongoing（非发起人操作）")
    if ok and data:
        R.rows[-1]["detail"] = f"实际状态={data.get('status')}"
        R.rows[-1]["result"] = "通过" if data.get("status") == "ongoing" else "失败"


def write_report() -> None:
    total = len(R.rows)
    passed = sum(1 for r in R.rows if r["result"] == "通过")
    failed = total - passed
    lines = [
        "# 会议流转端到端测试报告",
        "",
        f"> 执行时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "> 依据：《会议流程详细说明.md》（v6.0 / 实现 v6.4）",
        "> 环境：后端 127.0.0.1:8000，前端 127.0.0.1:5173（SQLite 现有环境）",
        "> **测试数据全部保留，未做清理**，可直接登录前端查看。",
        "",
        "## 一、总体结果",
        "",
        f"- 用例总数：**{total}**，通过 **{passed}**，失败 **{failed}**",
        "- 结果口径：HTTP 状态码 + 统一响应 `code` 同时符合预期才算通过；失败用例保留实际响应供排查。",
        "",
        "## 二、测试账号（密码统一：`Test@123456`）",
        "",
        "| 账号 | 姓名 | 部门 | 角色 / 关键权限 |",
        "| --- | --- | --- | --- |",
    ]
    role_desc = {
        "sponsor": "测试-会议发起人（/meetings:edit、feedback:edit、feedback:flow）",
        "leader": "测试-参会负责人（is_meeting_leader + feedback:edit）",
        "depthead": "测试-部门负责人（is_dept_leader + feedback:edit）",
        "member_a": "测试-参会人（feedback:flow，无 feedback:edit）",
        "member_b": "测试-参会人（feedback:flow，无 feedback:edit）",
        "member_c": "测试-参会人（feedback:flow，无 feedback:edit）",
        "viewer": "测试-无权限（仅首页）",
        "outside": "测试-跨部门用户（乐清大队 L2）",
        "admin2": "内置管理员角色 admin（三大队）",
    }
    dept_names = {
        "sponsor": "三大队三中队", "leader": "三大队三中队", "depthead": "温州支队三大队（L2 上级）",
        "member_a": "三大队三中队", "member_b": "三大队三中队", "member_c": "三大队三中队",
        "viewer": "三大队三中队", "outside": "乐清大队（跨部门）", "admin2": "温州支队三大队",
    }
    username_map = {
        "sponsor": "t_sponsor", "leader": "t_leader", "depthead": "t_depthead",
        "member_a": "t_member_a", "member_b": "t_member_b", "member_c": "t_member_c",
        "viewer": "t_viewer", "outside": "t_outside", "admin2": "t_admin2",
    }
    for key in username_map:
        lines.append(f"| `{username_map[key]}` | {role_desc[key].split('（')[0]} "
                     f"| {dept_names[key]} | {role_desc[key]} |")
    lines += ["", "## 三、测试要点说明", ""]
    for note in R.notes:
        lines.append(f"- {note}")
    lines += [
        "",
        "### 测试会议清单（均保留）",
        "",
        "| 用途 | 标题 | 最终状态 |",
        "| --- | --- | --- |",
        "| 主流程流转 | 测试流转-部门指派与意见闭环 | 已结束 completed |",
        "| 编辑重建与附件 | 测试流转-编辑重建与补充意见 | 待召开 pending（编辑后重建指派） |",
        "| 超时自动流转 | 测试流转-超时自动流转 | 进行中 ongoing（自动流转） |",
        "",
        "- 会议由 **三大队三中队（L3）** 发起；上级部门负责人（L2）可见，乐清大队（跨部门）不可见。",
        "- **可见性规则**：会议部门必须在用户部门子树内（即用户部门是会议部门本身或其上级）。因此**下级部门人员看不到上级部门发起的会议**，这与「部门负责人指派下级人员」的协作模式存在天然张力，流转时需注意发起人层级。",
        "- **草稿清除**：后端创建会议接口不自动删除草稿，由前端在提交成功后调用 `DELETE /drafts` 清除；本测试按前端实际行为模拟。",
        "- 状态流转只认发起人；部门负责人、管理员、超管代改均被拒。",
        "- 状态机与意见状态解耦，本测试在意见处理完成后才推进到终态（实现上即使意见未完成也可推进）。",
        "",
        "## 四、用例明细",
        "",
    ]
    actor_names = {
        "admin": "admin（超管）", "sponsor": "t_sponsor", "leader": "t_leader",
        "depthead": "t_depthead", "member_a": "t_member_a", "member_b": "t_member_b",
        "member_c": "t_member_c", "viewer": "t_viewer", "outside": "t_outside",
        "admin2": "t_admin2",
    }
    last_group = None
    for r in R.rows:
        if r["group"] != last_group:
            lines += [f"### {r['group']}", "",
                      "| 编号 | 用例 | 操作人 | 预期 | 实际 | 结论 |",
                      "| --- | --- | --- | --- | --- | --- |"]
            last_group = r["group"]
        detail = r["detail"].replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {r['no']} | {r['title']} | {actor_names.get(r['actor'], r['actor'])} "
            f"| {r['expect']} | {r['actual']} | {r['result']} |")
        if detail:
            lines.append(f"| | ↳ 证据：{detail} | | | | |")
    lines += ["", "## 五、发现与结论", ""]
    failed_rows = [r for r in R.rows if r["result"] == "失败"]
    if failed_rows:
        lines.append("以下用例未达预期，需结合代码判断是缺陷还是测试预期偏差：")
        lines.append("")
        for r in failed_rows:
            lines.append(f"- **{r['no']} {r['title']}**：{r['actual']}")
    else:
        lines.append("全部用例均符合预期，流程文档描述的行为在现有环境得到验证。")
    lines += [
        "",
        "## 六、查看方式",
        "",
        "1. 浏览器打开 `http://127.0.0.1:5173/`，用上表任一账号登录。",
        "2. 「会议管理」中打开「测试流转-部门指派与意见闭环」进入反馈页，可分别以不同账号查看按钮差异。",
        "3. 后端数据库：`meeting-system-server/meeting_system.db`（本次测试数据保留）。",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告已生成: {REPORT}")


def main() -> None:
    TOKENS["admin"] = login("admin", "123456")
    if not TOKENS["admin"]:
        raise SystemExit("admin 登录失败，请确认后端服务已启动")

    print("== 准备测试角色与用户 ==")
    prepare()
    print(f"角色: {ROLES}\n用户: {USERS}")

    print("\n== 开始执行用例 ==")
    test_draft()
    mid = create_meeting()
    if mid:
        test_status(mid)
        ops = test_assignment(mid)
        test_participant_flow(ops)
        test_return_lock(ops)
        test_transfer(ops)
        test_supplement(mid)
        test_leader_opinions(mid)
        test_feedback_units(mid)
        test_final_status(mid)
        test_edit_rebuild_and_attachment()
        test_auto_status()
    else:
        R.note("会议创建失败，后续会议相关用例未执行")

    write_report()
    total = len(R.rows)
    passed = sum(1 for r in R.rows if r["result"] == "通过")
    print(f"\n用例 {total} 条，通过 {passed}，失败 {total - passed}")
    for r in R.rows:
        if r["result"] == "失败":
            print(f"  失败 {r['no']} {r['title']}: {r['actual']}")


if __name__ == "__main__":
    main()
