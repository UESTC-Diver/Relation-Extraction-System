# -*- coding: utf-8 -*-
"""回归：零关系句的 LLM 兜底（默认开启、可关闭、受 schema 校验）。"""

from __future__ import annotations

import pytest

from app.nlp import llm_fallback
from app.nlp.pipeline import analyze

PROSE = (
    "偶尔停下来喘口气也没关系，不用一直紧绷。好好吃饭，稳住节奏，"
    "保持清醒和耐心，你想要的稳定与光亮，都在慢慢赶来。"
)


@pytest.fixture(autouse=True)
def _clear_cache():
    llm_fallback.clear_cache()
    yield
    llm_fallback.clear_cache()


def _raw():
    return {
        "entities": [
            {"text": "你", "type": "PERSON", "confidence": 0.8},
            {"text": "稳定", "type": "CONCEPT", "confidence": 0.9},
            {"text": "光亮", "type": "CONCEPT", "confidence": 0.9},
        ],
        "relations": [
            {"head": 0, "tail": 1, "key": "action", "label": "想要", "confidence": 0.9},
            {"head": 0, "tail": 2, "key": "action", "label": "想要", "confidence": 0.9},
        ],
    }


def test_enabled_by_default_auto_calls_llm(monkeypatch):
    """默认不传任何开关 / 环境变量时，规则 0 关系句自动调用 AI 兜底。"""
    monkeypatch.delenv("IE_LLM_FALLBACK", raising=False)
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: calls.append(1) or _raw())
    result = analyze(PROSE)
    assert len(calls) == 1
    assert [(r["head"], r["relation"], r["tail"]) for r in result["relations"]] == [
        ("你", "action", "稳定"),
        ("你", "action", "光亮"),
    ]


def test_disabled_by_env_or_request_no_network(monkeypatch):
    monkeypatch.setenv("IE_LLM_FALLBACK", "0")
    calls: list[int] = []

    def _boom(*args, **kwargs):
        calls.append(1)
        raise AssertionError("显式关闭时不应调用 LLM")

    monkeypatch.setattr(llm_fallback, "_post_chat", _boom)
    result = analyze(PROSE)
    assert calls == []
    assert result["relations"] == []
    assert result["entities"] == []
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    assert analyze(PROSE, use_llm=False)["relations"] == []
    assert calls == []


def test_enabled_by_env_calls_llm_and_merges_low_confidence(monkeypatch):
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[tuple[str, str]] = []

    def _fake(system_prompt: str, user_text: str):
        calls.append((system_prompt, user_text))
        return _raw()

    monkeypatch.setattr(llm_fallback, "_post_chat", _fake)
    result = analyze(PROSE)
    assert len(calls) == 1
    assert calls[0][1] == PROSE
    triples = [(r["head"], r["relation"], r["relation_label"], r["tail"]) for r in result["relations"]]
    assert triples == [
        ("你", "action", "想要", "稳定"),
        ("你", "action", "想要", "光亮"),
    ]
    for rel in result["relations"]:
        assert rel["rule_base"] == "llm"
        assert 0.55 <= rel["confidence"] <= 0.74
        assert rel["explanation"]["strategy"] == "LLM 兜底"
    ents = {e["text"]: e for e in result["entities"]}
    assert ents["你"]["source"] == "llm" and ents["你"]["type"] == "PERSON"
    assert ents["稳定"]["source"] == "llm" and ents["稳定"]["type"] == "CONCEPT"
    for ent in result["entities"]:
        assert PROSE[ent["start"]:ent["end"]] == ent["text"]
        assert 0.55 <= ent["confidence"] <= 0.74


def test_request_flag_overrides_env(monkeypatch):
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: calls.append(1) or _raw())
    assert analyze(PROSE, use_llm=False)["relations"] == []
    assert calls == []
    # 环境关闭时单次请求显式开启
    monkeypatch.delenv("IE_LLM_FALLBACK", raising=False)
    result = analyze(PROSE, use_llm=True)
    assert len(result["relations"]) == 2 and len(calls) == 1


def test_missing_key_skips(monkeypatch):
    monkeypatch.setenv("IE_LLM_FALLBACK", "1")
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "")
    calls: list[int] = []
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: calls.append(1) or _raw())
    assert analyze(PROSE)["relations"] == []
    assert calls == []


