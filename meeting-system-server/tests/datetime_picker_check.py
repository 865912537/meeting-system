"""验证：全站日期控件改为 BoardUI 风格年月日+时分选择器。"""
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

CDP_PORT = 9355
EVIDENCE = ROOT / "BoardUI迁移验证证据" / "datetime_picker"
EVIDENCE.mkdir(parents=True, exist_ok=True)
topbar_ux_check.EVIDENCE = EVIDENCE


def set_input(cdp: CDP, selector: str, text: str) -> None:
    cdp.evaluate(f"""
      (()=>{{const i=document.querySelector({json.dumps(selector)});if(!i)return;
        const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
        s.call(i,{json.dumps(text)});i.dispatchEvent(new Event('input',{{bubbles:true}}));}})()
    """)


def click_button(cdp: CDP, text: str) -> bool:
    return cdp.evaluate(f"""
      (()=>{{const bs=Array.from(document.querySelectorAll('.dtp-foot button'));
        const b=bs.find(x=>x.innerText.trim()==={json.dumps(text)});if(!b)return false;b.click();return true}})()
    """)


def main() -> None:
    profile = Path(tempfile.mkdtemp(prefix="dtp-"))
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

        # 发起会议：开始时间选择器
        cdp.navigate(f"{BASE}/meetings/create")
        time.sleep(2)
        cdp.evaluate("(()=>{const b=document.querySelector('button[aria-label=\"开始时间\"]');if(b)b.click();})()")
        time.sleep(0.7)
        panel = cdp.evaluate("""
            (()=>{const p=document.querySelector('.dtp-panel');if(!p)return {ok:false};
              return {ok:true, years:p.querySelectorAll('.dtp-select').length,
                      cells:p.querySelectorAll('.dtp-cell:not(.is-empty)').length,
                      times:p.querySelectorAll('.dtp-time input').length};})()
        """)
        cdp.shot("01_datetime_panel.png")
        cdp.evaluate("""
            (()=>{const cs=Array.from(document.querySelectorAll('.dtp-cell:not(.is-muted):not(.is-empty)'));
              const c=cs.find(x=>x.innerText.trim()==='15');if(c)c.click();})()
        """)
        set_input(cdp, '.dtp-time input[aria-label="小时"]', '14')
        set_input(cdp, '.dtp-time input[aria-label="分钟"]', '35')
        applied = click_button(cdp, '确定')
        time.sleep(0.5)
        trigger = cdp.evaluate("""
            (()=>{const b=document.querySelector('button[aria-label=\"开始时间\"]');return b?b.innerText.trim():''})()
        """)

        # 列表筛选：开始日期
        cdp.navigate(f"{BASE}/")
        time.sleep(2)
        cdp.evaluate("(()=>{const b=document.querySelector('button[aria-label=\"开始日期\"]');if(b)b.click();})()")
        time.sleep(0.6)
        filter_panel = cdp.evaluate("!!document.querySelector('.dtp-panel')")
        cdp.evaluate("""
            (()=>{const cs=Array.from(document.querySelectorAll('.dtp-cell:not(.is-muted):not(.is-empty)'));
              const c=cs.find(x=>x.innerText.trim()==='1');if(c)c.click();})()
        """)
        click_button(cdp, '确定')
        time.sleep(1.2)
        url = cdp.evaluate("location.search")
        cdp.shot("02_list_datetime_filter.png")

        # 换管理员验证反馈弹窗与操作日志页的日期控件
        cdp.navigate(f"{BASE}/login")
        time.sleep(2)
        cdp.evaluate("document.querySelectorAll('input')[0].focus()")
        for ch in "admin":
            cdp.send("Input.insertText", {"text": ch})
        cdp.evaluate("document.querySelectorAll('input')[1].focus()")
        for ch in "123456":
            cdp.send("Input.insertText", {"text": ch})
        cdp.evaluate("""
            (()=>{const b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.replace(/\\s/g,'').includes('登录'));if(b)b.click();})()
        """)
        time.sleep(3)
        cdp.navigate(f"{BASE}/meetings/1/feedback")
        time.sleep(2)
        cdp.evaluate("""
            (()=>{const b=Array.from(document.querySelectorAll('button')).find(x=>x.innerText.trim()==='添加');if(b)b.click();})()
        """)
        time.sleep(0.8)
        feedback_trigger = cdp.evaluate("!!document.querySelector('button[aria-label=\"反馈时间\"]')")
        cdp.shot("03_feedback_datetime.png")
        cdp.navigate(f"{BASE}/system/logs")
        time.sleep(2)
        log_trigger = cdp.evaluate("!!document.querySelector('button[aria-label=\"开始日期\"]')")
        cdp.shot("04_logs_datetime.png")
        errors = cdp.runtime_errors()

        print("选择器面板:", json.dumps(panel, ensure_ascii=False))
        print("确定按钮:", applied, "触发器文本:", trigger)
        print("列表筛选面板:", filter_panel, "URL:", url)
        print("反馈时间控件:", feedback_trigger, "日志日期控件:", log_trigger)
        print("运行时错误:", errors)
        ok = (panel.get("ok") and panel.get("years", 0) == 2 and panel.get("cells", 0) == 42
              and panel.get("times", 0) == 2 and applied and '14:35' in trigger
              and filter_panel and 'T' in url and feedback_trigger and log_trigger and not errors)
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
