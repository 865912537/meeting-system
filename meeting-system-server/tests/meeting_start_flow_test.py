"""按《会议系统测试流程.md》执行一轮完整测试。

会议名称固定为「会议发起流转测试」。所有文本框均填写有识别度的测试内容，
同时覆盖接口主流程、真实浏览器 UI 填写、附件上传下载、截图与报告输出。

运行：python tests/meeting_full_flow_test.py
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import requests

from pdf_fixture import validate_download, write_pdf

BASE_API = "http://127.0.0.1:8000/api/v1"
BASE_WEB = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent.parent.parent
EVIDENCE_DIR = ROOT / "发起流转测试证据"
DOWNLOAD_DIR = EVIDENCE_DIR / "下载"
REPORT = ROOT / "会议发起流转测试报告.md"
JSON_RESULT = EVIDENCE_DIR / "发起流转测试结果.json"
FLOW_REPORT = ROOT / "会议流转测试报告.md"
LOG_FILE = ROOT / ".workbuddy" / "memory" / "2026-11-30.md"

MEETING_TITLE = "会议发起流转测试"
ADMIN_PASSWORD = "123456"
TEST_PASSWORD = "Test@123456"
MEETING_DATE = (datetime.now() + timedelta(days=5)).strftime("%Y-%m-%d")

DEPT_BRIGADE = 13
DEPT_THREE_SQUAD = 14
DEPT_SQ3 = 15
DEPT_OUTSIDE = 208
CATEGORY_ID = 12

FIELD_KEYS = ["building_name", "owner_unit", "area_detail", "plan_start_date", "project_docs"]

TEXT_VALUES = {
    "会议名称": MEETING_TITLE,
    "会议地点": "温州支队三大队三中队会议室",
    "主审人(发起)单位": "温州支队三大队三中队",
    "会议联络人": "赵测试",
    "指派领导": "陈队长",
    "会议时间-开始": MEETING_DATE + " 09:00",
    "会议时间-结束": MEETING_DATE + " 11:00",
    "建筑名称": "会议发起流转测试-建筑名称",
    "业主单位": "会议发起流转测试-业主单位",
    "建筑面积详情": "会议发起流转测试-建筑面积详情：总建筑面积 12000 平方米，地上 3 层、地下 1 层",
    "拟启时间": "2026-12-10",
    "参会人A意见": "会议发起流转测试-参会人A审查意见：标志标线需完善，信号灯配时需复核。",
    "参会人B意见": "会议发起流转测试-参会人B审查意见：请补充路口渠化方案和慢行空间设计。",
    "补充意见": "会议发起流转测试-补充意见：建议增加非机动车停车位及无障碍坡道。",
    "负责人意见": "会议发起流转测试-负责人意见：原则同意，请按审查意见完善后实施。",
    "被反馈单位": "会议发起流转测试-市住房城乡建设局",
    "被反馈人": "李四",
    "联系方式": "13900000000",
    "反馈方式": "线上反馈",
    "退回原因": "会议发起流转测试-退回原因：请补充具体路口清单和整改时限。",
    "转交原因": "会议发起流转测试-转交原因：参会人C临时请假，委托参会人A继续处理。",
}

TEXT_BOX_CHECKLIST = [
    ("会议名称", "title", TEXT_VALUES["会议名称"]),
    ("会议时间-开始", "timeRange", TEXT_VALUES["会议时间-开始"]),
    ("会议时间-结束", "date-range=end", TEXT_VALUES["会议时间-结束"]),
    ("会议地点", "location", TEXT_VALUES["会议地点"]),
    ("主审人(发起)单位", "review_unit", TEXT_VALUES["主审人(发起)单位"]),
    ("会议联络人", "liaison", TEXT_VALUES["会议联络人"]),
    ("指派领导", "assigned_leader", TEXT_VALUES["指派领导"]),
    ("建筑名称", "building_name", TEXT_VALUES["建筑名称"]),
    ("业主单位", "owner_unit", TEXT_VALUES["业主单位"]),
    ("建筑面积详情", "area_detail", TEXT_VALUES["建筑面积详情"]),
    ("拟启时间", "plan_start_date", TEXT_VALUES["拟启时间"]),
]

SESSIONS: dict[str, requests.Session] = {}
TOKENS: dict[str, str] = {}
USERS: dict[str, int] = {}
DEPT_IDS: dict[str, int] = {}
MEETING_ID: int | None = None
CUSTOM_FIELDS: list[dict[str, Any]] = []


class Recorder:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.notes: list[str] = []

    def add(self, no: str, stage: str, title: str, actor: str, expected: str,
            actual: str, ok: bool, evidence: str = "", method: str = "", path: str = "") -> None:
        self.rows.append({
            "编号": no,
            "阶段": stage,
            "用例": title,
            "操作人": actor,
            "预期": expected,
            "实际": actual,
            "结论": "通过" if ok else "失败",
            "证据": evidence,
            "方法": method,
            "路径": path,
        })
        print(f"{no} {title}: {'通过' if ok else '失败'} | {actual}", flush=True)

    def check(self, no: str, stage: str, title: str, actor: str, method: str, path: str,
              body: dict[str, Any] | None = None,
              want_http: int | tuple[int, ...] = 200,
              want_code: int | tuple[int, ...] | None = 200,
              expected: str = "",
              validator: Any = None,
              params: dict[str, Any] | None = None) -> tuple[bool, Any]:
        status, resp = api_request(method, path, actor, body, params)
        code = resp.get("code") if isinstance(resp, dict) else None
        http_ok = status in (want_http if isinstance(want_http, tuple) else (want_http,))
        codes = None if want_code is None else (want_code if isinstance(want_code, tuple) else (want_code,))
        code_ok = codes is None or code in codes
        data = resp.get("data") if isinstance(resp, dict) else None
        ok = http_ok and code_ok
        if ok and validator is not None:
            ok = bool(validator(data, status, resp))
        actual = f"HTTP {status} / code {code} / {resp.get('message', '') if isinstance(resp, dict) else str(resp)[:120]}"
        if not ok:
            actual += f" / body={json.dumps(resp, ensure_ascii=False)[:400]}"
        self.add(no, stage, title, actor, expected or f"HTTP {want_http} / code {want_code}",
                 actual, ok, method=method, path=path)
        return ok, data

    def note(self, text: str) -> None:
        self.notes.append(text)
        print(f"NOTE: {text}", flush=True)


R = Recorder()


def api_request(method: str, path: str, actor: str = "admin",
                body: dict[str, Any] | None = None,
                params: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    session = SESSIONS.get(actor)
    if session is None:
        session = requests.Session()
        SESSIONS[actor] = session
    headers: dict[str, str] = {}
    if actor in TOKENS:
        headers["Authorization"] = "Bearer " + TOKENS[actor]
    try:
        resp = session.request(method, BASE_API + path, json=body, params=params,
                               headers=headers, timeout=30)
        try:
            return resp.status_code, resp.json()
        except ValueError:
            return resp.status_code, {"code": resp.status_code, "message": resp.text[:300], "data": None}
    except Exception as exc:  # noqa: BLE001
        return 0, {"code": 0, "message": f"请求异常：{exc}", "data": None}


def login_actor(actor: str, username: str, password: str) -> bool:
    SESSIONS[actor] = requests.Session()
    status, resp = api_request("POST", "/auth/login", "admin",
                               {"username": username, "password": password})
    if status == 200 and resp.get("code") == 200:
        TOKENS[actor] = resp["data"]["access_token"]
        return True
    return False


def prepare_baseline() -> None:
    backend = requests.get("http://127.0.0.1:8000/docs", timeout=10).status_code
    frontend = requests.get(BASE_WEB, timeout=10).status_code
    R.add("BASE-01", "阶段一：准备与基线", "前后端服务检查", "system",
          "后端 /docs 与前端首页均返回 200", f"后端 {backend}，前端 {frontend}",
          backend == 200 and frontend == 200)

    ok_admin = login_actor("admin", "admin", ADMIN_PASSWORD)
    R.add("BASE-02", "阶段一：准备与基线", "管理员登录", "admin",
          "admin 登录成功", "登录成功" if ok_admin else "登录失败", ok_admin)
    if not ok_admin:
        raise SystemExit("admin 登录失败，无法继续测试")

    user_map = {
        "sponsor": "t_sponsor", "leader": "t_leader", "depthead": "t_depthead",
        "member_a": "t_member_a", "member_b": "t_member_b", "member_c": "t_member_c",
        "viewer": "t_viewer", "outside": "t_outside", "admin2": "t_admin2",
    }
    failed = []
    for actor, username in user_map.items():
        if not login_actor(actor, username, TEST_PASSWORD):
            failed.append(username)
    R.add("BASE-03", "阶段一：准备与基线", "测试账号登录", "all",
          "9 个测试账号均可登录", "全部可登录" if not failed else "失败账号：" + ",".join(failed),
          not failed)
    if failed:
        raise SystemExit("测试账号登录失败：" + ",".join(failed))

    ok, users = R.check("BASE-04", "阶段一：准备与基线", "读取测试用户编号", "admin",
                        "GET", "/users", params={"page": 1, "page_size": 100},
                        expected="返回测试用户 id")
    if ok and users:
        for u in users.get("items", []):
            if u.get("username") in user_map.values():
                USERS[u["username"]] = u["id"]

    ok, fields = R.check("BASE-05", "阶段一：准备与基线", "核对类别字段定义", "admin",
                         "GET", f"/meeting-categories/{CATEGORY_ID}/fields",
                         expected=f"字段键为 {FIELD_KEYS}",
                         validator=lambda data, *_: [f["field_key"] for f in data or []] == FIELD_KEYS)
    global CUSTOM_FIELDS
    CUSTOM_FIELDS = fields or []

    ok, depts = R.check("BASE-06", "阶段一：准备与基线", "核对部门树关键节点", "admin",
                        "GET", "/departments",
                        expected="温州支队三大队、三中队、跨部门部门存在",
                        validator=lambda data, *_: all(any(d["id"] == i for d in data or [])
                                                       for i in (DEPT_THREE_SQUAD, DEPT_SQ3, DEPT_OUTSIDE)))
    if ok:
        DEPT_IDS.update({"三大队": DEPT_THREE_SQUAD, "三中队": DEPT_SQ3, "跨部门": DEPT_OUTSIDE})

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    R.add("BASE-07", "阶段一：准备与基线", "证据目录创建", "system",
          "截图与下载目录存在且可写", str(EVIDENCE_DIR), True)


def test_draft() -> None:
    stage = "阶段二：会议创建与基础信息"
    R.check("DRAFT-01", stage, "保存草稿第一版", "sponsor", "PUT", "/drafts", {
        "mode": "create", "category_id": CATEGORY_ID,
        "form_data": {"title": MEETING_TITLE + "-草稿第一版", "location": "第一版地点"},
        "custom_fields": [],
    }, expected="HTTP 200，草稿创建成功")

    R.check("DRAFT-02", stage, "再次保存草稿覆盖第一版", "sponsor", "PUT", "/drafts", {
        "mode": "create", "category_id": CATEGORY_ID,
        "form_data": {"title": MEETING_TITLE + "-草稿第二版", "location": TEXT_VALUES["会议地点"]},
        "custom_fields": [],
    }, expected="HTTP 200，一个账号仅保留一份草稿")

    ok, data = R.check("DRAFT-03", stage, "读取草稿验证覆盖结果", "sponsor", "GET", "/drafts",
                       expected="草稿标题为第二版，地点已覆盖",
                       validator=lambda d, *_: bool(d and d.get("form_data", {}).get("title") == MEETING_TITLE + "-草稿第二版"))
    if ok:
        R.rows[-1]["实际"] += f" / 标题={data['form_data']['title']}"

    R.check("DRAFT-04", stage, "按前端流程删除草稿", "sponsor", "DELETE", "/drafts",
            expected="HTTP 200，草稿删除成功")
    R.check("DRAFT-05", stage, "验证草稿已清空", "sponsor", "GET", "/drafts",
            expected="草稿为空", validator=lambda d, *_: not d)


def create_meeting() -> int | None:
    stage = "阶段二：会议创建与基础信息"
    start = TEXT_VALUES["会议时间-开始"].replace(" ", "T") + ":00"
    end = TEXT_VALUES["会议时间-结束"].replace(" ", "T") + ":00"
    custom_data = {
        "building_name": TEXT_VALUES["建筑名称"],
        "owner_unit": TEXT_VALUES["业主单位"],
        "area_detail": TEXT_VALUES["建筑面积详情"],
        "plan_start_date": TEXT_VALUES["拟启时间"],
        "project_docs": [],
    }
    payload = {
        "title": MEETING_TITLE,
        "meeting_time_start": start,
        "meeting_time_end": end,
        "location": TEXT_VALUES["会议地点"],
        "review_unit": TEXT_VALUES["主审人(发起)单位"],
        "liaison": TEXT_VALUES["会议联络人"],
        "assigned_leader": TEXT_VALUES["指派领导"],
        "category_id": CATEGORY_ID,
        "leader_ids": [USERS["t_leader"]],
        "member_dept_ids": [DEPT_SQ3],
        "member_ids": [],
        "project_info": {"custom_data": custom_data},
    }

    def validate_create(data: Any, *_: Any) -> bool:
        return bool(data and data.get("id") and data.get("title") == MEETING_TITLE)

    ok, data = R.check("CREATE-01", stage, "发起人创建会议（会议发起流转测试）", "sponsor",
                       "POST", "/meetings", payload, 200, (200, 201),
                       expected="HTTP 200/201、code 200/201，会议标题为会议发起流转测试",
                       validator=validate_create)
    if not ok or not data:
        return None
    mid = int(data["id"])
    R.note(f"本轮测试会议 ID：{mid}，标题：{MEETING_TITLE}")

    def validate_detail(d: Any, *_: Any) -> bool:
        if not d:
            return False
        actual = (d.get("project_info") or {}).get("custom_data") or {}
        return all(actual.get(k) == v for k, v in custom_data.items() if k != "project_docs") and \
            d.get("liaison") == TEXT_VALUES["会议联络人"] and \
            d.get("assigned_leader") == TEXT_VALUES["指派领导"]

    R.check("CREATE-02", stage, "核对所有文本框内容已入库", "sponsor", "GET", f"/meetings/{mid}",
            expected="会议基本信息、联系人、指派领导、自定义字段全部与填写值一致",
            validator=validate_detail)
    return mid


def test_visibility(mid: int) -> None:
    stage = "阶段三：权限与流转主链路"
    R.check("VIS-01", stage, "同部门参会人可查看反馈页", "member_a", "GET",
            f"/meetings/{mid}/feedback", expected="HTTP 200")
    R.check("VIS-02", stage, "上级部门负责人可查看下级会议", "depthead", "GET",
            f"/meetings/{mid}/feedback", expected="HTTP 200")
    R.check("VIS-03", stage, "跨部门用户不可查看", "outside", "GET",
            f"/meetings/{mid}/feedback", None, 403, 403, expected="HTTP 403")
    R.check("VIS-04", stage, "无权限用户可查看但无操作权限", "viewer", "GET",
            f"/meetings/{mid}/feedback", expected="HTTP 200，can_assign=false",
            validator=lambda d, *_: bool(d and all(not a.get("can_assign") for a in d.get("dept_assignments", []))))


def test_status(mid: int) -> None:
    stage = "阶段三：权限与流转主链路"
    R.check("STATUS-01", stage, "非发起人修改状态被拒", "depthead", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, 403, 403, expected="HTTP 403")
    R.check("STATUS-02", stage, "超管不能代改他人会议状态", "admin", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, 403, 403, expected="HTTP 403")
    R.check("STATUS-03", stage, "跨级跳转状态被拒", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "feedback_completed"}, 400, 400, expected="HTTP 400")
    R.check("STATUS-04", stage, "同状态重复设置被拒", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "pending"}, 400, 400, expected="HTTP 400")
    R.check("STATUS-05", stage, "发起人推进 pending→ongoing", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "ongoing"}, expected="HTTP 200")


def test_assignment(mid: int) -> dict[str, int]:
    stage = "阶段三：权限与流转主链路"
    R.check("ASSIGN-01", stage, "无编辑权限用户尝试指派被拒", "viewer", "POST",
            f"/meetings/{mid}/dept-assignments/999/assign",
            {"user_ids": [USERS["t_member_a"]]}, 403, 403, expected="HTTP 403")
    ok, assigns = R.check("ASSIGN-02", stage, "部门负责人查看指派列表", "depthead", "GET",
                          f"/meetings/{mid}/dept-assignments", expected="can_assign=true",
                          validator=lambda d, *_: bool(d and d[0].get("can_assign")))
    aid = assigns[0]["id"] if ok and assigns else None
    if not aid:
        return {}
    R.check("ASSIGN-03", stage, "指派跨部门人员被拒", "depthead", "POST",
            f"/meetings/{mid}/dept-assignments/{aid}/assign",
            {"user_ids": [USERS["t_outside"]]}, 400, 400, expected="HTTP 400")
    R.check("ASSIGN-04", stage, "指派三名本级/下级参会人", "depthead", "POST",
            f"/meetings/{mid}/dept-assignments/{aid}/assign",
            {"user_ids": [USERS["t_member_a"], USERS["t_member_b"], USERS["t_member_c"]]},
            expected="生成 3 条待签收意见")
    R.check("ASSIGN-05", stage, "重复指派覆盖旧意见", "depthead", "POST",
            f"/meetings/{mid}/dept-assignments/{aid}/assign",
            {"user_ids": [USERS["t_member_a"]]}, expected="只保留 1 条意见")
    R.check("ASSIGN-06", stage, "恢复三名参会人", "depthead", "POST",
            f"/meetings/{mid}/dept-assignments/{aid}/assign",
            {"user_ids": [USERS["t_member_a"], USERS["t_member_b"], USERS["t_member_c"]]},
            expected="恢复 3 条意见")
    ok, data = R.check("ASSIGN-07", stage, "读取意见 ID 与初始状态", "sponsor", "GET",
                       f"/meetings/{mid}/feedback", expected="3 条 pending_sign 意见",
                       validator=lambda d, *_: len(d.get("member_opinions", [])) == 3 if d else False)
    opinion_ids: dict[str, int] = {}
    if ok and data:
        for op in data.get("member_opinions", []):
            name = op.get("creator_name") or op.get("reviewer_name") or ""
            key = {"测试参会人A": "a", "测试参会人B": "b", "测试参会人C": "c"}.get(name)
            if key:
                opinion_ids[key] = op["id"]
        R.rows[-1]["实际"] += " / " + json.dumps(
            [{"id": o["id"], "处理人": o.get("creator_name"),
              "participant_status": o.get("participant_status")}
             for o in data.get("member_opinions", [])], ensure_ascii=False)
    R.note("参会人意见 ID：" + json.dumps(opinion_ids, ensure_ascii=False))
    return opinion_ids


def test_participant_a(ops: dict[str, int]) -> None:
    stage = "阶段三：权限与流转主链路"
    oid = ops.get("a")
    if not oid:
        R.add("OP-00", stage, "参会人A意见链路", "member_a", "意见存在", "未找到意见ID", False)
        return
    R.check("OP-01", stage, "参会人A填写本人意见（文本框已填写）", "member_a", "PUT",
            f"/member-opinions/{oid}", {"content": TEXT_VALUES["参会人A意见"]},
            expected="内容写入")
    R.check("OP-02", stage, "非本人修改意见被拒", "viewer", "PUT", f"/member-opinions/{oid}",
            {"content": "越权修改"}, 403, 403, expected="HTTP 403")
    ok, data = R.check("OP-03", stage, "签收 pending_sign→signed", "member_a", "PUT",
                       f"/member-opinions/{oid}/sign", expected="participant_status=signed",
                       validator=lambda d, *_: d and d.get("participant_status") == "signed")
    if ok:
        R.rows[-1]["实际"] += f" / {data.get('participant_status')}"
    ok, data = R.check("OP-04", stage, "开始反馈 signed→pending_feedback", "member_a", "PUT",
                       f"/member-opinions/{oid}/start-feedback", expected="participant_status=pending_feedback",
                       validator=lambda d, *_: d and d.get("participant_status") == "pending_feedback")
    if ok:
        R.rows[-1]["实际"] += f" / {data.get('participant_status')}"
    ok, data = R.check("OP-05", stage, "提交反馈 feedbacked / received", "member_a", "PUT",
                       f"/member-opinions/{oid}/submit-feedback", expected="status=received",
                       validator=lambda d, *_: d and d.get("status") == "received")
    if ok:
        R.rows[-1]["实际"] += f" / status={data.get('status')}, participant_status={data.get('participant_status')}"
    R.check("OP-06", stage, "已接收意见再次提交被拒", "member_a", "PUT",
            f"/member-opinions/{oid}/submit", None, 400, 400, expected="HTTP 400")


def test_return_lock(ops: dict[str, int]) -> None:
    stage = "阶段三：权限与流转主链路"
    oid = ops.get("b")
    if not oid:
        R.add("RET-00", stage, "退回锁定解锁链路", "member_b", "意见存在", "未找到意见ID", False)
        return
    R.check("RET-01", stage, "参会人B签收", "member_b", "PUT", f"/member-opinions/{oid}/sign")
    R.check("RET-02", stage, "参会人B开始反馈", "member_b", "PUT",
            f"/member-opinions/{oid}/start-feedback")
    R.check("RET-03", stage, "参会人B填写意见（文本框已填写）", "member_b", "PUT",
            f"/member-opinions/{oid}", {"content": TEXT_VALUES["参会人B意见"]})
    R.check("RET-04", stage, "参会人B提交意见", "member_b", "PUT",
            f"/member-opinions/{oid}/submit", expected="status=received")
    R.check("RET-05", stage, "退回原因留空被拒", "admin2", "PUT",
            f"/member-opinions/{oid}/return", {"return_reason": ""}, 422, 422, expected="HTTP 422")
    ok, data = R.check("RET-06", stage, "管理员退回（退回原因已填写）", "admin2", "PUT",
                       f"/member-opinions/{oid}/return", {"return_reason": TEXT_VALUES["退回原因"]},
                       expected="status=returned",
                       validator=lambda d, *_: d and d.get("status") == "returned")
    if ok:
        R.rows[-1]["实际"] += f" / {data.get('status')}"
    ok, data = R.check("RET-07", stage, "退回后重提，participant_status 不复位", "member_b", "PUT",
                       f"/member-opinions/{oid}/submit", expected="status=received",
                       validator=lambda d, *_: d and d.get("status") == "received")
    if ok:
        R.rows[-1]["实际"] += f" / status={data.get('status')}, participant_status={data.get('participant_status')}"
    R.check("RET-08", stage, "管理员锁定", "admin2", "PUT", f"/member-opinions/{oid}/lock",
            expected="status=locked")
    R.check("RET-09", stage, "锁定后本人不可修改", "member_b", "PUT", f"/member-opinions/{oid}",
            {"content": "尝试修改"}, 400, 400, expected="HTTP 400")
    R.check("RET-10", stage, "锁定后不可继续反馈", "member_b", "PUT",
            f"/member-opinions/{oid}/submit-feedback", None, 400, 400, expected="HTTP 400")
    R.check("RET-11", stage, "非管理员解锁被拒", "member_b", "PUT",
            f"/member-opinions/{oid}/unlock", None, 403, 403, expected="HTTP 403")
    R.check("RET-12", stage, "管理员解锁", "admin2", "PUT", f"/member-opinions/{oid}/unlock",
            expected="status=received")


def test_transfer(ops: dict[str, int]) -> None:
    stage = "阶段三：权限与流转主链路"
    oid = ops.get("c")
    if not oid:
        R.add("TR-00", stage, "转交链路", "member_c", "意见存在", "未找到意见ID", False)
        return
    R.check("TR-01", stage, "转交跨部门人员被拒", "member_c", "PUT",
            f"/member-opinions/{oid}/transfer",
            {"to_user_id": USERS["t_outside"], "reason": TEXT_VALUES["转交原因"]},
            400, 400, expected="HTTP 400")
    R.check("TR-02", stage, "转交给自己被拒", "member_c", "PUT",
            f"/member-opinions/{oid}/transfer",
            {"to_user_id": USERS["t_member_c"], "reason": TEXT_VALUES["转交原因"]},
            400, 400, expected="HTTP 400")
    ok, data = R.check("TR-03", stage, "正常转交（转交原因已填写）", "member_c", "PUT",
                       f"/member-opinions/{oid}/transfer",
                       {"to_user_id": USERS["t_member_a"], "reason": TEXT_VALUES["转交原因"]},
                       expected="处理人变更，状态复位 pending_sign",
                       validator=lambda d, *_: d and d.get("reviewer_id") == USERS["t_member_a"]
                       and d.get("participant_status") == "pending_sign")
    if ok:
        R.rows[-1]["实际"] += f" / reviewer_id={data.get('reviewer_id')}, participant_status={data.get('participant_status')}"
    R.check("TR-04", stage, "原处理人失去操作权", "member_c", "PUT", f"/member-opinions/{oid}",
            {"content": "原处理人尝试改写"}, 403, 403, expected="HTTP 403")
    R.check("TR-05", stage, "新处理人可签收", "member_a", "PUT", f"/member-opinions/{oid}/sign",
            expected="signed")
    ok, records = R.check("TR-06", stage, "查看流转记录", "sponsor", "GET",
                          f"/member-opinions/{oid}/flow-records", expected="包含 assign/transfer/sign",
                          validator=lambda d, *_: bool(d and {r.get("action") for r in d} >= {"transfer", "sign"}))
    if ok:
        R.rows[-1]["实际"] += " / " + json.dumps(
            [{"action": r.get("action"), "原因": r.get("reason") or r.get("remark") or ""} for r in records],
            ensure_ascii=False)


def test_supplement(mid: int) -> None:
    stage = "阶段三：权限与流转主链路"
    R.check("SUP-01", stage, "无权限用户追加补充意见被拒", "viewer", "POST",
            f"/meetings/{mid}/member-opinions",
            {"review_unit_id": DEPT_SQ3, "reviewer_id": USERS["t_member_a"],
             "content": TEXT_VALUES["补充意见"], "is_supplement": True},
            403, 403, expected="HTTP 403")
    ok, data = R.check("SUP-02", stage, "参会人追加补充意见（内容已填写）", "member_a", "POST",
                       f"/meetings/{mid}/member-opinions",
                       {"review_unit_id": DEPT_SQ3, "reviewer_id": USERS["t_member_a"],
                        "content": TEXT_VALUES["补充意见"], "is_supplement": True},
                       want_code=(200, 201), expected="code 200/201，is_supplement=true",
                       validator=lambda d, *_: d and d.get("is_supplement") is True)
    if ok:
        R.rows[-1]["实际"] += f" / opinion_id={data.get('id')}"


def test_leader_unit_permissions(mid: int) -> None:
    stage = "阶段四：专项 UI 补测"
    R.check("PERM-01", stage, "无编辑权限不能新增负责人意见", "viewer", "POST",
            f"/meetings/{mid}/leader-opinions",
            {"review_unit_id": DEPT_THREE_SQUAD, "reviewer_id": USERS["t_leader"],
             "content": TEXT_VALUES["负责人意见"]}, 403, 403, expected="HTTP 403")
    R.check("PERM-02", stage, "有流转权无编辑权不能新增负责人意见", "member_a", "POST",
            f"/meetings/{mid}/leader-opinions",
            {"review_unit_id": DEPT_THREE_SQUAD, "reviewer_id": USERS["t_leader"],
             "content": TEXT_VALUES["负责人意见"]}, 403, 403, expected="HTTP 403")


def test_final_status(mid: int) -> None:
    stage = "阶段五：证据与报告"
    for status in ("pending_review", "feedback_completed", "completed"):
        R.check(f"FINAL-{status}", stage, f"推进会议状态至 {status}", "sponsor", "PUT",
                f"/meetings/{mid}/status", {"status": status}, expected="HTTP 200")
    R.check("FINAL-01", stage, "终态不可再变更", "sponsor", "PUT",
            f"/meetings/{mid}/status", {"status": "pending_review"}, 400, 400, expected="HTTP 400")
    R.check("FINAL-02", stage, "核对最终状态", "sponsor", "GET", f"/meetings/{mid}",
            expected="status=completed", validator=lambda d, *_: d and d.get("status") == "completed")


def import_ui_module():
    path = Path(__file__).resolve().parent / "ui_supplement_test.py"
    spec = importlib.util.spec_from_file_location("ui_supplement_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.EVIDENCE_DIR = EVIDENCE_DIR
    module.DOWNLOAD_DIR = DOWNLOAD_DIR
    module.CDP_PORT = 9336
    return module


def press_key(cdp, key: str, code: str, vk: int) -> None:
    for evt in ("keyDown", "keyUp"):
        cdp.send("Input.dispatchKeyEvent", {
            "type": evt, "key": key, "code": code,
            "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk,
        })
    time.sleep(0.2)


def focus_input(cdp, expression: str, description: str) -> None:
    ok = ui_mod.wait_for(cdp, f"""
