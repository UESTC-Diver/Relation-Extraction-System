# -*- coding: utf-8 -*-
"""系词属性兜底回归：定义问句与「A 是 B」判断句不再输出 0 实体 0 关系。"""

from __future__ import annotations

from app.nlp.pipeline import analyze
from app.nlp.trace import trace_analyze


def test_definition_and_copula_sentence():
    result = analyze("什么是星座，我是射手座，他是狮子座")
    entities = [(e["text"], e["type"], e["source"]) for e in result["entities"]]
    assert entities == [
        ("星座", "CONCEPT", "copula"),
        ("我", "PERSON", "copula"),
        ("射手座", "CONCEPT", "copula"),
        ("他", "PERSON", "copula"),
        ("狮子座", "CONCEPT", "copula"),
    ]
    relations = [
        (r["head"], r["relation"], r["relation_label"], r["tail"], r["rule_base"])
        for r in result["relations"]
    ]
    assert relations == [
        ("我", "is_a", "是", "射手座", "copula"),
        ("他", "is_a", "是", "狮子座", "copula"),
    ]
    assert result["entity_type_counts"]["CONCEPT"] == 3
    assert result["entity_type_counts"]["PERSON"] == 2
    assert result["relations"][0]["explanation"]["strategy_key"] == "copula"


def test_copula_strips_measure_word_and_uses_meaningful_label():
    result = analyze("小明是一名老师")
    assert [(r["head"], r["tail"]) for r in result["relations"]] == [("小明", "老师")]
    assert analyze("鲸鱼属于哺乳动物")["relations"][0]["relation_label"] == "属于"


def test_copula_definition_question_only_adds_concept():
    result = analyze("什么是人工智能")
    assert [(e["text"], e["type"]) for e in result["entities"]] == [("人工智能", "CONCEPT")]
    assert result["relations"] == []


def test_copula_replaces_contained_short_entity():
    result = analyze("小明是中国人")
    assert [(e["text"], e["type"]) for e in result["entities"]] == [
        ("小明", "PERSON"), ("中国人", "CONCEPT"),
    ]
    assert [e["text"] for e in result["entities"]].count("中国") == 0


def test_copula_skips_negative_and_adjective_predicates():
    for text in ("我不是老师", "苹果是红的", "他是学生吗"):
        result = analyze(text)
        assert result["relations"] == [], text


def test_trace_has_copula_stage_and_matches_analyze():
    data = trace_analyze("小明是学生")
    stages = {s["key"]: s for s in data["stages"]}
    assert stages["copula"]["status"] == "ok"
    assert stages["copula"]["summary"] == "1 条关系"
    expected = analyze("小明是学生")
    data["result"]["stats"].pop("elapsed_ms")
    expected["stats"].pop("elapsed_ms")
    assert data["result"] == expected
