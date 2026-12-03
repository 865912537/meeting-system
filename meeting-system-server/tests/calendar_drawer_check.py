"""验证：会议日历抽屉、事件详情卡、通知抽屉。"""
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

CDP_PORT = 9352
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "calendar_drawer"
EVIDENCE.mkdir(parents=True, exist_ok=True)
topbar_ux_check.EVIDENCE = EVIDENCE


def main() -> None:
    profile = Path(tempfile.mkdtemp(prefix="cal-drawer-"))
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

        cdp.evaluate("(()=>{const b=document.querySelector('button[aria-label=\"会议日历\"]');if(b)b.click();})()")
        time.sleep(1.2)
        drawer = cdp.evaluate("""
            (()=>{const c=document.querySelector('.calendar-drawer-content');if(!c)return {ok:false};
              return {ok:true, cells:c.querySelectorAll('.cal-cell').length,
                      events:c.querySelectorAll('.cal-event').length,
                      title:c.querySelector('.cal-month-title')?.innerText,
                      summary:c.querySelector('.cal-toolbar .inline-flex')?.innerText || ''};})()
        """)
        cdp.shot("01_calendar_drawer.png")

        detail_clicked = cdp.evaluate("""
            (()=>{const e=document.querySelector('.cal-event');if(!e)return false;e.click();return true;})()
        """)
        time.sleep(0.6)
        detail = cdp.evaluate("""
            (()=>{const d=document.querySelector('.cal-event-card');if(!d)return {ok:false};
              return {ok:true, title:d.querySelector('h3')?.innerText,
                      rows:d.querySelectorAll('.cal-event-row').length,
                      buttons:d.querySelectorAll('.cal-event-card-foot button').length};})()
        """)
        cdp.shot("02_event_detail.png")

        cdp.evaluate("(()=>{const b=document.querySelector('.cal-event-close');if(b)b.click();})()")
        time.sleep(0.4)
        cdp.evaluate("(()=>{const bs=Array.from(document.querySelectorAll('.calendar-drawer button'));const b=bs.find(x=>x.innerText.includes('关闭'));if(b)b.click();})()")
        time.sleep(0.6)

        cdp.evaluate("(()=>{const b=document.querySelector('button[aria-label=\"通知\"]');if(b)b.click();})()")
        time.sleep(1.2)
        notification = cdp.evaluate("""
            (()=>{const p=document.querySelector('.notification-panel');if(!p)return {ok:false};
              return {ok:true, tabs:p.querySelectorAll('.notification-tabs button').length,
                      items:p.querySelectorAll('.notification-item').length,
                      unread:p.querySelector('.notification-unread')?.innerText || ''};})()
        """)
        cdp.shot("03_notifications.png")
        errors = cdp.runtime_errors()

        print("日历抽屉:", json.dumps(drawer, ensure_ascii=False))
        print("事件详情:", json.dumps(detail, ensure_ascii=False), "点击:", detail_clicked)
        print("通知抽屉:", json.dumps(notification, ensure_ascii=False))
        print("运行时错误:", errors)
        ok = (drawer.get("ok") and drawer.get("cells", 0) == 42 and drawer.get("events", 0) >= 1
              and detail.get("ok") and detail.get("rows", 0) >= 5
              and notification.get("ok") and not errors)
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
