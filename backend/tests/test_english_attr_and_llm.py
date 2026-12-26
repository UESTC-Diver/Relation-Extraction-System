# -*- coding: utf-8 -*-
"""英文主系表属性兜底（attr）与英文链路 LLM 兜底（3.23.5）。"""

from __future__ import annotations

import pytest

from app.nlp import english, llm_fallback, pipeline

requires_model = pytest.mark.skipif(
    not english.available(), reason="en_core_web_sm 未安装"
)


@pytest.fixture(autouse=True)
def _clear_llm_cache():
    llm_fallback.clear_cache()
    yield
    llm_fallback.clear_cache()


def _relations(result):
    return [
        (r["head"], r["relation"], r["tail"], r["rule_base"], r["confidence"])
        for r in result["relations"]
    ]


# --------------------------------------------------------------------------- #
# 一、英文主系表句 → has_attr
# --------------------------------------------------------------------------- #

@requires_model
def test_copula_adj_picks_up_has_attr():
    """Only a handful of sentences ... would be useful. 原来 0 实体 0 关系，
    现在应补出「主语短语 → 属性 → 形容词」。"""
    text = "Only a handful of sentences in this paragraph would be useful."
    r = pipeline.analyze(text, language="en", use_llm=False)
    assert _relations(r) == [
        ("Only a handful of sentences", "has_attr", "useful", "attr", 0.6),
    ]
    rel = r["relations"][0]
    assert rel["relation_label"] == "属性"
    assert rel["trigger"] == "useful"
    assert rel["matched_template"] == "copula_adj"
    assert rel["explanation"]["strategy"] == "属性句兜底"
    assert rel["explanation"]["strategy_key"] == "attr"
    assert rel["explanation"]["confidence_parts"]["base"] == 0.60
    ents = {e["text"]: e for e in r["entities"]}
    assert ents["Only a handful of sentences"]["type"] == "CONCEPT"
    assert ents["useful"]["type"] == "ATTR"
    assert all(e["source"] == "attr" for e in r["entities"])
    for e in r["entities"]:
        assert text[e["start"]:e["end"]] == e["text"]
        assert e["confidence"] == 0.6
    assert r["stats"]["relation_count"] == 1


@requires_model
def test_copula_adj_conjunction_and_negation():
    """并列形容词各出一条；否定句、无主语残句、代词主语不抽。"""
    r = english.analyze_en("This new phone is fast and cheap.")
    assert _relations(r) == [
        ("This new phone", "has_attr", "fast", "attr", 0.6),
        ("This new phone", "has_attr", "cheap", "attr", 0.6),
    ]
    assert english.analyze_en("This book is not interesting.")["relations"] == []
    assert english.analyze_en("Is useful.")["relations"] == []
    assert english.analyze_en("It is useful.")["relations"] == []


@requires_model
def test_copula_adj_reuses_existing_entity_as_subject():
    """主语已有 NER 实体（Beijing LOC）时复用，不再造 CONCEPT。"""
    r = english.analyze_en("Beijing is beautiful.")
    ents = {e["text"]: e for e in r["entities"]}
    assert ents["Beijing"]["type"] == "LOC"
    assert ents["Beijing"]["source"] == "spacy_ner"
    assert ents["beautiful"]["type"] == "ATTR"
    assert _relations(r) == [
        ("Beijing", "has_attr", "beautiful", "attr", 0.6),
    ]


@requires_model
def test_copula_adj_skips_sentence_with_business_relation():
    """同句已经抽出商业关系时不补属性；多句文本里只在没关系的句子补。"""
    r = english.analyze_en(
        "Alibaba is headquartered in Hangzhou. The weather is nice today.",
    )
    rels = [(x["head"], x["relation"], x["tail"], x["rule_base"]) for x in r["relations"]]
    assert ("Alibaba", "headquarter", "Hangzhou", "dependency") in rels
    assert ("The weather", "has_attr", "nice", "attr") in rels
    assert len(rels) == 2


# --------------------------------------------------------------------------- #
# 二、英文链路 LLM 兜底（与中文同一开关 / 同一 schema）
# --------------------------------------------------------------------------- #

def _en_raw():
    return {
        "entities": [
            {"text": "Running", "type": "CONCEPT", "confidence": 0.9},
            {"text": "fast", "type": "CONCEPT", "confidence": 0.9},
        ],
        "relations": [
            {"head": 0, "tail": 1, "key": "action", "label": "跑得", "confidence": 0.9},
        ],
    }


