"""验证：点击日历标记日期后显示当天会议列表。"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket
from topbar_ux_check import CDP, BASE, CDP_PORT, CHROME, EVIDENCE


def main() -> None:
    profile = Path(tempfile.mkdtemp(prefix="cal-day-"))
    chrome = subprocess.Popen([
        str(CHROME), "--headless=new", f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}", "--no-first-run", "--disable-gpu",
        "--window-size=1600,1100", "about:blank",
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
        time.sleep(1)

        clicked = cdp.evaluate("""
            (()=>{const cells=Array.from(document.querySelectorAll('.cal-cell.has-meeting'));
              if(!cells.length)return {ok:false};cells[0].click();return {ok:true,day:cells[0].innerText};})()
        """)
        time.sleep(0.6)
        day = cdp.evaluate("""
            (()=>{const p=document.querySelector('.cal-panel');if(!p)return {ok:false};
              return {ok:true, title:p.querySelector('.cal-day-title')?.innerText,
                      meetings:p.querySelectorAll('.cal-meeting').length,
                      sample:p.querySelector('.cal-meeting')?.innerText};})()
        """)
        print("点击标记日期:", json.dumps(clicked, ensure_ascii=False))
        print("当天会议列表:", json.dumps(day, ensure_ascii=False))
        print("PASS" if clicked.get("ok") and day.get("meetings", 0) >= 1 else "FAIL")
        cdp.shot("08_calendar_day_meetings.png")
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
