"""验证 4 项修复：通知已读持久化 / 移交接收人可搜索选择 / 卡片多余标签移除 / 标签与按钮配色。"""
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
CDP_PORT = 9355
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "card_notification_fix"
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
        data = self.send("Page.captureScreenshot", {
            "format": "png", "captureBeyondViewport": False,
        }, timeout=60)["data"]
        path = EVIDENCE / name
        path.write_bytes(base64.b64decode(data))
        return str(path)

    def click_xy(self, x: float, y: float) -> None:
        for t in ("mousePressed", "mouseReleased"):
            self.send("Input.dispatchMouseEvent", {
                "type": t, "x": x, "y": y, "button": "left", "clickCount": 1,
            })
            time.sleep(0.05)

    def click_sel(self, selector: str) -> bool:
        rect = self.evaluate(f"""
            (() => {{ const el = document.querySelector({json.dumps(selector)});
              if (!el) return null; const r = el.getBoundingClientRect();
              return {{x:r.left+r.width/2, y:r.top+r.height/2}}; }})()
        """)
        if not rect:
            return False
        self.click_xy(rect["x"], rect["y"])
        return True

    def runtime_errors(self) -> list[str]:
        return [e["params"]["exceptionDetails"].get("text", "")
                for e in self.events
                if e.get("method") == "Runtime.exceptionThrown" and "exceptionDetails" in e.get("params", {})]


def insert(cdp: CDP, text: str) -> None:
    for ch in text:
        cdp.send("Input.insertText", {"text": ch})


