"""验证一次选择多个文件后，前端是否逐个上传、页面是否显示、下载是否有效。"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

import requests

from pdf_fixture import validate_download, write_pdf

ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE_DIR = ROOT / "多文件上传测试证据"
DOWNLOAD_DIR = EVIDENCE_DIR / "下载"
MEETING_ID = 5
PROJECT_ID = 4
CDP_PORT = 9340
BASE_WEB = "http://127.0.0.1:5173"
BASE_API = "http://127.0.0.1:8000/api/v1"

spec = importlib.util.spec_from_file_location(
    "ui", ROOT / "meeting-system-server" / "tests" / "ui_supplement_test.py"
)
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)
ui.CDP_PORT = CDP_PORT
ui.EVIDENCE_DIR = EVIDENCE_DIR
ui.DOWNLOAD_DIR = DOWNLOAD_DIR

results: list[dict[str, Any]] = []


def record(no: str, title: str, expected: str, actual: str, ok: bool) -> None:
    results.append({
        "编号": no, "用例": title, "预期": expected, "实际": actual,
        "结论": "通过" if ok else "失败",
    })
    print(f"{no} {title}: {'通过' if ok else '失败'} | {actual}", flush=True)


def admin_headers() -> dict[str, str]:
    session = requests.Session()
    resp = session.post(BASE_API + "/auth/login", json={"username": "admin", "password": "123456"})
    resp.raise_for_status()
    return {"Authorization": "Bearer " + resp.json()["data"]["access_token"]}


def main() -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for old in DOWNLOAD_DIR.glob("*"):
        if old.is_file():
            old.unlink()

    files = [
        write_pdf(EVIDENCE_DIR / "多文件上传-01.pdf", "Multi Upload 01", [
            "This is the first file selected in one upload action.",
            "Valid PDF 1.4 structure.",
        ]),
        write_pdf(EVIDENCE_DIR / "多文件上传-02.pdf", "Multi Upload 02", [
            "This is the second file selected in one upload action.",
            "Valid PDF 1.4 structure.",
        ]),
    ]

    profile = Path(tempfile.mkdtemp(prefix="meeting-multi-upload-"))
    chrome = subprocess.Popen([
        str(ui.CHROME), "--headless=new",
        f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}",
        "--no-first-run", "--no-default-browser-check", "--disable-gpu",
        "--window-size=1600,1200", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp: ui.CDP | None = None
    browser: ui.CDP | None = None
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=1) as resp:
                    version = json.load(resp)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.25)
        else:
            raise RuntimeError("Chrome DevTools 未启动")
        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=3) as resp:
            targets = json.load(resp)
        page_target = next(t for t in targets if t.get("type") == "page")

        browser = ui.CDP(version["webSocketDebuggerUrl"])
        cdp = ui.CDP(page_target["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("DOM.enable")
        browser.send("Browser.setDownloadBehavior", {
            "behavior": "allow", "downloadPath": str(DOWNLOAD_DIR), "eventsEnabled": True,
        })
        cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1600, "height": 1200, "deviceScaleFactor": 1, "mobile": False,
        })

        ui.login(cdp)
        record("MUL-01", "浏览器登录系统", "登录成功", "已登录", True)

        cdp.navigate(f"{BASE_WEB}/meetings/{MEETING_ID}/edit")
        ui.wait_for(cdp, "document.body.innerText.includes('项目资料')", timeout=25, description="编辑页加载")
        time.sleep(1)
        ui.mark_file_input(cdp, "multi-upload", "项目资料", "上传附件")
        multiple = cdp.evaluate(
            "document.querySelector('input[type=file][data-ui-test=\"multi-upload\"]')?.multiple === true"
        )
        record("MUL-02", "文件输入框开启 multiple", "input.multiple=true", str(multiple), bool(multiple))

        doc = cdp.send("DOM.getDocument", {"depth": -1})
        node = cdp.send("DOM.querySelector", {
            "nodeId": doc["root"]["nodeId"],
            "selector": 'input[type=file][data-ui-test="multi-upload"]',
        })
        if not node.get("nodeId"):
            raise RuntimeError("未找到多文件输入框")
        cdp.send("DOM.setFileInputFiles", {
            "files": [str(f) for f in files], "nodeId": node["nodeId"],
        })
        ui.wait_for(
            cdp,
            "document.body.innerText.includes('多文件上传-01.pdf') && "
            "document.body.innerText.includes('多文件上传-02.pdf')",
            timeout=35, description="两个文件同时出现在附件列表",
        )
        time.sleep(1)
        body = cdp.evaluate("document.body.innerText")
        both_shown = all(f.name in body for f in files)
        record("MUL-03", "一次选择两个文件后页面显示全部", "两个文件名均出现在附件列表",
               "均已显示" if both_shown else "显示不完整", both_shown)

        headers = admin_headers()
        listed = requests.get(
            BASE_API + "/attachments",
            params={"related_type": "project_info", "related_id": PROJECT_ID,
                    "field_key": "project_docs"},
            headers=headers, timeout=15,
        ).json()["data"]["items"]
        names = [a["file_name"] for a in listed]
        api_ok = all(f.name in names for f in files)
        record("MUL-04", "接口核对两个附件均已入库", "两个文件名均可查到",
               f"附件总数 {len(names)}", api_ok)

        cdp.navigate(f"{BASE_WEB}/meetings/{MEETING_ID}/feedback")
        ui.wait_for(cdp, "document.body.innerText.includes('多文件上传-01.pdf')", timeout=25,
                    description="反馈页加载")
        time.sleep(0.8)
        shot = cdp.screenshot("01-反馈页-多文件附件显示.png")

        for idx, source in enumerate(files, start=5):
            ui.click_download_link(cdp, source.name, source.name)
            downloaded = ui.wait_download(source.name)
            valid, reason = validate_download(downloaded, source)
            record(f"MUL-{idx:02d}", f"UI 下载 {source.name}",
                   "合法 PDF 且与源文件字节一致", reason, valid)

        report = {
            "执行时间": time.strftime("%Y-%m-%d %H:%M:%S"),
            "会议": MEETING_ID,
            "用例数": len(results),
            "通过": sum(1 for r in results if r["结论"] == "通过"),
            "失败": sum(1 for r in results if r["结论"] == "失败"),
            "明细": results,
            "截图": str(shot),
        }
        (EVIDENCE_DIR / "多文件上传测试结果.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n用例 {report['用例数']} 条，通过 {report['通过']}，失败 {report['失败']}", flush=True)
    finally:
        if cdp:
            try:
                cdp.ws.close()
            except Exception:  # noqa: BLE001
                pass
        if browser:
            try:
                browser.ws.close()
            except Exception:  # noqa: BLE001
                pass
        chrome.terminate()
        chrome.wait(timeout=10)


if __name__ == "__main__":
    main()
