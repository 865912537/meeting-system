"""验证日期控件单边框 + 指派参会人员部门/人员树状下拉。"""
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
CDP_PORT = 9356
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "datetime_assign_tree"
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
    profile = Path(tempfile.mkdtemp(prefix="date-tree-"))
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

        # 1) 日期控件单边框
        cdp.navigate(f"{BASE}/meetings/create")
        time.sleep(2.5)
        border = cdp.evaluate("""
            (()=>{const root=document.querySelector('.dtp-root.native-date-input');
              if(!root) return {ok:false};
              const t=root.querySelector('.dtp-trigger');
              const rs=getComputedStyle(root), ts=getComputedStyle(t);
              return {ok:true, rootBorder:rs.borderTopWidth, rootPadding:rs.paddingLeft,
                      rootBg:rs.backgroundColor, rootShadow:rs.boxShadow,
                      triggerBorder:ts.borderTopWidth, text:t.innerText};})()
        """)
        cdp.shot("01_datetime_single_border.png")
        ok_border = bool(border.get("ok") and border.get("rootBorder") in ("0px", "")
                         and border.get("triggerBorder") == "1px")
        results.append({"项": "日期控件单边框", "结果": "PASS" if ok_border else "FAIL",
                        "说明": json.dumps(border, ensure_ascii=False)})

        # 2) 指派部门/人员树
        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2.5)
        clicked = click_text(cdp, "指派")
        if not clicked:
            clicked = click_text(cdp, "重新指派")
        time.sleep(1.2)
        cdp.click_sel('.assign-tree-modal .native-select-trigger')
        time.sleep(1.2)
        panel = cdp.evaluate("""
            (()=>{const p=document.querySelector('.assign-tree-modal .native-select-panel');
              if(!p) return {ok:false};
              const dlg=p.closest('[role="dialog"]');
              const rows=Array.from(p.querySelectorAll('.native-tree-row'));
              return {ok:true, inDialog:!!dlg, position:getComputedStyle(p).position,
                      rows:rows.length, sample:rows.slice(0,6).map(x=>x.innerText.trim()),
                      focused:document.activeElement?.className||''};})()
        """)
        cdp.shot("02_assign_tree_panel.png")

        # 搜索人员
        cdp.click_sel('.assign-tree-modal .native-select-search')
        insert(cdp, "测试1")
        time.sleep(0.8)
        searched = cdp.evaluate("""
            (()=>{const p=document.querySelector('.assign-tree-modal .native-select-panel');
              return p ? Array.from(p.querySelectorAll('.native-tree-row')).map(x=>x.innerText.trim()) : [];})()
        """)
        # 清空搜索后勾选一个部门节点和一个人员节点
        cdp.click_sel('.assign-tree-modal .native-select-search')
        cdp.evaluate("document.querySelector('.assign-tree-modal .native-select-search')?.select()")
        cdp.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8})
        cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8})
        time.sleep(0.8)
        dept_target = cdp.evaluate("""
            (()=>{const rows=Array.from(document.querySelectorAll('.assign-tree-modal .native-tree-row'));
              const row=rows.find(r=>{const t=r.querySelector('.native-tree-title')?.innerText||'';
                return !t.includes('（') && r.querySelector('label');});
              if(!row) return null; const l=row.querySelector('label'); const r=l.getBoundingClientRect();
              return {label:row.innerText.trim(), x:r.left+r.width/2, y:r.top+r.height/2};})()
        """)
        if dept_target:
            cdp.click_xy(dept_target["x"], dept_target["y"])
        time.sleep(0.7)
        after_dept = cdp.evaluate("document.querySelector('.assign-tree-modal .native-select-values')?.innerText || ''")
        cdp.click_sel('.assign-tree-modal .native-select-search')
        cdp.evaluate("document.querySelector('.assign-tree-modal .native-select-search')?.select()")
        cdp.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8})
        cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8})
        insert(cdp, "测试1")
        time.sleep(0.8)
        user_target = cdp.evaluate("""
            (()=>{const rows=Array.from(document.querySelectorAll('.assign-tree-modal .native-tree-row'));
              const row=rows.find(r=>(r.querySelector('.native-tree-title')?.innerText||'').includes('测试1'));
              if(!row) return null; const l=row.querySelector('label'); if(!l) return null;
              const r=l.getBoundingClientRect();
              return {label:row.innerText.trim(), x:r.left+r.width/2, y:r.top+r.height/2};})()
        """)
        if user_target:
            cdp.click_xy(user_target["x"], user_target["y"])
        time.sleep(0.7)
        after_user = cdp.evaluate("document.querySelector('.assign-tree-modal .native-select-values')?.innerText || ''")
        cdp.shot("03_assign_tree_selected.png")
        ok_tree = bool(panel.get("ok") and panel.get("inDialog")
                       and panel.get("position") == "absolute" and panel.get("rows", 0) > 0
                       and searched and after_dept and after_user)
        results.append({"项": "指派部门/人员树状下拉", "结果": "PASS" if ok_tree else "FAIL",
                        "说明": json.dumps({"panel": panel, "searched": searched[:6],
                                           "dept": dept_target, "afterDept": after_dept[:120],
                                           "user": user_target, "afterUser": after_user[:120]}, ensure_ascii=False)})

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
