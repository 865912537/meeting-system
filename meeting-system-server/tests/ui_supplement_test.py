"""浏览器 UI 专项补测：负责人意见、被反馈单位、基础信息、附件上传/下载。

使用本机 Chrome 的 DevTools Protocol，不依赖 Selenium/Playwright。
运行前需保证：后端 127.0.0.1:8000、前端 127.0.0.1:5173 已启动。
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

import websocket

from pdf_fixture import validate_download, write_pdf

BASE = "http://127.0.0.1:5173"
API_LOGIN = "http://127.0.0.1:8000/api/v1/auth/login"
MEETING_ID = 5
CDP_PORT = 9333
ROOT = Path(r"D:\开发\workbuddy_会议系统")
EVIDENCE_DIR = ROOT / "ui补测证据"
DOWNLOAD_DIR = EVIDENCE_DIR / "下载"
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
            raw = self.ws.recv()
            msg = json.loads(raw)
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method} failed: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)
        raise TimeoutError(f"CDP timeout: {method}")

    def evaluate(self, expression: str, await_promise: bool = False) -> Any:
        result = self.send("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": await_promise,
            "userGesture": True,
        })
        if "exceptionDetails" in result:
            raise RuntimeError(json.dumps(result["exceptionDetails"], ensure_ascii=False))
        return result.get("result", {}).get("value")

    def navigate(self, url: str) -> None:
        self.send("Page.navigate", {"url": url})

    def screenshot(self, name: str) -> str:
        data = self.send("Page.captureScreenshot", {
            "format": "png",
            "captureBeyondViewport": True,
        }, timeout=60)["data"]
        path = EVIDENCE_DIR / name
        path.write_bytes(base64.b64decode(data))
        return str(path)

    def set_file_input(self, marker: str, file_path: Path) -> None:
        doc = self.send("DOM.getDocument", {"depth": -1})
        node = self.send("DOM.querySelector", {
            "nodeId": doc["root"]["nodeId"],
            "selector": f'input[type=file][data-ui-test="{marker}"]',
        })
        if not node.get("nodeId"):
            raise RuntimeError(f"未找到文件输入框: {marker}")
        self.send("DOM.setFileInputFiles", {
            "files": [str(file_path)],
            "nodeId": node["nodeId"],
        })


JS_VISIBLE = """
var __visible = (el) => !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length));
"""

JS_FIND = JS_VISIBLE + """
var __norm = (s) => (s || '').replace(/\\s+/g, '');
var __findText = (selector, text) => Array.from(document.querySelectorAll(selector))
  .find(el => __visible(el) && __norm(el.innerText || el.textContent || '').includes(__norm(text)));
"""

JS_SET_VALUE = JS_VISIBLE + """
var __setValue = (el, value) => {
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
  setter.call(el, value);
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
};
"""


def wait_for(cdp: CDP, expression: str, timeout: int = 20, description: str = "条件") -> Any:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = cdp.evaluate(expression)
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        if isinstance(last, str) and ("Error" in last or "error" in last):
            last = None
        if last:
            return last
        time.sleep(0.25)
    raise TimeoutError(f"等待超时：{description}，最后值={last!r}")


def click_text(cdp: CDP, selector: str, text: str, description: str) -> None:
    expr = JS_FIND + f"""
(() => {{
  const el = __findText({json.dumps(selector)}, {json.dumps(text)});
  if (!el) return false;
  el.click();
  return true;
}})()
"""
    if not wait_for(cdp, expr, timeout=15, description=f"点击 {description}"):
        raise RuntimeError(f"找不到可点击元素：{description}")
    time.sleep(0.4)


def type_into_marked(cdp: CDP, marker: str, value: str) -> None:
    focus_expr = f"""
(() => {{
  const el = document.querySelector('[data-ui-fill=' + JSON.stringify({json.dumps(marker)}) + ']');
  if (!el) return false;
  el.focus();
  if (typeof el.select === 'function') el.select();
  return true;
}})()
"""
    if not cdp.evaluate(focus_expr):
        raise RuntimeError(f"无法聚焦输入框：{marker}")
    cdp.send("Input.insertText", {"text": value})
    time.sleep(0.15)


def fill_placeholder(cdp: CDP, placeholder: str, value: str, description: str) -> None:
    expr = JS_VISIBLE + f"""
