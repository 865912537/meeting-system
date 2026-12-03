"""BoardUI 迁移验证：登录页 / 登录后布局 / 会议列表 渲染与控制台错误检查。"""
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

BASE = "http://127.0.0.1:5173"
CDP_PORT = 9341
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据"
EVIDENCE.mkdir(exist_ok=True)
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


def wait_for(cdp: CDP, expression: str, description: str, timeout: int = 20) -> Any:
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
    raise TimeoutError(f"等待失败: {description}, last={last}")


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="boardui-check-"))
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
                    version = json.load(resp)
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

        # 1. 登录页
        cdp.navigate(f"{BASE}/login")
        time.sleep(3)
        title = wait_for(cdp, "document.title", "页面标题")
        body_text = cdp.evaluate("document.body.innerText")
        login_ok = "会议系统" in (body_text or "") and ("登录" in (body_text or ""))
        cdp.shot("01_login.png")
        results.append({"项目": "登录页渲染", "结果": "通过" if login_ok else "失败", "说明": f"title={title}, 含登录表单={'登录' in (body_text or '')}"})

        # 2. 用真实键盘输入账号密码并登录（React Aria 需要真实输入事件）
        def focus_input(idx: int) -> None:
            cdp.evaluate(f"""
                (() => {{
                  const inputs = Array.from(document.querySelectorAll('input'));
                  if (inputs[{idx}]) inputs[{idx}].focus();
                  return !!inputs[{idx}];
                }})()
            """)

        focus_input(0)
        for ch in "admin":
            cdp.send("Input.insertText", {"text": ch})
        focus_input(1)
        for ch in "123456":
            cdp.send("Input.insertText", {"text": ch})
        time.sleep(0.5)
        filled = cdp.evaluate("Array.from(document.querySelectorAll('input')).map(i=>({type:i.type,value:i.value}))")
        # 点击登录按钮
        cdp.evaluate("""
            (() => {
              const btn = Array.from(document.querySelectorAll('button')).find(b => (b.innerText||'').replace(/\\s/g,'').includes('登录'));
              if (btn) btn.click();
              return !!btn;
            })()
        """)
        time.sleep(4)
        after_login = cdp.evaluate("location.pathname")
        login_nav_ok = after_login != "/login"
        cdp.shot("02_after_login.png")
        results.append({"项目": "登录流程", "结果": "通过" if login_nav_ok else "失败", "说明": f"输入框={filled}, 登录后路径={after_login}"})

        # 3. 会议列表
        time.sleep(2)
        list_text = cdp.evaluate("document.body.innerText")
        has_sider = cdp.evaluate("!!document.querySelector('aside, [class*=sider]')")
        has_meeting = "会议" in (list_text or "")
        cdp.shot("03_meeting_list.png")
        results.append({"项目": "主布局与会议列表", "结果": "通过" if (has_sider and has_meeting) else "失败", "说明": f"侧栏={has_sider}, 含会议内容={has_meeting}, 路径={cdp.evaluate('location.pathname')}"})

        # 布局与状态标签诊断
        diag = cdp.evaluate("""
          (()=>{
            const aside=document.querySelector('aside'), header=document.querySelector('header'), main=document.querySelector('main');
            const g=e=>{if(!e)return null;const s=getComputedStyle(e),r=e.getBoundingClientRect();return {w:Math.round(r.width),h:Math.round(r.height),x:Math.round(r.x),position:s.position,marginLeft:s.marginLeft}};
            const tags=Array.from(document.querySelectorAll('.status-tag')).slice(0,8).map(e=>{
              const s=getComputedStyle(e),r=e.getBoundingClientRect(),icon=e.querySelector('.status-tag-icon');
              return {text:e.innerText,w:Math.round(r.width),h:Math.round(r.height),iconW:icon?Math.round(icon.getBoundingClientRect().width):null,iconH:icon?Math.round(icon.getBoundingClientRect().height):null};
            });
            return {aside:g(aside),header:g(header),main:g(main),tags};
          })()
        """)
        (EVIDENCE / "diagnostics.json").write_text(json.dumps(diag, ensure_ascii=False, indent=2), encoding="utf-8")
        results.append({"项目": "布局诊断", "结果": "信息", "说明": json.dumps(diag, ensure_ascii=False)})

        # 4. 逐个访问所有业务页面，检查渲染与运行时错误
        pages = [
            ("/meetings/create", "发起会议表单"),
            ("/departments", "部门管理"),
            ("/users", "用户管理"),
            ("/roles", "角色管理"),
            ("/meeting-categories", "会议类别"),
            ("/system/logs", "操作日志"),
            ("/system/config", "系统配置"),
            ("/profile", "个人中心"),
            ("/meetings/1/feedback", "会议反馈"),
        ]
        errors_before = len(cdp.events)
        for idx, (path, name) in enumerate(pages):
            cdp.navigate(f"{BASE}{path}")
            time.sleep(2.5)
            text = cdp.evaluate("document.body.innerText") or ""
            root_html = cdp.evaluate("document.getElementById('root').innerHTML.length") or 0
            path_ok = cdp.evaluate("location.pathname")
            ok = root_html > 200 and len(text) > 10 and path_ok == path
            cdp.shot(f"page_{idx+2:02d}_{path.strip('/').replace('/','_')}.png")
            results.append({"项目": f"页面-{name}", "结果": "通过" if ok else "失败",
                            "说明": f"路径={path_ok}, DOM长度={root_html}, 文本长度={len(text)}"})

        # 在发起会议表单页做真实交互验证
        if path == "/meetings/create":
            # 关闭可能存在的草稿恢复弹窗
            cdp.evaluate("""
              (()=>{const b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').includes('放弃草稿')); if(b)b.click();})()
            """)
            time.sleep(0.6)
            # 在会议名称输入框输入文字
            typed = cdp.evaluate("""
              (()=>{const i=Array.from(document.querySelectorAll('input')).find(x=>x.placeholder&&x.placeholder.includes('会议名称')); if(i){i.focus();return i.placeholder;} return null;})()
            """)
            if typed:
                for ch in "测试新建会议":
                    cdp.send("Input.insertText", {"text": ch})
                time.sleep(0.4)
                value = cdp.evaluate("""
                  (()=>{const i=Array.from(document.querySelectorAll('input')).find(x=>x.placeholder&&x.placeholder.includes('会议名称')); return i?i.value:null;})()
                """)
                results.append({"项目": "表单输入", "结果": "通过" if value == "测试新建会议" else "失败",
                                "说明": f"输入框={typed}, 输入后值={value}"})
            else:
                results.append({"项目": "表单输入", "结果": "失败", "说明": "未找到会议名称输入框"})

        # 5. 收集控制台错误
        errors = [e.get("params", {}).get("text", "") for e in cdp.events
                  if e.get("method") == "Runtime.consoleAPICalled" and e.get("params", {}).get("type") == "error"]
        exceptions = []
        for e in cdp.events:
            if e.get("method") == "Runtime.exceptionThrown":
                det = e.get("params", {}).get("exceptionDetails", {})
                exc = det.get("exception", {})
                desc = exc.get("description") or det.get("text") or ""
                exceptions.append(desc[:500])
        all_errors = [e for e in (errors + exceptions) if e]
        (EVIDENCE / "runtime_errors.json").write_text(json.dumps(all_errors, ensure_ascii=False, indent=2), encoding="utf-8")
        results.append({"项目": "运行时错误", "结果": "通过" if not all_errors else "警告", "说明": (str(all_errors[:3]) if all_errors else "无控制台错误")})

        print("\n=== BoardUI 迁移验证结果 ===")
        for r in results:
            print(f"{r['项目']}: {r['结果']} | {r['说明']}")
        (EVIDENCE / "result.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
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