def click_text(cdp: CDP, text: str) -> bool:
    return cdp.evaluate(f"""
        (() => {{
          const q = {json.dumps(text)}.replace(/\\s/g,'');
          const els = Array.from(document.querySelectorAll('button,a'));
          const b = els.find(x => (x.innerText||'').replace(/\\s/g,'').includes(q));
          if (b) {{ b.click(); return true; }}
          return false;
        }})()
    """)


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="card-fix-"))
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

        cdp.navigate(f"{BASE}/login")
        time.sleep(2)
        cdp.evaluate("document.querySelectorAll('input')[0].focus()")
        insert(cdp, "admin")
        cdp.evaluate("document.querySelectorAll('input')[1].focus()")
        insert(cdp, "123456")
        time.sleep(0.3)
        click_text(cdp, "登录")
        time.sleep(3)
        cdp.navigate(BASE)
        time.sleep(2.5)

        # 1) 通知已读持久化
        cdp.click_sel('button[aria-label="通知"]')
        time.sleep(1)
        before = cdp.evaluate("document.querySelector('.notification-unread')?.innerText")
        cdp.click_sel('.notification-read-all')
        time.sleep(0.5)
        after = cdp.evaluate("document.querySelector('.notification-unread')?.innerText")
        cdp.click_sel('.notification-drawer button[aria-label="关闭"]') if cdp.evaluate("!!document.querySelector('.notification-drawer button[aria-label=\"关闭\"]')") else None
        cdp.evaluate("(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.innerText.trim()==='关闭');if(b)b.click();})()")
        time.sleep(0.6)
        cdp.click_sel('button[aria-label="通知"]')
        time.sleep(1)
        reopened = cdp.evaluate("document.querySelector('.notification-unread')?.innerText")
        label = cdp.evaluate("document.querySelector('.notification-read-all')?.innerText")
        cdp.shot("01_notification_read.png")
        ok_notify = all("0 条未读" in str(v) for v in (after, reopened)) and "已全部读完" in str(label)
        results.append({"项": "通知标记全部已读持久化", "结果": "PASS" if ok_notify else "FAIL",
                        "说明": json.dumps({"before": before, "after": after, "reopened": reopened, "label": label}, ensure_ascii=False)})
        cdp.evaluate("(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.innerText.trim()==='关闭');if(b)b.click();})()")
        time.sleep(0.6)

        # 2) 卡片多余标签移除
        card = cdp.evaluate("""
            (()=>{const c=document.querySelector('.meeting-card');
              if(!c) return {ok:false};
              const tags=Array.from(c.querySelectorAll('.card-tag')).map(x=>x.innerText);
              return {ok:true, tags, text:c.innerText};})()
        """)
        no_extra = card.get("ok") and "自定义基础数据" not in card.get("text", "") and not card.get("tags")
        results.append({"项": "会议卡片移除类别/部门标签", "结果": "PASS" if no_extra else "FAIL",
                        "说明": json.dumps(card, ensure_ascii=False)})

        # 3) 移交接收人可搜索和选择
        cdp.click_sel('button[aria-label="流转会议"]')
        time.sleep(1.2)
        dialog_open = cdp.evaluate("!!document.querySelector('[role=\"dialog\"]')")
        cdp.click_sel('[role="dialog"] .native-select-trigger')
        time.sleep(0.8)
        panel = cdp.evaluate("""
            (()=>{const p=document.querySelector('.native-select-panel');
              if(!p) return {ok:false};
              const dlg=p.closest('[role="dialog"]');
              return {ok:true, inDialog:!!dlg, position:getComputedStyle(p).position,
                      options:p.querySelectorAll('.native-select-option').length,
                      focused:document.activeElement?.className||''};})()
        """)
        cdp.click_sel('.native-select-panel .native-select-search')
        insert(cdp, "测试")
        time.sleep(0.8)
        filtered = cdp.evaluate("""
            (()=>{const p=document.querySelector('.native-select-panel');
              return p ? Array.from(p.querySelectorAll('.native-select-option')).map(x=>x.innerText) : [];})()
        """)
        option_rect = cdp.evaluate("""
            (()=>{const o=document.querySelector('.native-select-panel .native-select-option');
              if(!o) return null; const r=o.getBoundingClientRect();
              return {x:r.left+Math.min(60,r.width/2), y:r.top+r.height/2};})()
        """)
        if option_rect:
            cdp.click_xy(option_rect["x"], option_rect["y"])
        time.sleep(0.6)
        selected = cdp.evaluate("""
            (()=>{const d=document.querySelector('[role="dialog"]');
              if(!d) return {open:false};
              return {open:true, value:d.querySelector('.native-select-values')?.innerText||'',
                      stillDialog:!!d.querySelector('.native-select-trigger')};})()
        """)
        cdp.shot("02_handover_select.png")
        ok_select = bool(dialog_open and panel.get("inDialog") and panel.get("position") == "absolute"
                         and filtered and selected.get("open") and selected.get("value"))
        results.append({"项": "移交接收人搜索与选择", "结果": "PASS" if ok_select else "FAIL",
                        "说明": json.dumps({"panel": panel, "filtered": filtered, "selected": selected}, ensure_ascii=False)})
        cdp.evaluate("(()=>{const b=[...document.querySelectorAll('[role=\"dialog\"] button')].find(x=>x.innerText.trim()==='取消');if(b)b.click();})()")
        time.sleep(0.6)

        # 4) 标签与按钮配色
        colors = cdp.evaluate("""
            (()=>{const c=document.querySelector('.meeting-card');
              if(!c) return {};
              const g=(s)=>{const e=c.querySelector(s);return e?getComputedStyle(e).color:null;};
              return {signature:g('.sig-summary-trigger .chip, .sig-summary-trigger span'),
                      transfer:g('.card-action-transfer'), view:g('.card-action-view'),
                      feedback:g('.card-action-feedback'), edit:g('.card-action-edit'),
                      delete:g('.card-action-delete')};})()
        """)
        cdp.shot("03_card_colors.png")
        ok_colors = sum(1 for v in colors.values() if v) >= 3 and len(set(v for v in colors.values() if v)) >= 3
        results.append({"项": "卡片标签与操作按钮配色", "结果": "PASS" if ok_colors else "FAIL",
                        "说明": json.dumps(colors, ensure_ascii=False)})

        errors = cdp.runtime_errors()
        print(json.dumps(results, ensure_ascii=False, indent=2))
        print("运行时错误:", errors)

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