(() => {{
  const el = Array.from(document.querySelectorAll('input,textarea'))
    .find(x => __visible(x) && (x.placeholder || '').includes({json.dumps(placeholder)}));
  if (!el) return false;
  el.focus();
  if (typeof el.select === 'function') el.select();
  return true;
}})()
"""
    if not wait_for(cdp, expr, timeout=15, description=f"定位 {description}"):
        raise RuntimeError(f"找不到输入框：{description}")
    active = cdp.evaluate("document.activeElement && {tag:document.activeElement.tagName, placeholder:document.activeElement.placeholder, type:document.activeElement.type}")
    print(f"当前焦点：{active}", flush=True)
    cdp.send("Input.insertText", {"text": value})
    time.sleep(0.15)


def fill_label(cdp: CDP, label: str, value: str, description: str) -> None:
    expr = JS_VISIBLE + f"""
(() => {{
  const item = Array.from(document.querySelectorAll('.ant-modal .ant-form-item'))
    .find(x => __visible(x) && (x.querySelector('.ant-form-item-label')?.innerText || '').includes({json.dumps(label)}));
  const el = item?.querySelector('input,textarea');
  if (!el) return false;
  el.focus();
  if (typeof el.select === 'function') el.select();
  return true;
}})()
"""
    if not wait_for(cdp, expr, timeout=15, description=f"定位 {description}"):
        raise RuntimeError(f"找不到表单项：{description}")
    cdp.send("Input.insertText", {"text": value})
    time.sleep(0.15)


def click_card_button(cdp: CDP, card_title: str, button_text: str, description: str) -> None:
    expr = JS_VISIBLE + f"""
(() => {{
  const card = Array.from(document.querySelectorAll('.ant-card')).find(c =>
    __visible(c) && (c.querySelector('.ant-card-head-title')?.innerText || '').includes({json.dumps(card_title)}));
  const btn = Array.from(card?.querySelectorAll('button') || []).find(b =>
    __visible(b) && (b.innerText || '').includes({json.dumps(button_text)}));
  if (!btn) return false;
  btn.click();
  return true;
}})()
"""
    if not wait_for(cdp, expr, timeout=15, description=f"点击 {description}"):
        raise RuntimeError(f"找不到卡片按钮：{description}")
    time.sleep(0.5)


def select_tree_option(cdp: CDP, placeholder: str, option_text: str, description: str) -> None:
    open_expr = JS_VISIBLE + f"""
(() => {{
  const select = Array.from(document.querySelectorAll('.ant-select'))
    .find(x => __visible(x) && ((x.querySelector('.ant-select-selection-placeholder')?.innerText || '') + ' ' + x.innerText).includes({json.dumps(placeholder)}));
  const selector = select?.querySelector('.ant-select-selector');
  if (!selector) return false;
  selector.dispatchEvent(new MouseEvent('mousedown', {{ bubbles: true, button: 0, buttons: 1 }}));
  selector.dispatchEvent(new MouseEvent('mouseup', {{ bubbles: true, button: 0, buttons: 0 }}));
  selector.dispatchEvent(new MouseEvent('click', {{ bubbles: true, button: 0 }}));
  return true;
}})()
"""
    if not wait_for(cdp, open_expr, timeout=15, description=f"展开 {description}"):
        raise RuntimeError(f"找不到下拉框：{description}")
    time.sleep(0.8)
    expr = JS_VISIBLE + f"""
