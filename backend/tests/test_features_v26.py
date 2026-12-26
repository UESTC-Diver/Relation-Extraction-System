# -*- coding: utf-8 -*-
"""前端交付回归：版本号、SPA 路由回落与构建产物完整性。

v3.0 收敛为「首页 / 工作台 / 原理说明」三个入口，路由清单随之更新。
"""

from __future__ import annotations

import re

import pytest

from app import main
from app.main import FRONTEND_DIST


def test_version_bumped(client):
    """断言「不低于 3.0.0」而不是写死版本号，避免每发一版都要来改这行。"""
    assert re.match(r"^\d+\.\d+\.\d+$", main.VERSION)
    assert tuple(int(x) for x in main.VERSION.split(".")) >= (3, 0, 0)
    health = client.get("/api/health").json()
    assert health["version"] == main.VERSION


def test_spa_routes_still_serve_index(client):
    """页面依赖每个路由都回落到同一个 index.html，否则 SPA 导航会白屏。"""
    if not (FRONTEND_DIST / "index.html").exists():
        pytest.skip("frontend/dist 未构建（构建产物不入版本库），先 cd frontend && npm run build")
    index = client.get("/").text
    assert '<div id="app"></div>' in index
    for path in ("/app", "/theory", "/some-unknown-path"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert '<div id="app"></div>' in resp.text


def test_frontend_assets_present(client):
    """新组件和样式必须真的进了构建产物，避免只改了 src 没重建 dist。"""
    if not (FRONTEND_DIST / "index.html").exists():
        pytest.skip("frontend/dist 未构建（构建产物不入版本库），先 cd frontend && npm run build")
    index = client.get("/").text
    assets = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', index)
    assert assets
    for asset in assets:
        resp = client.get(asset)
        assert resp.status_code == 200, asset