def test_network_failure_degrades_to_rules(monkeypatch):
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")

    def _fail(*args, **kwargs):
        raise RuntimeError("network down")

    monkeypatch.setattr(llm_fallback, "_post_chat", _fail)
    result = analyze(PROSE, use_llm=True)
    assert result["relations"] == []
    assert result["entities"] == []


def test_rules_with_relation_do_not_call_llm(monkeypatch):
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []
    monkeypatch.setattr(
        llm_fallback,
        "_post_chat",
        lambda *a, **k: calls.append(1) or (_ for _ in ()).throw(AssertionError("不应调用")),
    )
    result = analyze("小明喜欢吃苹果", use_llm=True)
    assert calls == []
    assert ("小明", "fond", "苹果") in [
        (r["head"], r["relation"], r["tail"]) for r in result["relations"]
    ]
    # 规则已补齐的文言句同样不调用 LLM
    result2 = analyze("吃饭为我生平最喜爱之事", use_llm=True)
    assert calls == []
    assert result2["relations"][0]["rule_base"] == "copula"


def test_question_sentence_skips_llm(monkeypatch):
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: calls.append(1) or {})
    assert analyze("这棵树真美吗", use_llm=True)["relations"] == []
    assert calls == []


def test_invalid_entities_and_relations_are_filtered(monkeypatch):
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    raw = {
        "entities": [
            {"text": "稳定", "type": "CONCEPT", "confidence": 0.8},
            {"text": "光亮", "type": "CONCEPT", "confidence": 0.8},
            {"text": "原文里没有的词", "type": "CONCEPT", "confidence": 0.9},
            {"text": "清醒", "type": "BADTYPE", "confidence": 0.9},
        ],
        "relations": [
            # 指向被丢弃的实体 → 丢弃
            {"head": 0, "tail": 2, "key": "action", "label": "想要", "confidence": 0.8},
            # 类型不匹配的已登记关系（acquire 要求 ORG→ORG）→ 丢弃
            {"head": 0, "tail": 1, "key": "acquire", "confidence": 0.8},
            # 谓词不在 28 类里 → action + 中文 label 降级
            {"head": 0, "tail": 1, "key": "want_thing", "label": "想要", "confidence": 0.8},
            # 自环 / 谓词等于宾语 → 丢弃
            {"head": 0, "tail": 1, "key": "action", "label": "稳定", "confidence": 0.8},
            {"head": 0, "tail": 0, "key": "action", "label": "想要", "confidence": 0.8},
        ],
    }
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: raw)
    result = analyze(PROSE, use_llm=True)
    ents = [e["text"] for e in result["entities"]]
    assert ents == ["稳定", "光亮"]
    rels = [(r["head"], r["relation"], r["relation_label"], r["tail"]) for r in result["relations"]]
    assert rels == [("稳定", "action", "想要", "光亮")]


def test_confidence_is_clamped(monkeypatch):
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    raw = {
        "entities": [{"text": "稳定", "type": "CONCEPT", "confidence": 1.0}],
        "relations": [],
    }
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: raw)
    result = analyze(PROSE, use_llm=True)
    assert result["relations"] == []
    assert result["entities"][0]["confidence"] == 0.74

    raw2 = {
        "entities": [
            {"text": "稳定", "type": "CONCEPT", "confidence": 0.01},
            {"text": "光亮", "type": "CONCEPT", "confidence": 0.01},
        ],
        "relations": [
            {"head": 0, "tail": 1, "key": "action", "label": "类似", "confidence": 0.01}
        ],
    }
    llm_fallback.clear_cache()
    monkeypatch.setattr(llm_fallback, "_post_chat", lambda *a, **k: raw2)
    result2 = analyze(PROSE, use_llm=True)
    assert result2["relations"][0]["confidence"] == 0.55
    assert all(e["confidence"] == 0.55 for e in result2["entities"])


def test_cache_avoids_repeat_calls(monkeypatch):
    monkeypatch.setattr(llm_fallback, "_api_key", lambda: "test-key")
    calls: list[int] = []

    def _fake(*args, **kwargs):
        calls.append(1)
        return _raw()

    monkeypatch.setattr(llm_fallback, "_post_chat", _fake)
    analyze(PROSE, use_llm=True)
    analyze(PROSE, use_llm=True)
    assert len(calls) == 1
