"""验证：签收状态抽屉、状态流转抽屉、参会部门搜索框。"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket
import topbar_ux_check
from topbar_ux_check import CDP, BASE, CHROME, ROOT

CDP_PORT = 9353
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "signature_status_dept"
EVIDENCE.mkdir(parents=True, exist_ok=True)
topbar_ux_check.EVIDENCE = EVIDENCE


def main() -> None:
    profile = Path(tempfile.mkdtemp(prefix="sig-drawer-"))
    chrome = subprocess.Popen([
        str(CHROME), "--headless=new", f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--disable-gpu", "--window-size=1600,1100", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cdp: CDP | None = None
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=1)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.25)
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list"))
        cdp = CDP(next(t for t in targets if t.get("type") == "page")["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": 1600, "height": 1100, "deviceScaleFactor": 1, "mobile": False})

        cdp.navigate(f"{BASE}/login")
        time.sleep(2)
        cdp.evaluate("document.querySelectorAll('input')[0].focus()")
        for ch in "t_sponsor":
            cdp.send("Input.insertText", {"text": ch})
        cdp.evaluate("document.querySelectorAll('input')[1].focus()")
        for ch in "Test@123456":
            cdp.send("Input.insertText", {"text": ch})
        cdp.evaluate("""
            (()=>{const b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.replace(/\\s/g,'').includes('登录'));if(b)b.click();})()
        """)
        time.sleep(3)
        cdp.navigate(f"{BASE}/")
        time.sleep(2)

        summary = cdp.evaluate("""
            (()=>{const b=document.querySelector('.sig-summary-trigger');
              return {ok:!!b, text:b?b.innerText:''};})()
        """)
        cdp.evaluate("(()=>{const b=document.querySelector('.sig-summary-trigger');if(b)b.click();})()")
        time.sleep(0.8)
        signature = cdp.evaluate("""
            (()=>{const p=document.querySelector('.signature-drawer');if(!p)return {ok:false};
              return {ok:true, groups:p.querySelectorAll('.signature-group').length,
                      rows:p.querySelectorAll('.signature-row').length,
                      meta:p.querySelector('.signature-row-meta')?.innerText || ''};})()
        """)
        cdp.shot("01_signature_drawer.png")
        cdp.evaluate("""
            (()=>{const d=document.querySelector('[aria-label="签收状态"]');if(!d)return;
              const b=Array.from(d.querySelectorAll('button')).find(x=>x.innerText.trim()==='关闭');if(b)b.click();})()
        """)
        time.sleep(0.6)

        cdp.evaluate("(()=>{const b=document.querySelector('.meeting-status-trigger');if(b)b.click();})()")
        time.sleep(0.8)
        flow = cdp.evaluate("""
            (()=>{const p=document.querySelector('.status-flow-drawer');if(!p)return {ok:false};
              return {ok:true, steps:p.querySelectorAll('.status-flow-list li').length,
                      current:p.querySelector('.status-flow-list li.is-current')?.innerText || '',
                      note:p.querySelector('.status-flow-note')?.innerText || ''};})()
        """)
        cdp.shot("02_status_flow_drawer.png")
        cdp.evaluate("""
            (()=>{const d=document.querySelector('[aria-label="会议状态流转"]');if(!d)return;
              const b=Array.from(d.querySelectorAll('button')).find(x=>x.innerText.trim()==='关闭');if(b)b.click();})()
        """)
        time.sleep(0.6)

        cdp.navigate(f"{BASE}/meetings/create")
        time.sleep(2)
        opened = cdp.evaluate("""
            (()=>{const bs=Array.from(document.querySelectorAll('.native-select-trigger'));
              const b=bs.find(x=>(x.innerText||'').includes('选择参会部门'));if(!b)return false;b.click();return true;})()
        """)
        time.sleep(0.6)
        search = cdp.evaluate("""
            (()=>{const i=document.querySelector('.native-select-search');if(!i)return {ok:false};
              return {ok:true, placeholder:i.getAttribute('placeholder'), nodes:document.querySelectorAll('.native-select-tree-panel .native-tree-row').length};})()
        """)
        cdp.evaluate("(()=>{const i=document.querySelector('.native-select-search');if(i){i.focus();i.value='';}})()")
        for ch in "温州":
            cdp.send("Input.insertText", {"text": ch})
        time.sleep(0.5)
        searched = cdp.evaluate("""
            (()=>{const p=document.querySelector('.native-select-tree-panel');if(!p)return {ok:false};
              return {ok:true, text:p.innerText.slice(0,160), nodes:p.querySelectorAll('.native-tree-row').length};})()
        """)
        cdp.shot("03_dept_search.png")
        errors = cdp.runtime_errors()

        print("签收摘要:", json.dumps(summary, ensure_ascii=False))
        print("签收抽屉:", json.dumps(signature, ensure_ascii=False))
        print("状态流转抽屉:", json.dumps(flow, ensure_ascii=False))
        print("部门搜索框:", json.dumps(search, ensure_ascii=False), "打开:", opened)
        print("搜索结果:", json.dumps(searched, ensure_ascii=False))
        print("运行时错误:", errors)
        ok = (summary.get("ok") and signature.get("ok") and signature.get("groups", 0) == 2
              and flow.get("ok") and flow.get("steps", 0) == 5
              and search.get("ok") and opened and searched.get("ok") and searched.get("nodes", 0) > 0
              and not errors)
        print("PASS" if ok else "FAIL")
    finally:
        if cdp:
            cdp.ws.close()
        chrome.terminate()
        try:
            chrome.wait(timeout=5)
        except Exception:  # noqa: BLE001
            chrome.kill()


if __name__ == "__main__":
    main()
