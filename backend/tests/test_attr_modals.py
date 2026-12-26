# -*- coding: utf-8 -*-
"""口语语气词属性句回归：「X 的 Y 真 A 啊」句末语气词不影响属性句抽取。"""

from __future__ import annotations

from app.nlp.pipeline import analyze


def _rels(text: str) -> list[tuple]:
    return [
        (r["head"], r["relation"], r["tail"])
        for r in analyze(text)["relations"]
    ]


def test_sentence_final_modal_stripped_for_attr_sentence():
    assert _rels("丽江的树真美啊") == [("树", "has_attr", "美")]
    assert _rels("这朵花真漂亮呀") == [("花", "has_attr", "漂亮")]
    assert _rels("今天天气真好啊") == [("天气", "has_attr", "好")]


def test_question_and_negation_with_modal_still_empty():
    assert analyze("丽江的树真美吗")["relations"] == []
    assert analyze("丽江的树不美啊")["relations"] == []
