"""BoardUI 原生重写第三批验证：会议列表 / 发起 / 反馈 三页。"""
from __future__ import annotations

import base64
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

import websocket

BASE = "http://127.0.0.1:8000"
CDP_PORT = 9343
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "native_batch3"
EVIDENCE.mkdir(parents=True, exist_ok=True)
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


class CDP:
    def __init__(self, ws_url: str) -> None:
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.seq = 0
        self.events: list[dict[str, Any]] = []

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
            self.events.append(msg)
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
        data = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True}, timeout=60)["data"]
        path = EVIDENCE / name
        path.write_bytes(base64.b64decode(data))
        return str(path)

    def runtime_errors(self) -> list[str]:
        return [e["params"]["exceptionDetails"].get("text", "")
                for e in self.events
                if e.get("method") == "Runtime.exceptionThrown" and "exceptionDetails" in e.get("params", {})]


def wait_for(cdp: CDP, expression: str, timeout: int = 20) -> Any:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = cdp.evaluate(expression)
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        if last:
            return last
        time.sleep(0.3)
    raise TimeoutError(f"等待失败: last={last}")


def click_text(cdp: CDP, text: str) -> bool:
    return cdp.evaluate(f"""
        (() => {{
          const btns = Array.from(document.querySelectorAll('button'));
          const q = {json.dumps(text)}.replace(/\\s/g,'');
          const b = btns.find(x => (x.innerText||'').replace(/\\s/g,'').includes(q));
          if (b) {{ b.click(); return true; }}
          return false;
        }})()
    """)


def insert(cdp: CDP, text: str) -> None:
    for ch in text:
        cdp.send("Input.insertText", {"text": ch})


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="native-batch3-"))
    chrome = subprocess.Popen([
        str(CHROME), "--headless=new", f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--disable-gpu", "--window-size=1600,1100", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp: CDP | None = None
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
        if not page:
            raise RuntimeError("未找到页面目标")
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
        click_text(cdp, "登录")
        time.sleep(3)
        results.append({"项目": "登录", "结果": "通过" if cdp.evaluate("location.pathname") != "/login" else "失败",
                        "说明": f"path={cdp.evaluate('location.pathname')}"})

        # 会议列表
        cdp.navigate(f"{BASE}/")
        time.sleep(2.5)
        body = cdp.evaluate("document.body.innerText") or ""
        cards = cdp.evaluate("document.querySelectorAll('.meeting-card').length")
        cdp.shot("01_list.png")
        results.append({"项目": "会议列表渲染", "结果": "通过" if "会议管理" in body and cards > 0 else "失败",
                        "说明": f"会议卡片={cards}, 含标题={'会议管理' in body}"})

        # 列表：详情弹窗
        detail_clicked = cdp.evaluate("""
            (()=>{ const b=document.querySelector('[aria-label="查看详情"]'); if(b){b.click();return true;} return false; })()
        """)
        time.sleep(1.5)
        detail_modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        cdp.shot("02_list_detail.png")
        results.append({"项目": "列表-详情弹窗", "结果": "通过" if (detail_clicked and detail_modal) else "失败",
                        "说明": f"点击={detail_clicked}, 弹窗={detail_modal}"})
        cdp.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        time.sleep(0.5)

        # 列表：流转会议弹窗
        cdp.navigate(f"{BASE}/")
        time.sleep(2)
        handover_clicked = cdp.evaluate("""
            (()=>{ const b=document.querySelector('[aria-label="流转会议"]'); if(b){b.click();return true;} return false; })()
        """)
        time.sleep(1.2)
        handover_modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        cdp.shot("03_list_handover.png")
        results.append({"项目": "列表-流转会议弹窗", "结果": "通过" if (handover_clicked and handover_modal) else "失败",
                        "说明": f"点击={handover_clicked}, 弹窗={handover_modal}"})

        # 发起会议页
        cdp.navigate(f"{BASE}/meetings/create")
        time.sleep(2.5)
        body = cdp.evaluate("document.body.innerText") or ""
        cdp.shot("04_create.png")
        results.append({"项目": "发起会议页渲染", "结果": "通过" if "发起会议" in body and "会议信息" in body else "失败",
                        "说明": f"含标题={'发起会议' in body}, 含会议信息={'会议信息' in body}"})

        # 发起页：填写会议名称、选择类别
        inputs = cdp.evaluate("Array.from(document.querySelectorAll('input')).map(i=>({type:i.type,ph:i.placeholder,aria:i.getAttribute('aria-label')}))")
        name_filled = cdp.evaluate("""
            (()=>{ const i=document.querySelector('input[aria-label="会议名称"]'); if(i){i.focus();return true;} return false; })()
        """)
        if name_filled:
            insert(cdp, "原生重写验证会议")
        time.sleep(0.3)
        name_val = cdp.evaluate("document.querySelector('input[aria-label=会议名称]')?.value || ''")
        results.append({"项目": "发起页-名称输入", "结果": "通过" if name_val == "原生重写验证会议" else "失败",
                        "说明": f"值={name_val}, 输入框数={len(inputs)}"})

        # 发起页：类别下拉
        cat_clicked = cdp.evaluate("""
            (()=>{ const t=document.querySelector('[aria-label="会议类别"]'); if(t){t.click();return true;} return false; })()
        """)
        time.sleep(0.6)
        cdp.shot("05_create_category.png")
        results.append({"项目": "发起页-类别下拉", "结果": "通过" if cat_clicked else "失败", "说明": f"点击={cat_clicked}"})

        # 反馈页（会议 id=1）
        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2.5)
        body = cdp.evaluate("document.body.innerText") or ""
        sections = cdp.evaluate("document.querySelectorAll('.native-feedback-section').length")
        cdp.shot("06_feedback.png")
        results.append({"项目": "反馈页渲染", "结果": "通过" if "会议反馈" in body and sections >= 2 else "失败",
                        "说明": f"分区数={sections}, 含标题={'会议反馈' in body}, 正文长度={len(body)}"})

        # 反馈页：添加负责人意见弹窗
        add_clicked = click_text(cdp, "添加")
        time.sleep(1.2)
        modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        cdp.shot("07_feedback_add.png")
        results.append({"项目": "反馈页-意见弹窗", "结果": "通过" if (add_clicked and modal) else "失败",
                        "说明": f"点击={add_clicked}, 弹窗={modal}"})

        # 运行时错误汇总
        errors = cdp.runtime_errors()
        results.append({"项目": "运行时错误", "结果": "通过" if not errors else "有错误",
                        "说明": f"错误数={len(errors)}" + (f": {errors[:3]}" if errors else "")})

        (EVIDENCE / "result.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        for r in results:
            print(f"[{r['结果']}] {r['项目']} — {r['说明']}")
    finally:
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


if __name__ == "__main__":
    main()
