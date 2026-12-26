# -*- coding: utf-8 -*-
"""猜测质量 + 多候选解读回归。

覆盖两类问题：
1. 文艺 / 描述句不再把叠字副词（慢慢）猜成人名、把「脚下的路」猜成地名；
   未登录名词按「概念（猜测 55%）」处理，只对结构完整的动宾才给动作关系。
2. 代词指代歧义：「小明和小王打架了，他的爸爸打了他」输出两个候选解读
   （他 → 小明 / 他 → 小王），各带启发式置信度，主结果取第一候选。
"""

from __future__ import annotations

from app.nlp.pipeline import analyze


def test_literary_sentence_guesses_concepts_not_adverbs():
    text = "风掠过窗沿的时候，总带着一点松弛的暖意。"
    out = analyze(text)
    ents = {(e["text"], e["type"], e["source"]) for e in out["entities"]}
    assert ("风", "CONCEPT", "guess") in ents
    assert ("窗沿", "CONCEPT", "guess") in ents
    assert all(e["text"] not in ("慢慢", "脚下的路") for e in out["entities"])
    assert [
        (r["head"], r["relation_label"], r["tail"]) for r in out["relations"]
    ] == [("风", "掠过", "窗沿")]


def test_literary_full_paragraph_no_bogus_person_or_loc():
    text = (
        "不必急着追赶所有目标，慢慢把脚下的路走扎实，"
        "那些沉淀下来的积累，总会在合适的时候给你答案。"
    )
    out = analyze(text)
    assert out["relations"] == []
    for e in out["entities"]:
        assert e["type"] not in ("PERSON", "LOC")


def test_modal_adverb_and_de_phrase_not_guessed_as_entity():
    out = analyze("慢慢把脚下的路走扎实")
    texts = {e["text"] for e in out["entities"]}
    assert "慢慢" not in texts
    assert "脚下的路" not in texts


def test_alternatives_for_pronoun_ambiguity():
    out = analyze("小明和小王打架了，他的爸爸打了他")
    alts = out["alternatives"]
    assert out["alternatives_note"]
    assert [a["antecedent"] for a in alts] == ["小明", "小王"]
    assert [a["confidence"] for a in alts] == [0.58, 0.42]
    assert [a["primary"] for a in alts] == [True, False]
    assert [(r["head"], r["relation"], r["tail"]) for r in alts[0]["relations"]] == [
        ("爸爸", "action", "小明"),
        ("小明", "kin", "爸爸"),
    ]
    assert [(r["head"], r["relation"], r["tail"]) for r in alts[1]["relations"]] == [
        ("爸爸", "action", "小王"),
        ("小王", "kin", "爸爸"),
    ]
    # 主结果采纳第一候选，其余候选只进入 alternatives
    main = {(r["head"], r["relation"], r["tail"]) for r in out["relations"]}
    assert ("爸爸", "action", "小明") in main
    assert ("小明", "kin", "爸爸") in main
    assert ("爸爸", "action", "小王") not in main
    # 候选关系带解释，策略可读
    assert alts[0]["relations"][0]["explanation"]["strategy_key"] == "pronoun"
    assert alts[1]["relations"][0]["confidence"] == 0.42
    assert {"小明", "小王", "爸爸"} <= {e["text"] for e in out["entities"]}


def test_no_alternative_without_antecedent():
    out = analyze("他的爸爸打了他")
    assert out["alternatives"] == []


def test_no_alternatives_for_normal_sentence():
    out = analyze("小明打了小王")
    assert out["alternatives"] == []
    assert [(r["head"], r["relation"], r["tail"]) for r in out["relations"]] == [
        ("小明", "action", "小王")
    ]