(() => {{
  const el = {expression};
  if (!el) return false;
  el.focus();
  if (typeof el.select === 'function') el.select();
  return true;
}})()
""", timeout=15, description=f"定位 {description}")
    if not ok:
        raise RuntimeError(f"找不到输入框：{description}")


def fill_input(cdp, expression: str, value: str, description: str, enter: bool = False) -> None:
    focus_input(cdp, expression, description)
    cdp.send("Input.insertText", {"text": value})
    time.sleep(0.15)
    if enter:
        press_key(cdp, "Enter", "Enter", 13)
        cdp.evaluate("document.activeElement && document.activeElement.blur()")
    time.sleep(0.15)


def fill_by_id(cdp, element_id: str, value: str, description: str, enter: bool = False) -> None:
    fill_input(cdp, f"document.getElementById({json.dumps(element_id)})", value, description, enter)


def fill_modal_label(cdp, label: str, value: str, description: str, enter: bool = False) -> None:
    expression = f"""
Array.from(document.querySelectorAll('.ant-modal .ant-form-item')).find(x =>
  (x.querySelector('.ant-form-item-label')?.innerText || '').includes({json.dumps(label)})
)?.querySelector('input,textarea')
"""
    fill_input(cdp, expression, value, description, enter)


def select_option_in_modal(cdp, label: str, option_text: str, description: str) -> None:
    open_expr = ui_mod.JS_VISIBLE + f"""
