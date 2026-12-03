"""提交契约冒烟：用页面 fetch（带 token）验证前端生成的 datetime/payload 格式被后端接受。"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket

BASE = "http://127.0.0.1:8000"
CDP_PORT = 9344
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
TITLE = "原生重写提交契约测试"


def main() -> None:
    profile = Path(tempfile.mkdtemp(prefix="submit-smoke-"))
    chrome = subprocess.Popen([
        str(CHROME), "--headless=new", f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
        "--disable-gpu", "--window-size=1600,1100", "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=1)
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.25)
        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=3) as r:
            target = next(t for t in json.load(r) if t.get("type") == "page")
        ws = websocket.create_connection(target["webSocketDebuggerUrl"], timeout=30)
        seq = [0]

        def send(method: str, params: dict | None = None) -> dict:
            seq[0] += 1
            mid = seq[0]
            ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == mid:
                    if "error" in msg:
                        raise RuntimeError(str(msg["error"]))
                    return msg.get("result", {})

        def ev(expr: str):
            res = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True, "userGesture": True})
            if "exceptionDetails" in res:
                raise RuntimeError(json.dumps(res["exceptionDetails"], ensure_ascii=False))
            return res.get("result", {}).get("value")

        def insert(text: str) -> None:
            for ch in text:
                send("Input.insertText", {"text": ch})

        send("Page.enable")
        send("Runtime.enable")
        send("Page.navigate", {"url": f"{BASE}/login"})
        time.sleep(2)
        ev("document.querySelectorAll('input')[0].focus()")
        insert("admin")
        ev("document.querySelectorAll('input')[1].focus()")
        insert("123456")
        ev("""
            (()=>{const b=Array.from(document.querySelectorAll('button')).find(x=>(x.innerText||'').replace(/\\s/g,'').includes('登录'));if(b)b.click();})()
        """)
        time.sleep(3)

        # 取一个真实类别 id 与参会人 id
        cats = ev("""
            (async()=>{const t=sessionStorage.getItem('meeting_token');
              const r=await fetch('/api/v1/meeting-categories',{headers:{Authorization:'Bearer '+t}});
              return await r.json();})()
        """)
        cat_items = cats.get("data", {}).get("items", []) if isinstance(cats, dict) else []
        cat_id = cat_items[0]["id"] if cat_items else 1
        users = ev("""
            (async()=>{const t=sessionStorage.getItem('meeting_token');
              const r=await fetch('/api/v1/users/search?keyword=',{headers:{Authorization:'Bearer '+t}});
              return await r.json();})()
        """)
        user_items = users.get("data", []) if isinstance(users, dict) else []
        uid = user_items[0]["id"] if user_items else 3
        print(f"使用类别 id={cat_id}, 参会人 id={uid}")

        # 验证前端生成的 datetime-local 格式（YYYY-MM-DDTHH:mm → 补秒）被后端 datetime 字段接受
        payload = {
            "title": TITLE,
            "meeting_time_start": "2026-12-20T09:00:00",
            "meeting_time_end": "2026-12-20T11:00:00",
            "location": "冒烟测试地点",
            "review_unit": "冒烟测试单位",
            "liaison": "",
            "assigned_leader": "",
            "category_id": cat_id,
            "supplement_reason": None,
            "leader_ids": [],
            "member_ids": [uid],
            "member_dept_ids": [],
            "project_info": None,
        }
        result = ev(f"""
            (async()=>{{
              const token = sessionStorage.getItem('meeting_token');
              const res = await fetch('/api/v1/meetings', {{
                method:'POST',
                headers:{{'Content-Type':'application/json','Authorization':'Bearer ' + token}},
                body: JSON.stringify({json.dumps(payload, ensure_ascii=False)})
              }});
              const data = await res.json().catch(()=>({{}}));
              return {{status:res.status, data}};
            }})()
        """)
        status = result.get("status")
        created = result.get("data", {}).get("data", {})
        mid = created.get("id") if isinstance(created, dict) else None
        print(f"创建会议: HTTP {status}, id={mid}, 返回={json.dumps(result.get('data'), ensure_ascii=False)[:200]}")

        if mid:
            # 验证时间被正确保存
            detail = ev(f"""
                (async()=>{{
                  const token = sessionStorage.getItem('meeting_token');
                  const res = await fetch('/api/v1/meetings/{mid}', {{headers:{{'Authorization':'Bearer ' + token}}}});
                  return await res.json();
                }})()
            """)
            d = detail.get("data", {}) if isinstance(detail, dict) else {}
            print(f"回填时间: start={d.get('meeting_time_start')}, end={d.get('meeting_time_end')}")
            # 清理
            deleted = ev(f"""
                (async()=>{{
                  const token = sessionStorage.getItem('meeting_token');
                  const res = await fetch('/api/v1/meetings/{mid}', {{method:'DELETE',
                    headers:{{'Authorization':'Bearer ' + token}}}});
                  return res.status;
                }})()
            """)
            print(f"清理测试会议: HTTP {deleted}")
        ws.close()
    finally:
        chrome.terminate()
        try:
            chrome.wait(timeout=5)
        except Exception:  # noqa: BLE001
            chrome.kill()


if __name__ == "__main__":
    main()
