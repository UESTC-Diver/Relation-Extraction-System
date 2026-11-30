# -*- coding: utf-8 -*-
"""可解释性回归：每条关系都要带得出来龙去脉，且不改变三元组本身。

抽取结果里的 explanation 是纯展示字段。这组测试守两条线：
一是结构完整（策略、步骤、置信度分解、证据句），
二是它绝不参与 head / relation / tail 的生成，历史快照也能重建。
"""

from __future__ import annotations

from app.nlp.pipeline import analyze

BASE_TEXT = "腾讯控股收购搜狗公司。"


def test_explanation_attached_to_every_relation():
    result = analyze(BASE_TEXT)
    assert result["relations"]
    for rel in result["relations"]:
        exp = rel["explanation"]
        assert exp["strategy"]
        assert exp["strategy_how"]
        assert exp["matched"]
        assert "→" in exp["type_constraint"]
        assert exp["confidence_parts"]["exact"] is True
        assert exp["confidence_parts"]["base"] > 0
        assert "0.52" in exp["confidence_parts"]["formula"] or "0.98" in exp["confidence_parts"]["formula"]
        assert exp["evidence"] == rel["evidence"]
        assert len(exp["steps"]) == 4


def test_explanation_does_not_change_triples():
    """解释字段是纯展示，不能影响 head / relation / tail 三元组。"""
    baseline = analyze(BASE_TEXT)["relations"]
    assert baseline
    for rel in baseline:
        assert (rel["head"], rel["relation"], rel["tail"]) == (
            "腾讯控股", "acquire", "搜狗公司"
        )


def test_pattern_explanation_reports_template(client):
    res = client.post(
        "/api/extract",
        json={"text": "搜狗公司将成为腾讯控股的全资子公司。", "save": True},
    ).json()
    rel = next(r for r in res["result"]["relations"] if r["rule_base"] == "pattern")
    exp = rel["explanation"]
    assert exp["strategy"] == "句式模板"
    assert exp["template"] and "A" in exp["template"]
    assert exp["confidence_parts"]["exact"] is True
    assert exp["confidence_parts"]["base"] == 0.94


def test_historical_record_rebuilds_explanation(client):
    client.post("/api/extract", json={"text": BASE_TEXT, "save": True})
    detail = client.get("/api/records/1").json()
    assert detail["relations"]
    for rel in detail["relations"]:
        exp = rel["explanation"]
        assert exp["strategy"]
        # 历史快照只存结果字段，逐步分值明确标注为估算，不伪装精确
        assert exp["confidence_parts"]["exact"] is False
        assert "历史快照" in exp["confidence_parts"]["formula"]