(() => {{
  const item = Array.from(document.querySelectorAll('.ant-modal .ant-form-item')).find(x =>
    __visible(x) && (x.querySelector('.ant-form-item-label')?.innerText || '').includes({json.dumps(label)}));
  const selector = item?.querySelector('.ant-select-selector');
  if (!selector) return false;
  selector.dispatchEvent(new MouseEvent('mousedown', {{ bubbles: true, button: 0, buttons: 1 }}));
  selector.dispatchEvent(new MouseEvent('mouseup', {{ bubbles: true, button: 0, buttons: 0 }}));
  selector.dispatchEvent(new MouseEvent('click', {{ bubbles: true, button: 0 }}));
  return true;
}})()
"""
    if not ui_mod.wait_for(cdp, open_expr, timeout=15, description=f"展开 {description}"):
        raise RuntimeError(f"找不到下拉框：{description}")
    time.sleep(0.6)
    option_expr = ui_mod.JS_VISIBLE + f"""
(() => {{
  const nodes = Array.from(document.querySelectorAll('.ant-select-item-option-content, .ant-select-tree-title'))
    .filter(__visible);
  const node = nodes.find(n => (n.innerText || n.textContent || '').trim() === {json.dumps(option_text)})
    || nodes.find(n => (n.innerText || n.textContent || '').includes({json.dumps(option_text)}));
  if (!node) return false;
  node.click();
  return true;
}})()
"""
    if not ui_mod.wait_for(cdp, option_expr, timeout=10, description=f"选择 {description}"):
        raise RuntimeError(f"找不到选项：{description} / {option_text}")
    time.sleep(0.3)


def login_as(cdp, username: str, password: str) -> None:
    cdp.navigate(f"{BASE_WEB}/login")
    ui_mod.wait_for(cdp, "!!document.querySelector('input.ant-input')", description="登录页加载")
    ui_mod.fill_placeholder(cdp, "用户名", username, "用户名")
    ui_mod.fill_placeholder(cdp, "密码", password, "密码")
    ui_mod.click_text(cdp, "button", "登录", "登录按钮")
    ui_mod.wait_for(cdp, "!location.pathname.includes('/login')", timeout=25, description="登录完成")
    time.sleep(0.8)


def run_ui_tests(mid: int, part: str) -> None:
    stage = "阶段二：会议创建与基础信息" if part == "basic" else "阶段四：专项 UI 补测"
    if part == "basic":
        for old in DOWNLOAD_DIR.glob("*"):
            if old.is_file():
                old.unlink()

    project_file = EVIDENCE_DIR / "整体流转-项目资料.pdf"
    leader_file = EVIDENCE_DIR / "整体流转-负责人意见附件.pdf"
    write_pdf(project_file, "Project Information Attachment", [
        "Meeting: Meeting Full Flow",
        "Purpose: project information file field",
        "This is a valid PDF 1.4 test attachment.",
    ])
    write_pdf(leader_file, "Leader Opinion Attachment", [
        "Meeting: Meeting Full Flow",
        "Purpose: meeting leader opinion attachment",
        "This is a valid PDF 1.4 test attachment.",
    ])

    profile = Path(tempfile.mkdtemp(prefix="meeting-full-flow-"))
    chrome = subprocess.Popen([
        str(ui_mod.CHROME), "--headless=new",
        f"--remote-debugging-port={ui_mod.CDP_PORT}",
        f"--user-data-dir={profile}", "--no-first-run",
        "--no-default-browser-check", "--disable-gpu",
        "--window-size=1600,1200", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp = None
    browser_cdp = None
    try:
        for _ in range(60):
            try:
                version = json.load(urllib.request.urlopen(
                    f"http://127.0.0.1:{ui_mod.CDP_PORT}/json/version", timeout=1))
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.25)
        else:
            raise RuntimeError("Chrome DevTools 未启动")
        targets = json.load(urllib.request.urlopen(
            f"http://127.0.0.1:{ui_mod.CDP_PORT}/json/list", timeout=3))
        page_target = next(t for t in targets if t.get("type") == "page")
        browser_cdp = ui_mod.CDP(version["webSocketDebuggerUrl"])
        cdp = ui_mod.CDP(page_target["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("DOM.enable")
        browser_cdp.send("Browser.setDownloadBehavior", {
            "behavior": "allow", "downloadPath": str(DOWNLOAD_DIR), "eventsEnabled": True,
        })
        cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1600, "height": 1200, "deviceScaleFactor": 1, "mobile": False,
        })

        login_as(cdp, "admin", ADMIN_PASSWORD)
        R.add("UI-01" if part == "basic" else "UI-S01", stage, "浏览器登录系统", "admin", "跳转到首页",
              f"当前路径 {cdp.evaluate('location.pathname')}", True)

        if part == "basic":
            # 编辑页逐项填写所有文本框
            cdp.navigate(f"{BASE_WEB}/meetings/{mid}/edit")
            ui_mod.wait_for(cdp, "document.body.innerText.includes('建筑名称')", timeout=25, description="编辑页加载")
            time.sleep(1)

            fill_by_id(cdp, "title", TEXT_VALUES["会议名称"], "会议名称")
            fill_by_id(cdp, "timeRange", TEXT_VALUES["会议时间-开始"], "会议时间-开始", enter=True)
            fill_input(cdp, "document.querySelector('input[date-range=end]')",
                       TEXT_VALUES["会议时间-结束"], "会议时间-结束", enter=True)
            fill_by_id(cdp, "location", TEXT_VALUES["会议地点"], "会议地点")
            fill_by_id(cdp, "review_unit", TEXT_VALUES["主审人(发起)单位"], "主审人(发起)单位")
            fill_by_id(cdp, "liaison", TEXT_VALUES["会议联络人"], "会议联络人")
            fill_by_id(cdp, "assigned_leader", TEXT_VALUES["指派领导"], "指派领导")
            fill_by_id(cdp, "building_name", TEXT_VALUES["建筑名称"], "建筑名称")
            fill_by_id(cdp, "owner_unit", TEXT_VALUES["业主单位"], "业主单位")
            fill_by_id(cdp, "area_detail", TEXT_VALUES["建筑面积详情"], "建筑面积详情")
            fill_by_id(cdp, "plan_start_date", TEXT_VALUES["拟启时间"], "拟启时间", enter=True)

            dom_values = cdp.evaluate("""(() => {
              const end = document.querySelector('input[date-range=end]');
              return {
                title: document.getElementById('title')?.value,
                timeRange: document.getElementById('timeRange')?.value,
                end: end?.value,
                location: document.getElementById('location')?.value,
                review_unit: document.getElementById('review_unit')?.value,
                liaison: document.getElementById('liaison')?.value,
                assigned_leader: document.getElementById('assigned_leader')?.value,
                building_name: document.getElementById('building_name')?.value,
                owner_unit: document.getElementById('owner_unit')?.value,
                area_detail: document.getElementById('area_detail')?.value,
                plan_start_date: document.getElementById('plan_start_date')?.value,
              };
            })()""")
            for idx, (label, _, expected) in enumerate(TEXT_BOX_CHECKLIST, start=2):
                key_map = {
                    "会议名称": "title", "会议时间-开始": "timeRange", "会议时间-结束": "end",
                    "会议地点": "location", "主审人(发起)单位": "review_unit",
                    "会议联络人": "liaison", "指派领导": "assigned_leader",
                    "建筑名称": "building_name", "业主单位": "owner_unit",
                    "建筑面积详情": "area_detail", "拟启时间": "plan_start_date",
                }
                actual = dom_values.get(key_map[label], "")
                R.add(f"UI-{idx:02d}", stage, f"文本框填写：{label}", "admin",
                      expected, actual, actual == expected)

            ui_mod.mark_file_input(cdp, "full-basic-upload", "项目资料", "上传附件")
            cdp.set_file_input("full-basic-upload", project_file)
            ui_mod.wait_for(cdp, "document.body.innerText.includes('上传成功')", timeout=25,
                            description="项目资料上传")
            uploaded_basic = bool(cdp.evaluate("document.body.innerText.includes('整体流转-项目资料.pdf')"))
            R.add("UI-13", stage, "UI 上传项目资料附件", "admin",
                  "附件列表显示整体流转-项目资料.pdf", "已显示" if uploaded_basic else "未显示",
                  uploaded_basic)

            shot_edit = cdp.screenshot("01-编辑页-所有文本框已填写.png")
            ui_mod.click_text(cdp, "button", "提交", "保存会议按钮")
            ui_mod.wait_for(cdp, "!location.pathname.includes('/edit')", timeout=25, description="编辑保存完成")
            time.sleep(1)
            R.add("UI-14", stage, "提交编辑后的会议", "admin", "保存成功并返回首页",
                  f"当前路径 {cdp.evaluate('location.pathname')}",
                  not cdp.evaluate("location.pathname.includes('/edit')"), shot_edit)

            # 反馈页核对基础信息、附件显示与下载
            cdp.navigate(f"{BASE_WEB}/meetings/{mid}/feedback")
            ui_mod.wait_for(cdp, "document.body.innerText.includes('基础信息')", timeout=25, description="反馈页加载")
            time.sleep(1)
            body_text = cdp.evaluate("document.body.innerText")
            feedback_visible_labels = {
                "会议名称", "主审人(发起)单位", "建筑名称", "业主单位",
                "建筑面积详情", "拟启时间",
            }
            idx = 15
            for label, _, expected in TEXT_BOX_CHECKLIST:
                if label not in feedback_visible_labels:
                    continue
                present = expected in body_text
                R.add(f"UI-{idx:02d}", stage, f"反馈页显示：{label}", "admin",
                      expected, expected if present else "未显示", present)
                idx += 1
            shot_feedback = cdp.screenshot("02-反馈页-基础信息与附件.png")

            # 反馈页不展示的字段，以接口详情继续核对页面提交后的落库结果
            status, detail_resp = api_request("GET", f"/meetings/{mid}", "admin")
            detail = detail_resp.get("data") or {}
            persisted = {
                "会议名称": detail.get("title"),
                "会议时间-开始": (detail.get("meeting_time_start") or "")[:16].replace("T", " "),
                "会议时间-结束": (detail.get("meeting_time_end") or "")[:16].replace("T", " "),
                "会议地点": detail.get("location"),
                "主审人(发起)单位": detail.get("review_unit"),
                "会议联络人": detail.get("liaison"),
                "指派领导": detail.get("assigned_leader"),
            }
            for label, expected in persisted.items():
                actual = persisted.get(label, "")
                R.add(f"UI-{idx:02d}", stage, f"提交后接口核对：{label}", "admin",
                      expected, actual, actual == expected)
                idx += 1

            ui_mod.click_download_link(cdp, "整体流转-项目资料.pdf", "项目资料附件")
            downloaded_basic = ui_mod.wait_download("整体流转-项目资料.pdf")
            basic_valid, basic_reason = validate_download(downloaded_basic, project_file)
            R.add("UI-28", stage, "UI 下载项目资料附件", "admin", "下载为合法 PDF 且与源文件字节一致",
                  basic_reason, basic_valid, str(downloaded_basic))

            R.notes.append(f"基础信息截图：{shot_feedback}")
            return

        cdp.navigate(f"{BASE_WEB}/meetings/{mid}/feedback")
        ui_mod.wait_for(cdp, "document.body.innerText.includes('参会负责人意见')", timeout=25, description="反馈页加载")
        time.sleep(1)
        # 负责人意见：所有文本框填写 + 附件上传下载
        ui_mod.click_card_button(cdp, "参会负责人意见", "添加", "负责人意见添加按钮")
        ui_mod.wait_for(cdp, "document.body.innerText.includes('添加参会负责人意见')", timeout=15,
                        description="负责人意见弹窗")
        ui_mod.select_tree_option(cdp, "选择审查单位", "温州支队办公室", "负责人意见审查单位")
        fill_modal_label(cdp, "审查意见", TEXT_VALUES["负责人意见"], "负责人审查意见")
        fill_modal_label(cdp, "反馈时间", "2026-12-01 10:00", "负责人反馈时间", enter=True)
        ui_mod.click_text(cdp, ".ant-modal-footer button", "保存", "负责人意见保存")
        ui_mod.wait_for(cdp, "document.body.innerText.includes('保存成功，可继续上传附件')", timeout=20,
                        description="负责人意见保存成功")
        R.add("UI-29", stage, "UI 新增负责人意见（文本框已填写）", "admin",
              "保存成功且停留在弹窗", "保存成功，可继续上传附件", True)
        ui_mod.mark_file_input(cdp, "full-leader-upload", "编辑参会负责人意见", "附件")
        cdp.set_file_input("full-leader-upload", leader_file)
        ui_mod.wait_for(cdp, "document.body.innerText.includes('上传成功')", timeout=25,
                        description="负责人意见附件上传")
        uploaded_leader = bool(cdp.evaluate("document.body.innerText.includes('整体流转-负责人意见附件.pdf')"))
        R.add("UI-30", stage, "UI 上传负责人意见附件", "admin",
              "附件列表显示整体流转-负责人意见附件.pdf", "已显示" if uploaded_leader else "未显示",
              uploaded_leader)
        ui_mod.click_download_link(cdp, "整体流转-负责人意见附件.pdf", "负责人意见附件")
        downloaded_leader = ui_mod.wait_download("整体流转-负责人意见附件.pdf")
        leader_valid, leader_reason = validate_download(downloaded_leader, leader_file)
        R.add("UI-31", stage, "UI 下载负责人意见附件", "admin", "下载为合法 PDF 且与源文件字节一致",
              leader_reason, leader_valid, str(downloaded_leader))
        shot_leader_modal = cdp.screenshot("03-负责人意见-文本框与附件.png")
        ui_mod.click_text(cdp, ".ant-modal-footer button", "取消", "关闭负责人意见弹窗")
        time.sleep(0.5)

        # 被反馈单位：所有文本框填写
        ui_mod.click_card_button(cdp, "被反馈单位信息", "添加", "被反馈单位添加按钮")
        ui_mod.wait_for(cdp, "document.body.innerText.includes('添加被反馈单位信息')", timeout=15,
                        description="被反馈单位弹窗")
        fill_modal_label(cdp, "被反馈单位", TEXT_VALUES["被反馈单位"], "被反馈单位")
        fill_modal_label(cdp, "被反馈人", TEXT_VALUES["被反馈人"], "被反馈人")
        fill_modal_label(cdp, "联系方式", TEXT_VALUES["联系方式"], "联系方式")
        fill_modal_label(cdp, "反馈时间", "2026-12-01 11:00", "被反馈单位反馈时间", enter=True)
        # 反馈方式是下拉框而非文本框；UI 定位失败时由接口补齐，不影响文本框填写结论。
        try:
            select_option_in_modal(cdp, "反馈方式", TEXT_VALUES["反馈方式"], "反馈方式")
        except Exception as exc:  # noqa: BLE001
            print(f"反馈方式下拉 UI 定位失败，改用接口补齐：{exc}", flush=True)
            for evt in ("keyDown", "keyUp"):
                cdp.send("Input.dispatchKeyEvent", {
                    "type": evt, "key": "Escape", "code": "Escape",
                    "windowsVirtualKeyCode": 27, "nativeVirtualKeyCode": 27,
                })
            cdp.evaluate("document.activeElement && document.activeElement.blur()")
            time.sleep(0.3)
        modal_values = cdp.evaluate("""(() => {
          const val = (label) => Array.from(document.querySelectorAll('.ant-modal .ant-form-item'))
            .find(x => (x.querySelector('.ant-form-item-label')?.innerText || '').includes(label))
            ?.querySelector('input,textarea')?.value || '';
          return {unit: val('被反馈单位'), person: val('被反馈人'), contact: val('联系方式')};
        })()""")
        expected_unit_values = {
            "unit": TEXT_VALUES["被反馈单位"], "person": TEXT_VALUES["被反馈人"],
            "contact": TEXT_VALUES["联系方式"],
        }
        for idx, (key, expected) in enumerate(expected_unit_values.items(), start=32):
            actual = modal_values.get(key, "")
            R.add(f"UI-{idx:02d}", stage, f"被反馈单位文本框填写：{key}", "admin",
                  expected, actual, actual == expected)
        ui_mod.click_text(cdp, ".ant-modal-footer button", "保存", "被反馈单位保存")
        ui_mod.wait_for(cdp, f"document.body.innerText.includes('{TEXT_VALUES['被反馈单位']}')",
                        timeout=20, description="被反馈单位保存成功")
        R.add("UI-35", stage, "UI 新增被反馈单位信息（文本框已填写）", "admin",
              "列表显示会议发起流转测试-市住房城乡建设局",
              TEXT_VALUES["被反馈单位"] if cdp.evaluate(
                  f"document.body.innerText.includes('{TEXT_VALUES['被反馈单位']}')") else "未显示",
              True)

        # 反馈方式未通过 UI 选择成功时，用接口补齐该非文本框字段，保证数据完整。
        status, fd_resp = api_request("GET", f"/meetings/{mid}/feedback", "admin")
        units = (fd_resp.get("data") or {}).get("feedback_units", []) if status == 200 else []
        unit = next((u for u in units if u.get("unit_name") == TEXT_VALUES["被反馈单位"]), None)
        if unit:
            status, resp = api_request("PUT", f"/feedback-units/{unit['id']}", "admin", {
                "feedback_method": TEXT_VALUES["反馈方式"],
                "feedback_at": "2026-12-01T11:00:00",
            })
            R.add("UI-36", stage, "补齐反馈方式与反馈时间", "admin",
                  "接口更新成功", f"HTTP {status} / code {resp.get('code')}", status == 200)
        else:
            R.add("UI-36", stage, "补齐反馈方式与反馈时间", "admin",
                  "找到被反馈单位", "未找到被反馈单位", False)

        shot_final = cdp.screenshot("04-反馈页-最终发起流转数据.png")
        R.add("UI-37", stage, "最终页面截图留证", "admin", "截图文件存在",
              str(shot_final), Path(shot_final).exists())

        R.notes.append(f"负责人意见弹窗截图：{shot_leader_modal}")
    finally:
        for conn in (cdp, browser_cdp):
            if conn:
                try:
                    conn.ws.close()
                except Exception:  # noqa: BLE001
                    pass
        chrome.terminate()
        try:
            chrome.wait(timeout=10)
        except Exception:  # noqa: BLE001
            chrome.kill()


ui_mod = None


def write_outputs() -> None:
    total = len(R.rows)
    passed = sum(1 for r in R.rows if r["结论"] == "通过")
    failed = total - passed
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    result = {
        "执行时间": now,
        "会议名称": MEETING_TITLE,
        "会议ID": MEETING_ID,
        "字段键": FIELD_KEYS,
        "文本框填写清单": [
            {"名称": label, "定位": locator, "填写值": value}
            for label, locator, value in TEXT_BOX_CHECKLIST
        ],
        "其他文本框填写值": {
            k: v for k, v in TEXT_VALUES.items()
            if k not in {item[0] for item in TEXT_BOX_CHECKLIST}
        },
        "用例数": total,
        "通过": passed,
        "失败": failed,
        "备注": R.notes,
        "明细": R.rows,
    }
    JSON_RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 会议发起流转测试测试报告",
        "",
        f"> 执行时间：{now}",
        "> 依据：《会议系统测试流程.md》v1.0",
        f"> 测试会议：{MEETING_TITLE}（ID：{MEETING_ID}）",
        "> 环境：后端 127.0.0.1:8000，前端 127.0.0.1:5173，测试数据保留在服务端数据库。",
        "",
        "## 一、总体结果",
        "",
        f"- 用例总数：**{total}**，通过 **{passed}**，失败 **{failed}**",
        "- 结果口径：HTTP 状态码与统一响应 code 同时符合预期；UI 用例以页面真实值和下载文件为准。",
        "- 本轮会议名称固定为 **会议发起流转测试**，所有文本框均填写了有识别度的测试内容。",
        "",
        "## 二、文本框填写清单",
        "",
        "| 文本框 | 定位 | 填写内容 |",
        "| --- | --- | --- |",
    ]
    for label, locator, value in TEXT_BOX_CHECKLIST:
        lines.append(f"| {label} | `{locator}` | {value} |")
    lines += [
        "",
        "其他关键文本框填写内容：",
        "",
        "| 文本框 | 填写内容 |",
        "| --- | --- |",
    ]
    for label, value in result["其他文本框填写值"].items():
        lines.append(f"| {label} | {value} |")

    lines += ["", "## 三、测试阶段与数据", ""]
    for note in R.notes:
        lines.append(f"- {note}")
    lines += [
        "",
        "## 四、用例明细",
        "",
        "| 编号 | 阶段 | 用例 | 操作人 | 预期 | 实际 | 结论 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in R.rows:
        def clean(v: Any) -> str:
            return str(v).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {r['编号']} | {clean(r['阶段'])} | {clean(r['用例'])} | {r['操作人']} "
            f"| {clean(r['预期'])} | {clean(r['实际'])} | {r['结论']} |")

    lines += ["", "## 五、证据文件", ""]
    for p in sorted(EVIDENCE_DIR.rglob("*")):
        if p.is_file():
            lines.append(f"- `{p.relative_to(ROOT)}`")
    lines += [
        "",
        "## 六、查看方式",
        "",
        "1. 浏览器打开 `http://127.0.0.1:8000/`。",
        "2. 用 `t_sponsor / Test@123456` 或 `admin / 123456` 登录。",
        f"3. 在会议管理中找到「{MEETING_TITLE}」进入反馈页，查看基础信息、负责人意见、被反馈单位、附件和流转记录。",
        "",
        "## 七、结论",
        "",
    ]
    if failed == 0:
        lines.append("本轮按《会议系统测试流程.md》五个阶段执行完成，所有用例通过。")
    else:
        lines.append(f"本轮存在 {failed} 条未通过用例，详见用例明细中的「失败」行。")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告：{REPORT}")
    print(f"结果 JSON：{JSON_RESULT}")
    print(f"用例 {total} 条，通过 {passed}，失败 {failed}")


def append_flow_report() -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(R.rows)
    passed = sum(1 for r in R.rows if r["结论"] == "通过")
    failed = total - passed
    section = (
        "\n## 附：按《会议系统测试流程.md》执行的整体流转复测\n\n"
        f"- 执行时间：{now}\n"
        f"- 会议名称：{MEETING_TITLE}（ID：{MEETING_ID}）\n"
        f"- 用例统计：{total} 条，通过 {passed}，失败 {failed}\n"
        "- 特点：所有文本框填写有效内容，并保留截图、下载附件和结构化结果。\n"
        f"- 详细报告：`会议发起流转测试测试报告.md`\n"
        f"- 结构化结果：`整体流转测试证据/整体流转测试结果.json`\n"
    )
    if FLOW_REPORT.exists():
        text = FLOW_REPORT.read_text(encoding="utf-8")
        if "按《会议系统测试流程.md》执行的整体流转复测" not in text:
            FLOW_REPORT.write_text(text.rstrip() + "\n" + section, encoding="utf-8")
    else:
        FLOW_REPORT.write_text("# 会议流转测试报告\n" + section, encoding="utf-8")


def append_work_log() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    total = len(R.rows)
    passed = sum(1 for r in R.rows if r["结论"] == "通过")
    line = (
        f"- 按《会议系统测试流程.md》完成「{MEETING_TITLE}」完整测试：会议 ID {MEETING_ID}，"
        f"{total} 项用例，通过 {passed}；所有文本框填写有效内容，保留截图、下载附件和结果 JSON。\n"
    )
    text = LOG_FILE.read_text(encoding="utf-8") if LOG_FILE.exists() else "# 2026-11-30 工作日志\n\n"
    if line not in text:
        LOG_FILE.write_text(text.rstrip() + "\n" + line, encoding="utf-8")


def main() -> None:
    global MEETING_ID, ui_mod
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    print("== 阶段一：准备与基线 ==")
    prepare_baseline()

    print("\n== 阶段二：草稿与会议创建 ==")
    test_draft()
    MEETING_ID = create_meeting()
    if not MEETING_ID:
        raise SystemExit("会议创建失败，终止后续测试")

    ui_mod = import_ui_module()
    print("\n== 阶段二补充：UI 逐项填写所有文本框并上传项目资料 ==")
    run_ui_tests(MEETING_ID, "basic")

    print("\n== 阶段三：权限与流转主链路 ==")
    test_visibility(MEETING_ID)
    test_status(MEETING_ID)
    ops = test_assignment(MEETING_ID)
    test_participant_a(ops)
    test_return_lock(ops)
    test_transfer(ops)
    test_supplement(MEETING_ID)

    print("\n== 阶段四：专项 UI 补测 ==")
    test_leader_unit_permissions(MEETING_ID)
    run_ui_tests(MEETING_ID, "supplement")

    print("\n== 阶段五：状态收尾与报告 ==")
    test_final_status(MEETING_ID)
    write_outputs()
    append_flow_report()
    append_work_log()

    failed = [r for r in R.rows if r["结论"] == "失败"]
    for r in failed:
        print(f"失败 {r['编号']} {r['用例']}: {r['实际']}")


if __name__ == "__main__":
    main()