@requires_model
def test_english_zero_relation_calls_llm_fallback(monkeypatch):
    """英文规则 0 关系时默认调用 LLM 兜底，结果标记 rule_base=llm。"""
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[str] = []

    def _fake(system_prompt: str, user_text: str):
        calls.append(user_text)
        return _en_raw()

    monkeypatch.setattr(llm_fallback, "_post_chat", _fake)
    r = pipeline.analyze("Running fast.", language="en")
    assert calls == ["Running fast."]
    assert _relations(r) == [("Running", "action", "fast", "llm", 0.74)]
    rel = r["relations"][0]
    assert rel["relation_label"] == "跑得"
    assert rel["explanation"]["strategy"] == "LLM 兜底"
    assert rel["explanation"]["strategy_key"] == "llm"
    assert rel["matched_template"] == "llm_schema"
    assert rel["head_id"] == "e1" and rel["tail_id"] == "e2"
    for e in r["entities"]:
        assert e["source"] == "llm"
        assert 0.55 <= e["confidence"] <= 0.74
    assert r["stats"]["relation_count"] == 1
    assert r["relation_type_counts"] == {"action": 1}


@requires_model
def test_english_llm_respects_use_llm_false_and_missing_key(monkeypatch):
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []
    monkeypatch.setattr(
        llm_fallback, "_post_chat", lambda *a, **k: calls.append(1) or _en_raw(),
    )
    r = pipeline.analyze("Running fast.", language="en", use_llm=False)
    assert calls == []
    assert r["relations"] == []
    # 没有密钥时即使开关打开也不发请求
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "")
    r = pipeline.analyze("Running fast.", language="en", use_llm=True)
    assert calls == []
    assert r["relations"] == []


@requires_model
def test_english_llm_says_nothing_keeps_empty(monkeypatch):
    """LLM 也说没有关系时，关系列表保持为空，不凭空造关系。"""
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: {"entities": [], "relations": []})
    r = pipeline.analyze("Running fast.", language="en")
    assert r["relations"] == []
    assert r["entities"] == []


@requires_model
def test_english_llm_drops_schema_mismatch(monkeypatch):
    """LLM 给的关系不满足头尾类型约束时丢弃，但保留它补出的实体。"""
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    raw = {
        "entities": [
            {"text": "Running", "type": "PERSON", "confidence": 0.9},
            {"text": "fast", "type": "CONCEPT", "confidence": 0.9},
        ],
        # headquarter 要求 ORG → LOC，PERSON → CONCEPT 不合法
        "relations": [{"head": 0, "tail": 1, "key": "headquarter", "confidence": 0.9}],
    }
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: raw)
    r = pipeline.analyze("Running fast.", language="en")
    assert r["relations"] == []
    assert {e["text"]: e["type"] for e in r["entities"]} == {
        "Running": "PERSON", "fast": "CONCEPT",
    }


@requires_model
def test_english_llm_reuses_existing_entities(monkeypatch):
    """LLM 引用已有实体时不重复新建实体，head_id / tail_id 指向原实体。"""
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    raw = {
        "entities": [
            {"text": "Apple", "type": "ORG", "confidence": 0.9},
            {"text": "Microsoft", "type": "ORG", "confidence": 0.9},
        ],
        "relations": [{"head": 0, "tail": 1, "key": "cooperate", "confidence": 0.9}],
    }
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: raw)
    text = "Apple and Microsoft announced a partnership."
    r = pipeline.analyze(text, language="en")
    assert _relations(r) == [("Apple", "cooperate", "Microsoft", "llm", 0.74)]
    assert len(r["entities"]) == 2
    assert [e["source"] for e in r["entities"]] == ["spacy_ner", "spacy_ner"]
    assert r["relations"][0]["head_id"] == "e1"
    assert r["relations"][0]["tail_id"] == "e2"


@requires_model
def test_english_question_skips_llm(monkeypatch):
    """疑问句整句不调用 LLM 兜底（与中文 _QUESTION_TAILS 一致）。"""
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []
    monkeypatch.setattr(
        llm_fallback, "_post_chat", lambda *a, **k: calls.append(1) or _en_raw(),
    )
    r = pipeline.analyze("Is it useful?", language="en")
    assert calls == []
    assert r["relations"] == []
