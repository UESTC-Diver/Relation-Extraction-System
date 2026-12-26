# -*- coding: utf-8 -*-
"""文艺 / 口语句形容词属性扩展回归（3.17.0）。"""

from __future__ import annotations

from app.nlp.pipeline import analyze


def _result(text: str):
    return analyze(text, use_model=False, use_llm=False)


def _rels(text: str):
    return [
        (r["head"], r["relation"], r["relation_label"], r["tail"], r["rule_base"])
        for r in _result(text)["relations"]
    ]


def test_bare_adjective_predicates():
    assert _rels("夜色温柔。") == [("夜色", "has_attr", "属性", "温柔", "attr")]
    assert _rels("岁月静好。") == [("岁月", "has_attr", "属性", "静好", "attr")]
    assert _rels("阳光正好，微风不燥。") == [
        ("阳光", "has_attr", "属性", "正好", "attr"),
    ]
    assert _rels("生活明朗，万物可爱。") == [
        ("生活", "has_attr", "属性", "明朗", "attr"),
        ("万物", "has_attr", "属性", "可爱", "attr"),
    ]
    # 主语尾部的频度 / 强调状语不并进实体（「日子大多平淡」「专注本身就很有力量」）
    assert _rels("日子大多平淡，可细碎的专注本身就很有力量。") == [
        ("日子", "has_attr", "属性", "平淡", "attr"),
        ("专注", "has_attr", "属性", "有力量", "attr"),
    ]


def test_degree_adverb_and_tail_particles():
    for text, head, tail in (
        ("咖啡有点苦。", "咖啡", "苦"),
        ("天气越来越冷了。", "天气", "冷"),
        ("这朵花太美了。", "花", "美"),
        ("他也很开心。", "他", "开心"),
        ("这朵花美极了。", "花", "美"),
        ("风也温柔了起来。", "风", "温柔"),
    ):
        assert _rels(text) == [(head, "has_attr", "属性", tail, "attr")], text


def test_reduplicated_adjective_with_de():
    assert _rels("心里暖暖的。") == [("心里", "has_attr", "属性", "暖暖", "attr")]
    assert _rels("云朵软软的。") == [("云朵", "has_attr", "属性", "软软", "attr")]
    assert _rels("星星亮晶晶的。") == [
        ("星星", "has_attr", "属性", "亮晶晶", "attr"),
    ]
    assert _rels("日子甜甜的。") == [("日子", "has_attr", "属性", "甜甜", "attr")]


def test_facility_type_and_spans_align_with_text():
    cases = [
        ("夜色温柔。", "夜色", "温柔"),
        ("这朵花太美了。", "花", "美"),
        ("天气越来越冷了。", "天气", "冷"),
        ("心里暖暖的。", "心里", "暖暖"),
        ("星星亮晶晶的。", "星星", "亮晶晶"),
        ("风也温柔了起来。", "风", "温柔"),
    ]
    for text, head, tail in cases:
        result = _result(text)
        ents = {e["text"]: e for e in result["entities"]}
        assert set(ents) == {head, tail}, text
        for e in result["entities"]:
            assert text[e["start"]:e["end"]] == e["text"], (text, e)
        assert ents[tail]["type"] == "ATTR"
        assert ents[tail]["source"] == "attr"
        assert ents[tail]["confidence"] == 0.6
        assert ents[head]["type"] != "ATTR"


def test_negation_question_and_complement_stay_empty():
    for text in (
        "微风不燥。",
        "这朵花不漂亮。",
        "天气很冷吗？",
        "他的脸红了。",
        "春天来了。",
        "天亮了。",
        "小王跑得很快。",
        "日子过得很慢。",
    ):
        assert _rels(text) == [], text
        assert _result(text)["entities"] == [], text


def test_greeting_and_subjectless_fragments_stay_empty():
    for text in (
        "生日快乐",
        "老师好",
        "很漂亮",
        "早上好",
        "新年快乐",
        "周末愉快",
        "大家好",
        "晚安",
        "努力学习",
    ):
        assert _rels(text) == [], text


def test_simile_and_prose_still_empty_in_rules():
    for text in (
        "生活像一杯温水，不必滚烫，只要恰好温暖就好。",
        "偶尔停下来喘口气也没关系，不用一直紧绷。好好吃饭，稳住节奏，保持清醒和耐心，"
        "你想要的稳定与光亮，都在慢慢赶来。",
    ):
        assert _rels(text) == [], text
        assert _result(text)["entities"] == [], text


def test_trigger_and_explanation_are_explicit():
    expected = {
        "夜色温柔。": "形容词谓语",
        "心里暖暖的。": "叠词形容词",
        "天气越来越冷了。": "程度副词",
        "这朵花太美了。": "程度副词",
    }
    for text, trigger in expected.items():
        rel = _result(text)["relations"][0]
        assert rel["trigger"] == trigger, text
        assert rel["explanation"]["strategy"] == "属性句兜底"
        assert "叠词形容词" in rel["explanation"]["strategy_how"]


def test_person_and_concept_subject_typing():
    ents = {e["text"]: e["type"] for e in _result("他也很开心。")["entities"]}
    assert ents == {"他": "PERSON", "开心": "ATTR"}
    ents = {e["text"]: e["type"] for e in _result("星星亮晶晶的。")["entities"]}
    assert ents == {"星星": "CONCEPT", "亮晶晶": "ATTR"}
