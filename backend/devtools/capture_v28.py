# -*- coding: utf-8 -*-
"""v2.8.0 真出图：默认展开的输入入口 + 精简后的结果区（桌面/390）。

同时用 DOM 断言守住三条产品决策：
  1. 进入 /app 后输入框可见、不需要先点「编辑文本」；
  2. 顶栏「新建输入」把结果清空并回到输入框；
  3. 演示层组件（播放过程 / 双引擎对比）在界面上已不存在。
截图路径相对项目根，避免再产生 backend/docs 误目录。
"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)
EXE = os.path.join(
    os.environ["LOCALAPPDATA"], "ms-playwright", "chromium-1248", "chrome-win64", "chrome.exe"
)
BASE = "http://127.0.0.1:8000"


def shot(pg, name):
    path = OUT / name
    pg.screenshot(path=str(path), full_page=True)
    overflow = pg.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    print(f"{name}: saved, horizontal overflow = {overflow}px")


def check(pg, label, cond):
    status = "PASS" if cond else "FAIL"
    print(f"[{status}] {label}")
    assert cond, label


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=EXE, headless=True)
        for width, height, suffix in ((1440, 900, ""), (390, 844, "-390")):
            pg = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(f"{BASE}/app", wait_until="networkidle")
            pg.wait_for_timeout(1500)

            # 1. 默认展开：textarea 可见，且没有收窄摘要卡
            ta = pg.locator(".wb-textarea textarea")
            check(pg, f"{width} 输入框默认可见", ta.count() > 0 and ta.first.is_visible())
            check(pg, f"{width} 无自动收窄摘要卡", pg.locator(".compact-panel").count() == 0)

            # 2. 演示层已删除
            body = pg.locator("body").inner_text()
            check(pg, f"{width} 无「播放过程」", "播放过程" not in body)
            pg.locator(".btn-quiet", has_text="更多").first.click()
            pg.wait_for_timeout(300)
            menu = pg.locator(".export-menu:visible").first.inner_text()
            check(pg, f"{width} 无「双引擎对比」菜单", "双引擎对比" not in menu)
            pg.keyboard.press("Escape")
            pg.mouse.click(700, 400)  # 点空白处收起下拉，避免遮住结果区
            pg.wait_for_timeout(300)

            # 3. 结果区有内容后，输入框仍在
            check(pg, f"{width} 抽取结果已载入", pg.locator(".result-body").count() > 0)
            check(pg, f"{width} 结果出现后输入框仍可见", ta.first.is_visible())
            shot(pg, f"50-workbench-input-default{suffix}.png")

            # 4. 顶栏「新建输入」复位
            pg.locator(".btn-quiet", has_text="新建输入").first.click()
            pg.wait_for_timeout(500)
            check(pg, f"{width} 新建输入后结果清空", pg.locator(".result-body").count() == 0)
            check(pg, f"{width} 新建输入后输入框可见", ta.first.is_visible() and ta.first.input_value() == "")
            shot(pg, f"51-workbench-new-input{suffix}.png")

            check(pg, f"{width} 无 JS 运行时错误", not errors)
            pg.close()
        browser.close()


if __name__ == "__main__":
    main()
