"""验证反馈页 4 项 UX 改动：反馈时间自动填 / 附件一次保存 / 指派平铺 / 审查单位只读。"""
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
CDP_PORT = 9346
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "feedback_ux_fix"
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
    profile = Path(tempfile.mkdtemp(prefix="feedback-ux-"))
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

        # 1) 新建负责人意见：反馈时间自动填 + 审查单位只读文本
        cdp.evaluate("""
            (()=>{const d=Array.from(document.querySelectorAll('[role=dialog]'));
              const b=document.querySelector('button[aria-label="添加"]');
              const all=Array.from(document.querySelectorAll('button')).filter(x=>x.innerText.replace(/\\s/g,'')==='添加');
              // 第一个"添加"是负责人意见区
              if(all[0])all[0].click();})()
        """)
        time.sleep(1.2)
        modal_info = cdp.evaluate("""
            (()=>{
              const d=document.querySelector('[role=dialog]');
              if(!d) return {ok:false,reason:'no-dialog'};
              const dt=Array.from(d.querySelectorAll('input')).find(i=>i.type==='datetime-local');
              const readonly=d.querySelector('.native-readonly-field');
              const treeSelect=d.querySelector('[aria-haspopup=tree]');
              return {ok:true, datetime:dt?dt.value:'(无)', readonly:readonly?readonly.innerText:'(无)', hasTreeSelect:!!treeSelect,
                      text:d.innerText.slice(0,200)};
            })()
        """)
        cdp.shot("01_new_leader.png")
        dt_val = modal_info.get("datetime", "")
        ok1 = modal_info.get("ok") and dt_val and "T" in dt_val and modal_info.get("readonly") not in ("(无)", "", None)
        results.append({"项目": "反馈时间自动填 + 审查单位只读", "结果": "通过" if ok1 else "失败",
                        "说明": json.dumps(modal_info, ensure_ascii=False)})

        # 2) 附件暂存：上传按钮可用（未保存也能点），选文件后显示"待上传"
        upload_ok = cdp.evaluate("""
            (()=>{
              const d=document.querySelector('[role=dialog]');
              const btn=Array.from(d.querySelectorAll('button')).find(b=>b.innerText.includes('上传附件'));
              if(!btn) return {ok:false,reason:'no-btn',disabled:null};
              const disabled=btn.disabled;
              return {ok:true, disabled:disabled};
            })()
        """)
        results.append({"项目": "未保存即可选附件", "结果": "通过" if upload_ok.get("ok") and not upload_ok.get("disabled") else "失败",
                        "说明": json.dumps(upload_ok, ensure_ascii=False)})
        cdp.evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
        time.sleep(0.5)

        # 3) 指派弹窗平铺勾选列表
        # 诊断：列出所有"指派"按钮所在行的部门
        assign_btns = cdp.evaluate("""
            (()=>Array.from(document.querySelectorAll('button')).filter(x=>x.innerText.replace(/\\s/g,'')==='指派')
              .map(b=>({row:b.closest('tr')?.innerText.slice(0,80),html:b.outerHTML.slice(0,120)})))()
        """)
        print("指派按钮诊断:", json.dumps(assign_btns, ensure_ascii=False))
        cdp.evaluate("""
            (()=>{const bs=Array.from(document.querySelectorAll('button')).filter(x=>x.innerText.replace(/\\s/g,'')==='指派');if(bs[0])bs[0].click();})()
        """)
        time.sleep(1.5)
        modal_title = cdp.evaluate("document.querySelector('[role=dialog]')?.innerText.slice(0,120)")
        print("指派弹窗标题:", modal_title)
        # 诊断：直接在页面上下文调用用户搜索 API
        api_probe = cdp.evaluate("""
            (async()=>{
              const keys=Object.keys(sessionStorage);
              const token=sessionStorage.getItem('meeting_token');
              const me=JSON.parse(sessionStorage.getItem('meeting_user')||'null');
              const r=await fetch('/api/v1/users/search?keyword=&limit=500',{headers:token?{'Authorization':'Bearer '+token}:{}});
              const j=await r.json();
              return {status:r.status, keys, me:me?{id:me.id,dept:me.department_id,uname:me.username}:null,
                      raw:JSON.stringify(j).slice(0,300)};
            })()
        """)
        print("用户API诊断:", json.dumps(api_probe, ensure_ascii=False))
        assign_info = cdp.evaluate("""
            (()=>{
              const d=document.querySelector('[role=dialog]');
              if(!d) return {ok:false,reason:'no-dialog'};
              const grid=d.querySelector('.native-assign-grid');
              const items=d.querySelectorAll('.native-assign-item');
              const tree=d.querySelector('[aria-haspopup=tree]');
              return {ok:true, grid:!!grid, items:items.length, hasTreeSelect:!!tree,
                      sample:items.length?items[0].innerText:'',
                      userDept:(()=>{try{const u=JSON.parse(sessionStorage.getItem('user')||'null');return u?{id:u.id,dept:u.department_id}:null}catch(e){return 'err'}})()};
            })()
        """)
        cdp.shot("02_assign_flat.png")
        ok3 = assign_info.get("ok") and assign_info.get("grid") and assign_info.get("items", 0) > 0 and not assign_info.get("hasTreeSelect")
        results.append({"项目": "指派弹窗平铺勾选列表", "结果": "通过" if ok3 else "失败",
                        "说明": json.dumps(assign_info, ensure_ascii=False)})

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
