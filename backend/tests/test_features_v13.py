# -*- coding: utf-8 -*-
"""1.3.0 起沿用至今的主干回归：版本、评测、实体校正与多格式上传。

v3.0 下线知识库、复核、项目包、离线报告与后台任务后，本文件只保留
仍由 /api 提供的能力。
"""

from __future__ import annotations

import io

import pytest

TEXT_A = "腾讯控股宣布收购搜狗公司，搜狗将成为腾讯控股的全资子公司。"
TEXT_B = "阿里巴巴集团投资饿了么公司，双方签署战略合作协议。"


def seed(client, texts=(TEXT_A, TEXT_B)):
    ids = []
    for i, text in enumerate(texts):
        r = client.post("/api/extract", json={"text": text, "title": f"文档{i + 1}", "save": True})
        assert r.status_code == 200
        ids.append(r.json()["record_id"])
    return ids


def test_health_reports_new_version(client):
    from app.main import VERSION

    data = client.get("/api/health").json()
    assert data["version"] == VERSION
    assert data["status"] == "ok"


def test_eval_endpoint_and_history(client):
    from app.nlp.evaluation import load_gold

    gold_total = len(load_gold())
    assert gold_total >= 20
    assert client.get("/api/eval/gold").json()["total"] == gold_total
    result = client.post("/api/eval", json={"save": True}).json()
    assert result["run_id"] is not None
    report = result["report"]
    assert report["cases"] == gold_total
    assert 0 <= report["f1"] <= 1
    assert "per_relation" in report and "misses" in report

    history = client.get("/api/eval/runs").json()
    assert history["total"] >= 1
    detail = client.get(f"/api/eval/runs/{result['run_id']}").json()
    assert detail["report"]["f1"] == report["f1"]
    assert client.get("/api/eval/runs/999999").status_code == 404


def test_eval_accepts_custom_cases(client):
    cases = [{
        "id": "custom-1", "title": "自测", "text": TEXT_A,
        "relations": [["腾讯控股", "acquire", "搜狗公司"]],
    }]
    report = client.post("/api/eval", json={"cases": cases, "save": False}).json()["report"]
    assert report["cases"] == 1
    assert report["gold_total"] == 1


def test_entity_correction_writes_back(client):
    rid = seed(client, (TEXT_A,))[0]
    record = client.get(f"/api/records/{rid}").json()
    entities = [{**e, "canonical": e.get("canonical") or e.get("text")} for e in record["entities"][:2]]
    assert entities
    r = client.put(f"/api/records/{rid}/entities", json={
        "entities": entities,
        "corrections": [{"original": entities[0]["text"], "corrected": entities[0]["canonical"], "type": "ORG"}],
    })
    assert r.status_code == 200
    assert r.json()["entity_count"] == len(entities)
    assert client.put(f"/api/records/{rid}/entities", json={
        "entities": [{"text": "x", "type": "BAD"}],
    }).status_code == 400


def test_pdf_upload(client):
    pymupdf = pytest.importorskip("pymupdf")
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Tencent acquired Sogou.")
    raw = doc.tobytes()
    doc.close()
    r = client.post("/api/extract/file?save=false", files={"file": ("note.pdf", raw, "application/pdf")})
    assert r.status_code == 200, r.text
    assert "Tencent" in r.json()["result"]["text"]


def test_docx_upload(client):
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("腾讯控股宣布收购搜狗公司。")
    buf = io.BytesIO()
    document.save(buf)
    r = client.post("/api/extract/file?save=false", files={
        "file": ("note.docx", buf.getvalue(), "application/octet-stream"),
    })
    assert r.status_code == 200, r.text
    assert "腾讯控股" in r.json()["result"]["text"]
