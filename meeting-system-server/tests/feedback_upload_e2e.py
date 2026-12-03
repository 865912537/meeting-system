"""端到端验证：新建负责人意见时暂存附件 → 点保存 → 附件随意见一并上传。测试后清理数据。"""
from __future__ import annotations

import base64
import json
import sqlite3
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

import websocket

from pdf_fixture import write_pdf

BASE = "http://127.0.0.1:8000"
CDP_PORT = 9347
ROOT = Path(r"D:\开发\workbuddy_会议系统")
DB = ROOT / "meeting-system-server" / "meeting_system.db"
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "feedback_ux_fix"
EVIDENCE.mkdir(parents=True, exist_ok=True)
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
TITLE = "E2E_OneClickSave_Attachment"
PDF_PATH = EVIDENCE / "e2e_fixture.pdf"


class CDP:
    def __init__(self, ws_url: str) -> None:
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.seq = 0

    def send(self, method: str, params: dict[str, Any] | None = None, timeout: int = 30) -> dict[str, Any]:
        self.seq += 1
        mid = self.seq
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        deadline = time.time() + timeout
        while time.time() < deadline:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method} failed: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(f"CDP timeout: {method}")

    def evaluate(self, expression: str) -> Any:
        result = self.send("Runtime.evaluate", {
            "expression": expression, "returnByValue": True,
            "awaitPromise": True, "userGesture": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(json.dumps(result["exceptionDetails"], ensure_ascii=False))
        return result.get("result", {}).get("value")

    def navigate(self, url: str) -> None:
        self.send("Page.navigate", {"url": url})

    def shot(self, name: str) -> str:
        data = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False}, timeout=60)["data"]
        path = EVIDENCE / name
        path.write_bytes(base64.b64decode(data))
        return str(path)


def insert(cdp: CDP, text: str) -> None:
    for ch in text:
        cdp.send("Input.insertText", {"text": ch})


def db_counts() -> tuple[int, int]:
    c = sqlite3.connect(DB)
    try:
        leaders = c.execute("select count(*) from leader_opinions").fetchone()[0]
        atts = c.execute("select count(*) from attachments").fetchone()[0]
        return leaders, atts
    finally:
        c.close()


def main() -> None:
    write_pdf(PDF_PATH, TITLE, ["one-click save with attachment"])
    before = db_counts()
    print(f"基线: leader={before[0]}, attachments={before[1]}")

    profile = Path(tempfile.mkdtemp(prefix="feedback-e2e-"))
    chrome = subprocess.Popen([
        str(CHROME), "--headless=new", f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--disable-gpu", "--window-size=1600,1100", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp: CDP | None = None
    created_id: int | None = None
    try:
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=1) as resp:
                    json.load(resp)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.25)
        else:
            raise RuntimeError("Chrome DevTools 未启动")
        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=3) as resp:
            targets = json.load(resp)
        page = next((t for t in targets if t.get("type") == "page"), None)
        cdp = CDP(page["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1600, "height": 1100, "deviceScaleFactor": 1, "mobile": False,
        })

        # 登录
        cdp.navigate(f"{BASE}/login")
        time.sleep(2)
        cdp.evaluate("document.querySelectorAll('input')[0].focus()")
        insert(cdp, "admin")
        cdp.evaluate("document.querySelectorAll('input')[1].focus()")
        insert(cdp, "123456")
        time.sleep(0.3)
        cdp.evaluate("""
            (()=>{const b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').replace(/\\s/g,'').includes('登录'));if(b)b.click();})()
        """)
        time.sleep(3)

        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2.5)

        # 打开新建负责人意见弹窗
        cdp.evaluate("""
            (()=>{const all=Array.from(document.querySelectorAll('button')).filter(x=>x.innerText.replace(/\\s/g,'')==='添加');if(all[0])all[0].click();})()
        """)
        time.sleep(1.2)

        # 填审查意见
        cdp.evaluate("(()=>{const t=document.querySelector('[role=dialog] textarea');if(t){t.focus();return true}return false})()")
        insert(cdp, TITLE)

        # 用 CDP 设置 file input（暂存模式）
        cdp.send("DOM.enable")
        cdp.send("DOM.getDocument", {"depth": -1})
        # 用 Runtime.evaluate 直接拿到文件输入框的 objectId，避免 nodeId 上下文失效
        res = cdp.send("Runtime.evaluate", {
            "expression": "document.querySelector('[role=dialog] input[type=file]')",
        })
        object_id = res.get("result", {}).get("objectId")
        if not object_id:
            raise RuntimeError("未找到弹窗内文件输入框")
        cdp.send("DOM.setFileInputFiles", {"objectId": object_id, "files": [str(PDF_PATH)]})
        time.sleep(1.0)

        pending = cdp.evaluate("""
            (()=>{const d=document.querySelector('[role=dialog]');return {
              pendingTag:!!d.querySelector('.native-pending-tag'),
              text:d.innerText.includes('待上传'),
              fileInputCount:d.querySelectorAll('input[type=file]').length};})()
        """)
        print(f"暂存状态: {json.dumps(pending, ensure_ascii=False)}")
        cdp.shot("03_pending_attachment.png")

        # 点保存（一次完成）
        cdp.evaluate("""
            (()=>{const d=document.querySelector('[role=dialog]');
              const b=Array.from(d.querySelectorAll('button')).find(x=>x.innerText.replace(/\\s/g,'')==='保存');if(b)b.click();})()
        """)
        time.sleep(3)
        cdp.shot("04_after_save.png")

        after = db_counts()
        print(f"保存后: leader={after[0]}, attachments={after[1]}")

        c = sqlite3.connect(DB)
        try:
            row = c.execute("select id from leader_opinions where content=? order by id desc limit 1", (TITLE,)).fetchone()
            if row:
                created_id = row[0]
                atts = c.execute("select file_name from attachments where related_type='leader_opinion' and related_id=?", (created_id,)).fetchall()
                print(f"新建意见 id={created_id}, 附件={atts}")
            else:
                print("未找到新建意见")
        finally:
            c.close()

        ok = (after[0] > before[0]) and (after[1] > before[1]) and created_id is not None
        print(f"端到端结果: {'通过' if ok else '失败'}")
    finally:
        # 清理测试数据
        c = sqlite3.connect(DB)
        try:
            if created_id:
                c.execute("delete from attachments where related_type='leader_opinion' and related_id=?", (created_id,))
                c.execute("delete from leader_opinions where id=?", (created_id,))
                c.commit()
                print(f"已清理测试意见 id={created_id} 及其附件")
        finally:
            c.close()
        if cdp:
            try:
                cdp.ws.close()
            except Exception:  # noqa: BLE001
                pass
        chrome.terminate()
        try:
            chrome.wait(timeout=5)
        except Exception:  # noqa: BLE001
            chrome.kill()
        final = db_counts()
        print(f"清理后: leader={final[0]}, attachments={final[1]}（应等于基线）")


if __name__ == "__main__":
    main()
