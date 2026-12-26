# -*- coding: utf-8 -*-
"""3.16.0 回归：文言喜好判断句「A 是 / 为 我 最喜爱 之 / 的 B」与回填假人名修复。"""

from __future__ import annotations

from app.nlp.pipeline import analyze


def _rels(text: str) -> list[tuple[str, str, str]]:
    return [(r["head"], r["relation"], r["tail"]) for r in analyze(text)["relations"]]


def _ents(text: str) -> dict[str, dict]:
    return {e["text"]: e for e in analyze(text)["entities"]}


def test_wei_preference_sentence_outputs_fond():
    """「吃饭为我生平最喜爱之事」→ 我 —喜欢→ 吃饭（不再整句 0）。"""
    for text in ("吃饭为我生平最喜爱之事", "吃饭是我最喜欢的事", "吃饭是我最喜爱之事"):
        result = analyze(text)
        assert ("我", "fond", "吃饭") in _rels(text)
        ents = {e["text"]: e for e in result["entities"]}
        assert ents["吃饭"]["type"] == "CONCEPT"
        assert ents["我"]["type"] == "PERSON"
        # 3.15 的假人名「吃饭是我最」「我最」不再出现
        assert "吃饭是我最" not in ents
        assert "我最" not in ents
        # 关系挂在正确实体上，且跨度与原文对齐
        rel = next(r for r in result["relations"] if r["relation"] == "fond")
        assert rel["head"] == "我" and rel["tail"] == "吃饭"
        by_id = {e["id"]: e for e in result["entities"]}
        for ent in result["entities"]:
            assert text[ent["start"]:ent["end"]] == ent["text"]
        for rel_item in result["relations"]:
            for side in ("head", "tail"):
                ent = by_id[rel_item[f"{side}_id"]]
                assert text[ent["start"]:ent["end"]] == rel_item[side]


def test_preference_with_object_noun_typed_person():
    result = analyze("他的爸爸是我最喜欢的人")
    assert ("我", "fond", "他的爸爸") in _rels("他的爸爸是我最喜欢的人")
    ents = {e["text"]: e for e in result["entities"]}
    assert ents["他的爸爸"]["type"] == "PERSON"


def test_generic_wei_copula_only_accepts_definitional_tail():
    assert ("吃饭", "is_a", "享受") in _rels("吃饭为一种享受")
    # 介词「为」与非释义句不得误抽判断句
    for text in ("我们为学校争光", "创始人为汤晓鸥", "交易总金额约为35亿美元", "因为下雨，他没去"):
        assert not any(k == "is_a" for _, k, _ in _rels(text)), text


def test_negated_preference_produces_nothing():
    assert analyze("吃饭不是我生平最喜爱之事")["relations"] == []
    assert analyze("吃饭不美啊")["relations"] == []


def test_backfill_strips_degree_adverb_and_keeps_span_aligned():
    text = "小明最喜欢吃饭"
    result = analyze(text)
    texts = [e["text"] for e in result["entities"]]
    assert "小明" in texts and "小明最" not in texts
    assert ("小明", "fond", "吃饭") in _rels(text)
    for ent in result["entities"]:
        assert text[ent["start"]:ent["end"]] == ent["text"], ent

    text2 = "我最喜欢吃饭"
    result2 = analyze(text2)
    assert all(e["text"] != "我最" for e in result2["entities"])
    assert ("我", "fond", "吃饭") in _rels(text2)
    for ent in result2["entities"]:
        assert text2[ent["start"]:ent["end"]] == ent["text"], ent

    # 净短虚构人名仍可由回填产生（不能被「拒造假人名」误伤）
    assert ("灭霸", "kin", "灭建国") in _rels("灭霸的爸爸是灭建国")
