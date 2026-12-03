"""验证反馈页操作列：提交按钮改中文"提交" + 操作列不拥挤。"""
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
CDP_PORT = 9348
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "feedback_action_col_fix"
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


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="feedback-action-col-"))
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

        # 反馈页
        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2.5)

        # 检查操作列：所有按钮文字 + 最后一列宽度 + 是否换行
        col_info = cdp.evaluate("""
            (()=>{
              const table=document.querySelector('.native-opinion-table[aria-label="参会人审查意见"]')
                        || document.querySelector('.native-opinion-table');
              if(!table) return {ok:false,reason:'no-table'};
              const rows=Array.from(table.querySelectorAll('tbody tr'));
              const out=[];
              for(const r of rows){
                const cells=r.querySelectorAll('td');
                const last=cells[cells.length-1];
                if(!last) continue;
                const acts=Array.from(last.querySelectorAll('button')).map(b=>({
                  text:(b.innerText||'').trim(), label:b.getAttribute('aria-label')||''
                }));
                const rb=last.getBoundingClientRect();
                const btns=Array.from(last.querySelectorAll('button')).map(b=>b.getBoundingClientRect());
                // 按钮是否分散在多行（以第一个按钮 top 为基准）
                const tops=Array.from(new Set(btns.map(b=>Math.round(b.top))));
                out.push({width:Math.round(rb.width), actions:acts, buttonRows:tops.length});
              }
              return {ok:true, rows:out};
            })()
        """)
        print("操作列信息:", json.dumps(col_info, ensure_ascii=False))

        # 断言：存在"提交"文字按钮（非纯图标）
        has_submit_text = any(
            any(a["text"] == "提交" for a in row["actions"])
            for row in col_info.get("rows", [])
        )
        results.append({
            "项": "提交按钮改为中文'提交'",
            "结果": "PASS" if has_submit_text else "FAIL",
            "说明": "找到文字为'提交'的按钮" if has_submit_text else "未找到文字'提交'按钮",
        })

        # 断言：操作列有足够宽度（>=180）
        widths = [row["width"] for row in col_info.get("rows", [])]
        min_w = min(widths) if widths else 0
        results.append({
            "项": "操作列加宽避免拥挤",
            "结果": "PASS" if min_w >= 180 else "FAIL",
            "说明": f"操作列最小宽度={min_w}px",
        })

        cdp.shot("01_action_col.png")

        # 检查运行时错误
        errs = cdp.runtime_errors()
        results.append({
            "项": "无运行时错误",
            "结果": "PASS" if not errs else "FAIL",
            "说明": "; ".join(errs[:3]) if errs else "0 个错误",
        })

        print("\n=== 验证结果 ===")
        for r in results:
            print(f"[{r['结果']}] {r['项']}: {r['说明']}")
        print(f"截图: {EVIDENCE / '01_action_col.png'}")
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
