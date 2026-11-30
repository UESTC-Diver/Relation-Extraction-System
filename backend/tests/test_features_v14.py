# -*- coding: utf-8 -*-
"""上线安全集回归：CORS 白名单、请求体上限、限流、文件魔数校验与 PDF 页上限。

v3.0 下线复核 → 定稿 → 分享闭环后，本文件只保留与传输 / 输入安全相关的断言。
"""

from __future__ import annotations

import pytest

from app import security


def test_health_version_and_cors_default(client):
    from app.main import VERSION

    assert client.get("/api/health").json()["version"] == VERSION
    # 默认白名单不含 *，陌生来源拿不到 CORS 放行头
    res = client.options(
        "/api/extract",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in res.headers


def test_body_size_limit(client, monkeypatch):
    monkeypatch.setenv("APP_MAX_BODY_BYTES", "1024")
    r = client.post("/api/extract", json={"text": "腾讯" * 500, "save": False})
    assert r.status_code == 413


def test_rate_limit_per_ip(client, monkeypatch):
    monkeypatch.setenv("APP_RATE_LIMIT_PER_MIN", "2")
    security.limiter._hits.clear()
    codes = [client.get("/api/health").status_code for _ in range(4)]
    assert codes[:2] == [200, 200]
    assert 429 in codes
    security.limiter._hits.clear()


def test_upload_rejects_forged_magic_bytes(client):
    r = client.post(
        "/api/extract/file?save=false",
        files={"file": ("fake.pdf", b"this is not a pdf", "application/pdf")},
    )
    assert r.status_code == 400
    assert "不是有效的 PDF" in r.json()["detail"]
    r = client.post(
        "/api/extract/file?save=false",
        files={"file": ("fake.docx", b"not a zip", "application/octet-stream")},
    )
    assert r.status_code == 400
    assert "不是有效的 DOCX" in r.json()["detail"]


def test_pdf_page_ceiling(client):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    for _ in range(61):
        doc.new_page().insert_text((50, 50), "hello")
    payload = doc.tobytes()
    doc.close()
    r = client.post(
        "/api/extract/file?save=false",
        files={"file": ("many.pdf", payload, "application/pdf")},
    )
    assert r.status_code == 413
    assert "页数过多" in r.json()["detail"]
