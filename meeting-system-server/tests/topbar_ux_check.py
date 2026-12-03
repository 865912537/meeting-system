"""验证 5 项顶栏/组件改动：面包屑头像 / 日历 / 用户抽屉 / 卡片标签 / 组合框标签。"""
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
CDP_PORT = 9350
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "topbar_ux_fix"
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
          const q = {json.dumps(text)}.replace(/\\s/g,'');
          const els = Array.from(document.querySelectorAll('button,a'));
          const b = els.find(x => (x.innerText||'').replace(/\\s/g,'').includes(q));
          if (b) {{ b.click(); return true; }}
          return false;
        }})()
    """)


def insert(cdp: CDP, text: str) -> None:
    for ch in text:
        cdp.send("Input.insertText", {"text": ch})


def main() -> None:
    results: list[dict[str, str]] = []
    profile = Path(tempfile.mkdtemp(prefix="topbar-ux-"))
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
        cdp.navigate(f"{BASE}/")
        time.sleep(2.5)

        # 1) 面包屑头像
        crumb = cdp.evaluate("""
            (()=>{const nav=document.querySelector('nav[aria-label="面包屑导航"]');
              if(!nav) return {ok:false};
              const avatars=nav.querySelectorAll('.crumb-with-avatar > span');
              return {ok:true, text:nav.innerText.replace(/\\n/g,' / '), avatarBlocks:document.querySelectorAll('.crumb-with-avatar').length};
            })()
        """)
        results.append({"项": "面包屑含头像", "结果": "PASS" if crumb.get("avatarBlocks", 0) >= 1 else "FAIL",
                        "说明": json.dumps(crumb, ensure_ascii=False)})

        # 2) 卡片彩色标签
        tags = cdp.evaluate("""
            (()=>{const t=document.querySelectorAll('.meeting-card-tags .card-tag');
              return {count:t.length, sample:Array.from(t).slice(0,4).map(x=>x.innerText)};})()
        """)
        results.append({"项": "会议卡片部门/类别彩色标签", "结果": "PASS" if tags.get("count", 0) >= 1 else "FAIL",
                        "说明": json.dumps(tags, ensure_ascii=False)})
        cdp.shot("01_list_tags.png")

        # 3) 日历入口
        calendar_open = cdp.evaluate("""
            (()=>{const b=document.querySelector('button[aria-label="会议日历"]');if(!b)return {ok:false,reason:'no-btn'};
              b.click(); return {ok:true};})()
        """)
        time.sleep(1.2)
        cal = cdp.evaluate("""
            (()=>{const p=document.querySelector('.cal-panel');
              if(!p)return {ok:false};
              return {ok:true, header:p.querySelector('.cal-header')?.innerText,
                      summary:p.querySelector('.cal-summary')?.innerText,
                      cells:p.querySelectorAll('.cal-cell').length,
                      meetings:p.querySelectorAll('.cal-meeting').length};})()
        """)
        results.append({"项": "顶部日历入口", "结果": "PASS" if cal.get("ok") else "FAIL",
                        "说明": json.dumps(cal, ensure_ascii=False)})
        cdp.shot("02_calendar.png")
        # 用真实鼠标点击页面空白区关闭 Popover（React Aria 监听 pointerdown）
        cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": 600, "y": 600, "button": "left", "clickCount": 1})
        cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": 600, "y": 600, "button": "left", "clickCount": 1})
        time.sleep(0.5)

        # 4) 用户菜单 → 个人中心抽屉
        cdp.evaluate("(()=>{const b=document.querySelector('.user-menu-trigger');if(b)b.click();})()")
        time.sleep(0.5)
        cdp.evaluate("""
            (()=>{const bs=Array.from(document.querySelectorAll('.user-menu-panel button'));
              const b=bs.find(x=>x.innerText.includes('个人中心'));if(b)b.click();})()
        """)
        time.sleep(1.0)
        drawer = cdp.evaluate("""
            (()=>{const ds=Array.from(document.querySelectorAll('[role=dialog]'));
              const d=ds.find(x=>x.innerText.includes('个人中心')||x.getAttribute('aria-label')==='个人中心');
              return {ok:!!d, text:d?d.innerText.slice(0,120):''};})()
        """)
        results.append({"项": "个人中心抽屉", "结果": "PASS" if drawer.get("ok") else "FAIL",
                        "说明": json.dumps(drawer, ensure_ascii=False)})
        cdp.shot("03_profile_drawer.png")
        # 关闭抽屉
        cdp.evaluate("document.body.click()")
        time.sleep(0.4)
        cdp.evaluate("(()=>{document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));})()")
        time.sleep(0.5)

        # 5) 用户菜单 → 修改密码抽屉 + 组合框标签（会议页）
        cdp.evaluate("(()=>{const b=document.querySelector('.user-menu-trigger');if(b)b.click();})()")
        time.sleep(0.5)
        cdp.evaluate("""
            (()=>{const bs=Array.from(document.querySelectorAll('.user-menu-panel button'));
              const b=bs.find(x=>x.innerText.includes('修改密码'));if(b)b.click();})()
        """)
        time.sleep(1.0)
        pwd = cdp.evaluate("""
            (()=>{const ds=Array.from(document.querySelectorAll('[role=dialog]'));
              const d=ds.find(x=>x.getAttribute('aria-label')==='修改密码');
              return {ok:!!d, inputs:d?d.querySelectorAll('input').length:0};})()
        """)
        results.append({"项": "修改密码抽屉", "结果": "PASS" if pwd.get("ok") else "FAIL",
                        "说明": json.dumps(pwd, ensure_ascii=False)})
        cdp.shot("04_password_drawer.png")
        cdp.evaluate("(()=>{document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}));})()")
        time.sleep(0.5)

        # 组合框标签：到用户管理页看角色多选触发器（需预置值，先看标签样式类是否存在）
        cdp.navigate(f"{BASE}/users")
        time.sleep(2)
        cdp.evaluate("""
            (()=>{const bs=Array.from(document.querySelectorAll('button'));
              const b=bs.find(x=>x.innerText.replace(/\\s/g,'')==='编辑'||x.getAttribute('aria-label')==='编辑');
              if(b)b.click();})()
        """)
        time.sleep(1.2)
        combo = cdp.evaluate("""
            (()=>{const d=Array.from(document.querySelectorAll('[role=dialog]')).pop();
              const tags=d?d.querySelectorAll('.tag-chip'):[];
              return {ok:tags.length>0, count:tags.length,
                      removeBtns:d?d.querySelectorAll('.tag-chip-remove').length:0};})()
        """)
        results.append({"项": "组合框彩色标签+删除按钮", "结果": "PASS" if combo.get("ok") else "FAIL",
                        "说明": json.dumps(combo, ensure_ascii=False)})
        cdp.shot("05_combobox_tags.png")

        # 6) 面包屑头像：在反馈页（有层级路径）验证
        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2.2)
        crumb2 = cdp.evaluate("""
            (()=>{const blocks=document.querySelectorAll('.crumb-with-avatar');
              const nav=document.querySelector('nav[aria-label="面包屑导航"]');
              return {count:blocks.length, text:nav?nav.innerText.replace(/\\n/g,' / '):'',
                      avatarRects:Array.from(blocks).map(b=>{const a=b.querySelector('span');const r=a?.getBoundingClientRect();return r?Math.round(r.width):0;})};})()
        """)
        results.append({"项": "面包屑层级头像（反馈页）", "结果": "PASS" if crumb2.get("count", 0) >= 2 else "FAIL",
                        "说明": json.dumps(crumb2, ensure_ascii=False)})
        cdp.shot("06_breadcrumb.png")

        # 7) 日历已发起会议：用 t_sponsor（会议发起人）登录验证
        cdp.navigate(f"{BASE}/login")
        time.sleep(1.5)
        cdp.evaluate("(()=>{document.querySelectorAll('input').forEach(i=>i.value='');})()")
        cdp.evaluate("document.querySelectorAll('input')[0].focus()")
        insert(cdp, "t_sponsor")
        cdp.evaluate("document.querySelectorAll('input')[1].focus()")
        insert(cdp, "Test@123456")
        time.sleep(0.3)
        click_text(cdp, "登录")
        time.sleep(2.5)
        cdp.navigate(f"{BASE}/")
        time.sleep(2)
        cdp.evaluate("(()=>{const b=document.querySelector('button[aria-label=\"会议日历\"]');if(b)b.click();})()")
        time.sleep(1.2)
        cal2 = cdp.evaluate("""
            (()=>{const p=document.querySelector('.cal-panel');if(!p)return {ok:false};
              return {ok:true, summary:p.querySelector('.cal-summary')?.innerText,
                      marked:p.querySelectorAll('.cal-cell.has-meeting').length};})()
        """)
        results.append({"项": "日历关联已发起会议（发起人账号）", "结果": "PASS" if cal2.get("marked", 0) >= 1 else "FAIL",
                        "说明": json.dumps(cal2, ensure_ascii=False)})
        cdp.shot("07_calendar_meetings.png")

        errs = cdp.runtime_errors()
        results.append({"项": "无运行时错误", "结果": "PASS" if not errs else "FAIL",
                        "说明": "; ".join(errs[:3]) if errs else "0 个错误"})

        print("\n=== 验证结果 ===")
        for r in results:
            print(f"[{r['结果']}] {r['项']}: {r['说明']}")
        print(f"证据目录: {EVIDENCE}")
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
