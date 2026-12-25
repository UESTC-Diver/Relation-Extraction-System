# -*- coding: utf-8 -*-
"""通用日常句式回归：131 条矩阵用例必须全过，覆盖完整句 / 变体 / 长句 / 片段 / 属性句 / 负例。"""

from __future__ import annotations

from app.nlp.pipeline import analyze
from eval.general_eval import run


def test_general_cases_all_pass():
    report = run()
    failed = [c for c in report["cases"] if not c["passed"]]
    assert report["failed"] == 0, failed
    assert set(report["by_category"]) == {
        "A 完整陈述句", "B 句式变体", "C 多分句长句",
        "D 不完整片段", "E 属性与判断句", "F 负例",
    }
    assert all(b["failed"] == 0 for b in report["by_category"].values())
    assert report["total"] == 131


def test_plain_daily_sentences_work_without_config():
    result = analyze("喜羊羊喜欢灰太狼")
    assert {(e["text"], e["type"]) for e in result["entities"]} == {
        ("喜羊羊", "PERSON"), ("灰太狼", "PERSON"),
    }
    assert [(r["head"], r["relation"], r["tail"]) for r in result["relations"]] == [
        ("喜羊羊", "fond", "灰太狼"),
    ]


def test_backfill_marks_source_and_confidence():
    result = analyze("猪猪侠爱吃棒棒糖")
    by_text = {e["text"]: e for e in result["entities"]}
    assert by_text["猪猪侠"]["source"] == "trigger"
    assert by_text["棒棒糖"]["source"] == "trigger"
    assert by_text["猪猪侠"]["type"] == "PERSON"
    assert by_text["棒棒糖"]["type"] == "PRODUCT"