(() => {{
  const nodes = Array.from(document.querySelectorAll('.ant-select-dropdown .ant-select-tree-node-content-wrapper, .ant-select-dropdown .ant-select-tree-title'))
    .filter(__visible);
  const node = nodes.find(n => (n.innerText || n.textContent || '').trim() === {json.dumps(option_text)})
    || nodes.find(n => (n.innerText || n.textContent || '').includes({json.dumps(option_text)}));
  if (!node) return false;
  node.click();
  return true;
}})()
"""
    try:
        ok = wait_for(cdp, expr, timeout=8, description=f"选择 {description}")
    except TimeoutError:
        ok = False
    if not ok:
        debug = cdp.evaluate("Array.from(document.querySelectorAll('.ant-select-dropdown')).map(d => ({text:d.innerText.slice(0,1000), html:d.outerHTML.slice(0,1000)}))")
        modal = cdp.evaluate("Array.from(document.querySelectorAll('.ant-modal')).map(m => m.innerText.slice(0,1000))")
        selects = cdp.evaluate("Array.from(document.querySelectorAll('.ant-select')).map(s => s.outerHTML.slice(0,600))")
        print(f"下拉框内容：{debug}", flush=True)
        print(f"弹窗内容：{modal}", flush=True)
        print(f"选择器：{selects}", flush=True)
        raise RuntimeError(f"找不到下拉选项：{description}")
    time.sleep(0.4)


def mark_file_input(cdp: CDP, marker: str, scope: str, text: str | None = None) -> None:
    scope_expr = json.dumps(scope)
    text_expr = json.dumps(text) if text is not None else "null"
    expr = JS_FIND + f"""
(() => {{
  const root = __findText('.ant-modal, .ant-form-item, .ant-card', {scope_expr})
    || Array.from(document.querySelectorAll('.ant-form-item')).find(x =>
      __visible(x) && (x.querySelector('.ant-form-item-label')?.innerText || '').includes({scope_expr}));
  if (!root) return false;
  const input = root.querySelector('input[type=file]');
  if (!input) return false;
  input.setAttribute('data-ui-test', {json.dumps(marker)});
  return true;
}})()
"""
    try:
        ok = wait_for(cdp, expr, timeout=8, description=f"标记文件输入框 {marker}")
    except TimeoutError:
        ok = False
    if not ok:
        debug = cdp.evaluate("Array.from(document.querySelectorAll('input[type=file]')).map(i => ({outer:i.outerHTML.slice(0,300), parent:i.closest('.ant-form-item')?.innerText}))")
        print(f"所有文件输入框：{debug}", flush=True)
        raise RuntimeError(f"找不到文件输入框：{marker}（scope={scope}, text={text_expr}）")


def click_download_link(cdp: CDP, file_name: str, description: str) -> None:
    expr = JS_VISIBLE + f"""
