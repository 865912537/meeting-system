"""验证下拉面板 Portal 定位（紧贴触发器）与 toast 顶部位置。"""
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
CDP_PORT = 9345
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "dropdown_toast_fix"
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
        data = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False}, timeout=60)["data"]
        path = EVIDENCE / name
        path.write_bytes(base64.b64decode(data))
        return str(path)

    def runtime_errors(self) -> list[str]:
        return [e["params"]["exceptionDetails"].get("text", "")
                for e in self.events
                if e.get("method") == "Runtime.exceptionThrown" and "exceptionDetails" in e.get("params", {})]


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


def panel_geometry(cdp: CDP) -> dict[str, Any]:
    """返回当前打开的下拉面板与其触发器的几何关系。"""
    return cdp.evaluate("""
        (() => {
          const panels = Array.from(document.querySelectorAll('.native-select-panel'));
          const panel = panels[panels.length - 1];
          const t = Array.from(document.querySelectorAll('[aria-expanded="true"]')).pop();
          if (!panel || !t) return {ok:false, panel:!!panel, trigger:!!t};
          const p = panel.getBoundingClientRect();
          const r = t.getBoundingClientRect();
          return {
            ok: true,
            dx: Math.round(p.left - r.left),
            dy: Math.round((p.top >= r.bottom - 1) ? p.top - r.bottom : p.bottom - r.top),
            panelTop: Math.round(p.top), panelLeft: Math.round(p.left),
            triggerTop: Math.round(r.top), triggerLeft: Math.round(r.left),
            inBody: panel.parentElement === document.body,
            h: Math.round(p.height),
          };
        })()
    """)


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="dropdown-fix-"))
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

        # 场景1：列表 → 流转会议弹窗 → 接收人下拉（UserSelect）
        cdp.navigate(f"{BASE}/")
        time.sleep(2.5)
        cdp.evaluate("(()=>{const b=document.querySelector('[aria-label=\"流转会议\"]');if(b)b.click();})()")
        time.sleep(1.2)
        cdp.evaluate("""
            (()=>{
              const d=document.querySelector('[role=dialog]');
              const t=d&&d.querySelector('[aria-haspopup=listbox]');
              if(t)t.click();
            })()
        """)
        time.sleep(0.8)
        g1 = panel_geometry(cdp)
        cdp.shot("01_handover_receiver.png")
        ok1 = g1.get("ok") and abs(g1.get("dx", 999)) < 12 and abs(g1.get("dy", 999)) < 40 and g1.get("inBody")
        results.append({"项目": "流转弹窗-接收人下拉定位", "结果": "通过" if ok1 else "失败",
                        "说明": json.dumps(g1, ensure_ascii=False)})

        # 场景2：反馈页 → 编辑负责人意见 → 审查单位下拉（DeptSelect）
        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2.5)
        # 直接用 feedback 页第一个"编辑"按钮打开负责人意见弹窗
        cdp.evaluate("(()=>{const b=document.querySelector('button[aria-label=\"编辑\"]');if(b)b.click();})()")
        time.sleep(1.2)
        modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        # 审查单位下拉是 tree
        cdp.evaluate("""
            (()=>{
              const d=document.querySelector('[role=dialog]');
              const t=d&&d.querySelector('[aria-haspopup=tree]');
              if(t)t.click();
            })()
        """)
        time.sleep(0.8)
        g2 = panel_geometry(cdp)
        cdp.shot("02_feedback_reviewunit.png")
        ok2 = g2.get("ok") and abs(g2.get("dx", 999)) < 12 and abs(g2.get("dy", 999)) < 40 and g2.get("inBody")
        results.append({"项目": "反馈弹窗-审查单位下拉定位", "结果": "通过" if ok2 else "失败",
                        "说明": f"弹窗={modal} " + json.dumps(g2, ensure_ascii=False)})

        # 场景3：toast 位置 —— 触发一个校验错误提示（发起页点提交）
        cdp.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        time.sleep(0.3)
        cdp.navigate(f"{BASE}/meetings/create")
        time.sleep(2.5)
        click_text(cdp, "提交")
        time.sleep(1.0)
        toast_pos = cdp.evaluate("""
            (()=>{
              const region=document.querySelector('[role=region][aria-live]');
              const card=region&&region.querySelector('[role=status],[role=alert],li,div');
              const el=card||region;
              if(!el) return {ok:false, reason:'no-toast'};
              const r=el.getBoundingClientRect();
              return {ok:true, top:Math.round(r.top), left:Math.round(r.left),
                      vh:window.innerHeight, vw:window.innerWidth,
                      text:(region?region.innerText:'').slice(0,80)};
            })()
        """)
        cdp.shot("03_toast_top.png")
        ok3 = toast_pos.get("ok") and toast_pos.get("top", 9999) < toast_pos.get("vh", 0) / 2
        results.append({"项目": "toast 顶部位置", "结果": "通过" if ok3 else "失败",
                        "说明": json.dumps(toast_pos, ensure_ascii=False)})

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
