# -*- coding: utf-8 -*-
"""属性句、把被句与片段边界回归（对应 3.11.0 通用矩阵）。"""

from __future__ import annotations

from app.nlp.pipeline import analyze
from app.nlp.trace import trace_analyze


def _rels(text: str):
    result = analyze(text)
    return [
        (r["head"], r["relation"], r["relation_label"], r["tail"], r["rule_base"])
        for r in result["relations"]
    ]


def test_adjective_attribute_sentence():
    result = analyze("动物世界很奇妙")
    assert [(e["text"], e["type"], e["source"]) for e in result["entities"]] == [
        ("动物世界", "CONCEPT", "attr"),
        ("奇妙", "ATTR", "attr"),
    ]
    assert _rels("动物世界很奇妙") == [
        ("动物世界", "has_attr", "属性", "奇妙", "attr"),
    ]


def test_attribute_variants_and_head_cleaning():
    assert _rels("小明的房间非常干净") == [("房间", "has_attr", "属性", "干净", "attr")]
    assert _rels("妈妈做的饭很好吃") == [("饭", "has_attr", "属性", "好吃", "attr")]
    assert _rels("他今天非常开心") == [("他", "has_attr", "属性", "开心", "attr")]
    assert _rels("香蕉是黄色的") == [("香蕉", "has_attr", "属性", "黄色", "attr")]
    assert _rels("这个西瓜又大又红") == [
        ("西瓜", "has_attr", "属性", "大", "attr"),
        ("西瓜", "has_attr", "属性", "红", "attr"),
    ]


def test_attribute_skips_negative_question_and_bare_adjective():
    for text in ("小明不聪明", "天气很冷吗", "这朵花不漂亮", "他很聪明吗", "他的脸红了"):
        assert _rels(text) == [], text


def test_ba_and_bei_voice_restore_roles():
    assert _rels("小明把小红打了") == [("小明", "action", "打", "小红", "open")]
    assert _rels("小红被小明打了") == [("小明", "action", "打", "小红", "open")]
    assert _rels("猪猪侠被灰太狼抓走了") == [("灰太狼", "action", "抓走", "猪猪侠", "open")]


def test_pronoun_and_time_subject_in_open_clause():
    assert _rels("昨天小明去了北京") == [("小明", "action", "去", "北京", "open")]
    assert _rels("我们可以去上海") == [("我们", "action", "去", "上海", "open")]
    assert _rels("昨天小明去了北京，今天他去了上海") == [
        ("小明", "action", "去", "北京", "open"),
        ("小明", "action", "去", "上海", "open"),
    ]


def test_negation_not_backfilled_as_entity():
    result = analyze("小明不喜欢小红")
    assert result["relations"] == []
    assert all(e["text"] != "小明不" for e in result["entities"])


def test_fragment_outputs_no_relation():
    for text in ("腾讯收购", "喜欢猪猪侠", "在北京工作", "小明喜欢", "好好学习", "很漂亮"):
        assert _rels(text) == [], text


def test_trace_has_attr_stage_and_matches_analyze():
    data = trace_analyze("动物世界很奇妙")
    stages = {s["key"]: s for s in data["stages"]}
    assert stages["attr"]["status"] == "ok"
    assert stages["attr"]["summary"] == "1 条关系"
    expected = analyze("动物世界很奇妙")
    data["result"]["stats"].pop("elapsed_ms")
    expected["stats"].pop("elapsed_ms")
    assert data["result"] == expected