(() => {{
  const link = Array.from(document.querySelectorAll('a')).find(a =>
    __visible(a) && (a.innerText || '').includes({json.dumps(file_name)}));
  if (!link) return false;
  link.click();
  return true;
}})()
"""
    if not wait_for(cdp, expr, timeout=15, description=f"点击下载 {description}"):
        raise RuntimeError(f"找不到下载链接：{description}")
    time.sleep(0.5)


def wait_download(file_name: str, timeout: int = 25) -> Path:
    deadline = time.time() + timeout
    target = DOWNLOAD_DIR / file_name
    while time.time() < deadline:
        if target.exists() and target.stat().st_size > 0:
            return target
        candidates = [p for p in DOWNLOAD_DIR.glob(f"*{file_name}*") if p.is_file() and p.stat().st_size > 0]
        if candidates:
            return candidates[0]
        time.sleep(0.25)
    raise TimeoutError(f"下载文件未出现：{file_name}")


def login(cdp: CDP) -> None:
    cdp.navigate(f"{BASE}/login")
    wait_for(cdp, "!!document.querySelector('input.ant-input')", description="登录页加载")
    wait_for(cdp, "Array.from(document.querySelectorAll('button')).some(b => b.innerText && b.innerText.replace(/\\s+/g,'').includes('登录'))", description="登录按钮渲染")
    time.sleep(0.5)
    fill_placeholder(cdp, "用户名", "admin", "用户名")
    fill_placeholder(cdp, "密码", "123456", "密码")
    debug_values = cdp.evaluate("Array.from(document.querySelectorAll('input')).map(i => ({placeholder:i.placeholder,value:i.value}))")
    print(f"登录表单值：{debug_values}", flush=True)
    click_text(cdp, "button", "登录", "登录按钮")
    time.sleep(1)
    print(f"点击登录后：path={cdp.evaluate('location.pathname')} text={cdp.evaluate('document.body.innerText.slice(0,300)')}", flush=True)
    wait_for(cdp, "!location.pathname.includes('/login')", timeout=25, description="登录完成")
    time.sleep(0.8)


def main() -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for old in DOWNLOAD_DIR.glob("*"):
        if old.is_file():
            old.unlink()

    leader_file = EVIDENCE_DIR / "ui_leader_opinion.pdf"
    basic_file = EVIDENCE_DIR / "ui_basic_info.pdf"
    write_pdf(leader_file, "Leader Opinion Attachment", [
        "Purpose: meeting leader opinion attachment",
        "This is a valid PDF 1.4 test attachment.",
    ])
    write_pdf(basic_file, "Basic Information Attachment", [
        "Purpose: project information file field",
        "This is a valid PDF 1.4 test attachment.",
    ])

    results: list[dict[str, Any]] = []

    def record(no: str, title: str, expected: str, actual: str, ok: bool) -> None:
        results.append({
            "编号": no,
            "用例": title,
            "预期": expected,
            "实际": actual,
            "结论": "通过" if ok else "失败",
        })
        print(f"{no} {title}: {'通过' if ok else '失败'} | {actual}", flush=True)

    profile = Path(tempfile.mkdtemp(prefix="meeting-ui-cdp-"))
    chrome = subprocess.Popen([
        str(CHROME),
        "--headless=new",
        f"--remote-debugging-port={CDP_PORT}",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-gpu",
        "--window-size=1600,1200",
        "about:blank",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    cdp: CDP | None = None
    browser_cdp: CDP | None = None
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
        page_target = next((t for t in targets if t.get("type") == "page"), None)
        if not page_target:
            raise RuntimeError("Chrome 页面目标未找到")

        browser_cdp = CDP(version["webSocketDebuggerUrl"])
        cdp = CDP(page_target["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("DOM.enable")
        browser_cdp.send("Browser.setDownloadBehavior", {
            "behavior": "allow",
            "downloadPath": str(DOWNLOAD_DIR),
            "eventsEnabled": True,
        })
        cdp.send("Emulation.setDeviceMetricsOverride", {
            "width": 1600, "height": 1200, "deviceScaleFactor": 1, "mobile": False,
        })

        login(cdp)
        record("UI-S01", "登录进入系统", "跳转到首页", "已登录", True)

        cdp.navigate(f"{BASE}/meetings/{MEETING_ID}/feedback")
        wait_for(cdp, "document.body.innerText.includes('参会负责人意见')", timeout=25, description="反馈页加载")
        time.sleep(1)

        # 基础信息文本字段
        basic_checks = {
            "UI-S02": ("建筑名称", "UI补测-鹿城路口改造"),
            "UI-S03": ("业主单位", "UI补测-市住建局"),
            "UI-S04": ("建筑面积详情", "建筑面积 12000㎡，地下 1 层"),
            "UI-S05": ("拟启时间", "2026-12-10"),
        }
        for no, (label, value) in basic_checks.items():
            present = bool(cdp.evaluate(f"document.body.innerText.includes({json.dumps(value)})"))
            record(no, f"基础信息显示：{label}", f"显示 {value}", value if present else "未显示", present)

        screenshot_before = cdp.screenshot("01-反馈页-四项补测前.png")
        print(f"截图：{screenshot_before}", flush=True)

        # 参会负责人意见：UI 新增 + 附件上传
        click_card_button(cdp, "参会负责人意见", "添加", "参会负责人意见添加按钮")
        wait_for(cdp, "document.body.innerText.includes('添加参会负责人意见')", timeout=15, description="负责人意见弹窗")
        select_tree_option(cdp, "选择审查单位", "温州支队办公室", "审查单位")
        fill_label(cdp, "审查意见", "UI补测-负责人意见：基础信息与附件专项复核通过。", "负责人意见内容")
        click_text(cdp, ".ant-modal-footer button", "保存", "负责人意见保存")
        wait_for(cdp, "document.body.innerText.includes('保存成功，可继续上传附件')", timeout=20, description="负责人意见保存成功")
        record("UI-S06", "UI 新增参会负责人意见", "保存成功并可继续上传附件", "保存成功，弹窗停留在附件区", True)

        mark_file_input(cdp, "leader-upload", "编辑参会负责人意见", "附件")
        cdp.set_file_input("leader-upload", leader_file)
        wait_for(cdp, "document.body.innerText.includes('上传成功')", timeout=25, description="负责人意见附件上传")
        uploaded = bool(cdp.evaluate("document.body.innerText.includes('ui_leader_opinion.pdf')"))
        record("UI-S07", "UI 上传负责人意见附件", "附件列表出现 ui_leader_opinion.pdf", "已显示" if uploaded else "未显示", uploaded)

        # 负责人意见附件下载
        click_download_link(cdp, "ui_leader_opinion.pdf", "负责人意见附件")
        downloaded = wait_download("ui_leader_opinion.pdf")
        leader_valid, leader_reason = validate_download(downloaded, leader_file)
        record("UI-S08", "UI 下载负责人意见附件", "合法 PDF 且与源文件字节一致", leader_reason, leader_valid)

        # 关闭意见弹窗
        click_text(cdp, ".ant-modal-footer button", "取消", "关闭负责人意见弹窗")
        time.sleep(0.5)

        # 被反馈单位信息：UI 新增
        click_card_button(cdp, "被反馈单位信息", "添加", "被反馈单位添加按钮")
        wait_for(cdp, "document.body.innerText.includes('添加被反馈单位信息')", timeout=15, description="被反馈单位弹窗")
        fill_label(cdp, "被反馈单位", "UI补测-市交通局", "被反馈单位")
        fill_label(cdp, "被反馈人", "李四", "被反馈人")
        fill_label(cdp, "联系方式", "13900000000", "联系方式")
        click_text(cdp, ".ant-modal-footer button", "保存", "被反馈单位保存")
        wait_for(cdp, "document.body.innerText.includes('UI补测-市交通局')", timeout=20, description="被反馈单位保存成功")
        record("UI-S09", "UI 新增被反馈单位信息", "列表显示 UI补测-市交通局", "已显示", True)

        # 基础信息文件字段：在编辑页上传项目资料附件
        cdp.navigate(f"{BASE}/meetings/{MEETING_ID}/edit")
        wait_for(cdp, "document.body.innerText.includes('项目资料')", timeout=25, description="会议编辑页加载")
        time.sleep(1)
        mark_file_input(cdp, "basic-upload", "项目资料", "上传附件")
        cdp.set_file_input("basic-upload", basic_file)
        wait_for(cdp, "document.body.innerText.includes('上传成功')", timeout=25, description="项目资料附件上传")
        record("UI-S10", "UI 上传基础信息项目资料附件", "上传成功", "页面提示上传成功", True)

        # 回到反馈页验证基础信息附件显示并下载
        cdp.navigate(f"{BASE}/meetings/{MEETING_ID}/feedback")
        wait_for(cdp, "document.body.innerText.includes('ui_basic_info.pdf')", timeout=25, description="反馈页项目资料附件")
        record("UI-S11", "基础信息文件字段显示附件", "显示 ui_basic_info.pdf", "已显示", True)

        click_download_link(cdp, "ui_basic_info.pdf", "基础信息附件")
        downloaded_basic = wait_download("ui_basic_info.pdf")
        basic_valid, basic_reason = validate_download(downloaded_basic, basic_file)
        record("UI-S12", "UI 下载基础信息项目资料附件", "合法 PDF 且与源文件字节一致", basic_reason, basic_valid)

        screenshot_after = cdp.screenshot("02-反馈页-四项补测后.png")
        print(f"截图：{screenshot_after}", flush=True)

        report = {
            "执行时间": time.strftime("%Y-%m-%d %H:%M:%S"),
            "会议": MEETING_ID,
            "用例数": len(results),
            "通过": sum(r["结论"] == "通过" for r in results),
            "失败": sum(r["结论"] == "失败" for r in results),
            "明细": results,
        }
        (EVIDENCE_DIR / "ui_supplement_results.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    finally:
        for conn in (cdp, browser_cdp):
            if conn:
                try:
                    conn.ws.close()
                except Exception:  # noqa: BLE001
                    pass
        chrome.terminate()
        try:
            chrome.wait(timeout=10)
        except Exception:  # noqa: BLE001
            chrome.kill()


if __name__ == "__main__":
    main()
