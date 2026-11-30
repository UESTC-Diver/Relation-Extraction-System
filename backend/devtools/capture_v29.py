# -*- coding: utf-8 -*-
"""2.9.0 真浏览器验证：甄别/断言已下线、品牌名统一、两档视口无溢出。"""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
SHOTS = Path(__file__).resolve().parents[2] / "docs" / "screenshots"
CHROME = os.path.join(
    os.environ["LOCALAPPDATA"], "ms-playwright", "chromium-1248", "chrome-win64", "chrome.exe"
)
errors = []
checks = []


def check(page, label, condition):
    ok = bool(condition)
    checks.append((label, ok))
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        errors.append(label)


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME, headless=True)
        for width in (1440, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            js_errors = []
            page.on("pageerror", lambda err: js_errors.append(str(err)))

            # 首页
            page.goto(BASE, wait_until="networkidle")
            page.wait_for_timeout(800)
            landing = page.locator("body").inner_text()
            check(page, f"{width} 首页无「信息甄别」入口", "信息甄别" not in landing)
            check(page, f"{width} 首页品牌名已改", "文本关系抽取系统" in landing)
            check(page, f"{width} 首页无联网口径", "联网核验" not in landing)
            check(page, f"{width} 首页无横向溢出",
                  page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            page.screenshot(path=str(SHOTS / f"52-landing-v29-{width}.png"), full_page=True)

            # /verify 路由应回落到 404
            page.goto(BASE + "/verify", wait_until="networkidle")
            page.wait_for_timeout(500)
            body = page.locator("body").inner_text()
            check(page, f"{width} /verify 已下线", "这一页不存在" in body or "404" in body)

            # 工作台
            page.goto(BASE + "/app", wait_until="networkidle")
            page.wait_for_timeout(1400)
            app_text = page.locator("body").inner_text()
            check(page, f"{width} 输入框默认可见", page.locator(".wb-textarea textarea").first.is_visible())
            check(page, f"{width} 无断言筛选", "仅事实" not in app_text and "仅非事实" not in app_text)
            check(page, f"{width} 无不实联网口径", "联网核验" not in app_text)
            check(page, f"{width} 工作台无横向溢出",
                  page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            check(page, f"{width} 0 JS 错误", len(js_errors) == 0)
            page.screenshot(path=str(SHOTS / f"53-workbench-v29-{width}.png"), full_page=False)
            page.close()
        browser.close()

    passed = sum(1 for _, ok in checks if ok)
    print(f"\n{passed}/{len(checks)} checks passed")
    if errors:
        raise SystemExit("FAILURES: " + ", ".join(errors))


if __name__ == "__main__":
    main()
