"""BoardUI 原生重写第二批验证：部门 / 用户 / 角色 / 类别 四页。"""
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
CDP_PORT = 9342
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "native_batch2"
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


def click_text(cdp: CDP, text: str, exact: bool = False) -> bool:
    return cdp.evaluate(f"""
        (() => {{
          const btns = Array.from(document.querySelectorAll('button'));
          const b = btns.find(x => {{
            const t = (x.innerText||'').replace(/\\s/g,'');
            const q = {json.dumps(text)}.replace(/\\s/g,'');
            return {'t === q' if exact else 't.includes(q)'};
          }});
          if (b) {{ b.click(); return true; }}
          return false;
        }})()
    """)


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="native-batch2-"))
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
        for idx, ch in enumerate("admin"):
            cdp.evaluate(f"document.querySelectorAll('input')[{0}].focus()")
            cdp.send("Input.insertText", {"text": ch})
        for ch in "123456":
            cdp.evaluate("document.querySelectorAll('input')[1].focus()")
            cdp.send("Input.insertText", {"text": ch})
        time.sleep(0.3)
        click_text(cdp, "登录")
        time.sleep(3)
        login_path = cdp.evaluate("location.pathname")
        results.append({"项目": "登录", "结果": "通过" if login_path != "/login" else "失败", "说明": f"path={login_path}"})

        # 逐页验证
        pages = [
            ("departments", "部门管理", "01_departments"),
            ("users", "用户管理", "02_users"),
            ("roles", "角色管理", "03_roles"),
            ("meeting-categories", "会议类别", "04_categories"),
        ]
        for path, title, shot_name in pages:
            cdp.navigate(f"{BASE}/{path}")
            time.sleep(2.5)
            body = cdp.evaluate("document.body.innerText") or ""
            ok = title in body
            cdp.shot(f"{shot_name}.png")
            results.append({"项目": f"{title}渲染", "结果": "通过" if ok else "失败",
                            "说明": f"含标题={ok}, 正文长度={len(body)}"})

        # --- 部门页交互：打开添加弹窗 ---
        cdp.navigate(f"{BASE}/departments")
        time.sleep(2)
        clicked = click_text(cdp, "添加一级部门")
        time.sleep(1)
        modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        cdp.shot("05_departments_modal.png")
        results.append({"项目": "部门-添加弹窗", "结果": "通过" if (clicked and modal) else "失败",
                        "说明": f"点击={clicked}, 弹窗={modal}"})
        # 关闭
        cdp.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        time.sleep(0.5)

        # --- 用户页交互：树形部门下拉 ---
        cdp.navigate(f"{BASE}/users")
        time.sleep(2)
        # 点添加用户
        click_text(cdp, "添加用户")
        time.sleep(1)
        modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        result_count = cdp.evaluate("document.querySelectorAll('[role=dialog]').length")
        cdp.shot("06_users_modal.png")
        results.append({"项目": "用户-添加弹窗", "结果": "通过" if modal else "失败", "说明": f"弹窗数={result_count}"})
        # 点击部门选择器（native-select-trigger）
        dept_clicked = cdp.evaluate("""
            (()=>{ const t = document.querySelector('[aria-haspopup=tree]'); if(t){t.click();return true;} return false; })()
        """)
        time.sleep(0.8)
        tree_panel = cdp.evaluate("!!document.querySelector('.native-select-tree-panel')")
        tree_rows = cdp.evaluate("document.querySelectorAll('.native-select-tree-panel .native-tree-row').length")
        cdp.shot("07_users_dept_tree.png")
        results.append({"项目": "用户-部门树下拉", "结果": "通过" if (dept_clicked and tree_panel) else "失败",
                        "说明": f"点击={dept_clicked}, 面板={tree_panel}, 树节点={tree_rows}"})
        # 点击角色多选
        cdp.evaluate("document.body.click()")
        time.sleep(0.3)
        multi_clicked = cdp.evaluate("""
            (()=>{ const t = document.querySelector('[aria-haspopup=listbox]'); if(t){t.click();return true;} return false; })()
        """)
        time.sleep(0.6)
        multi_panel = cdp.evaluate("!!document.querySelector('.native-multi-panel')")
        option_count = cdp.evaluate("document.querySelectorAll('.native-select-option').length")
        cdp.shot("08_users_roles_multi.png")
        results.append({"项目": "用户-角色多选", "结果": "通过" if (multi_clicked and multi_panel) else "失败",
                        "说明": f"点击={multi_clicked}, 面板={multi_panel}, 选项={option_count}"})

        # --- 角色页交互：权限树 ---
        cdp.navigate(f"{BASE}/roles")
        time.sleep(2)
        perm_clicked = click_text(cdp, "权限")
        time.sleep(1.2)
        perm_modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        perm_nodes = cdp.evaluate("document.querySelectorAll('[role=dialog] .native-tree-row').length")
        cdp.shot("09_roles_perm_tree.png")
        results.append({"项目": "角色-权限树", "结果": "通过" if (perm_clicked and perm_modal) else "失败",
                        "说明": f"点击={perm_clicked}, 弹窗={perm_modal}, 权限节点={perm_nodes}"})

        # --- 类别页交互：字段配置 ---
        cdp.navigate(f"{BASE}/meeting-categories")
        time.sleep(2)
        field_clicked = click_text(cdp, "基础数据")
        time.sleep(1.2)
        field_modal = cdp.evaluate("!!document.querySelector('[role=dialog]')")
        cdp.shot("10_categories_fields.png")
        results.append({"项目": "类别-字段配置", "结果": "通过" if (field_clicked and field_modal) else "失败",
                        "说明": f"点击={field_clicked}, 弹窗={field_modal}"})

        # 运行时错误汇总
        errors = cdp.runtime_errors()
        results.append({"项目": "运行时错误", "结果": "通过" if not errors else "有错误",
                        "说明": f"错误数={len(errors)}" + (f": {errors[:3]}" if errors else "")})

        # 写出结果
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
