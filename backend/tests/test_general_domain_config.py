# -*- coding: utf-8 -*-
"""通用领域配置回归：领域包平权、用户词同步分词、自定义关系类型。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.nlp import user_config
from app.nlp.lexicon import domain_pack_catalog, relation_catalog
from app.nlp.pipeline import analyze
from app.nlp.tokenizer import tokenize

TERMS = [
    {"text": "猪猪侠", "type": "PERSON"},
    {"text": "棒棒糖", "type": "PRODUCT"},
]
RELATIONS = [{
    "key": "like", "label": "喜爱",
    "head_types": ["PERSON"], "tail_types": ["PRODUCT"],
    "triggers": ["钟情于"],
}]


@pytest.fixture(autouse=True)
def reset_engine():
    """每个用例结束后清空活动用户配置，避免全局 jieba 与索引串味。"""
    yield
    analyze("重置")
    user_config.CONFIG_PATH.unlink(missing_ok=True)


def test_custom_terms_fix_tokenization_and_custom_relation_extracts():
    text = "猪猪侠钟情于棒棒糖"
    assert ("猪猪侠", "nr") not in [(t.text, t.flag) for t in tokenize(text)]

    result = analyze(text, custom_terms=TERMS, custom_relations=RELATIONS)
    assert ("猪猪侠", "nr") in [(t.text, t.flag) for t in tokenize(text)]
    assert {(e["text"], e["type"]) for e in result["entities"]} == {
        ("猪猪侠", "PERSON"), ("棒棒糖", "PRODUCT"),
    }
    assert [(r["head"], r["relation"], r["tail"]) for r in result["relations"]] == [
        ("猪猪侠", "like", "棒棒糖"),
    ]
    assert "like" in {r["key"] for r in relation_catalog()}


def test_revoking_user_terms_restores_default_words():
    analyze("猪猪侠钟情于棒棒糖", custom_terms=TERMS, custom_relations=RELATIONS)
    analyze("重置")
    tokens = [(t.text, t.flag) for t in tokenize("猪猪侠钟情于棒棒糖")]
    assert ("棒棒糖", "n") in tokens  # jieba 默认词未被 del_word 破坏
    assert ("猪猪侠", "nr") not in tokens
    assert analyze("猪猪侠钟情于棒棒糖")["relations"] == []


def test_domain_packs_are_equal_and_swappable():
    text = "腾讯控股收购搜狗公司"
    assert analyze(text)["relations"]  # 默认 common + business

    only_common = analyze(text, domain_packs=["common"])
    assert all(e["source"] != "gazetteer" for e in only_common["entities"])
    assert not any(e["text"] in ("腾讯控股", "搜狗公司") for e in only_common["entities"])

    with_business = analyze(text, domain_packs=["common", "business"])
    assert {(e["text"], e["source"]) for e in with_business["entities"]} >= {
        ("腾讯控股", "gazetteer"), ("搜狗公司", "gazetteer"),
    }
    assert any(p["name"] in ("common", "business") for p in domain_pack_catalog())


def test_custom_domain_pack_registration():
    pack = {"cartoon": {"PERSON": ["猪猪侠"], "PRODUCT": ["棒棒糖"]}}
    result = analyze(
        "猪猪侠钟情于棒棒糖",
        domain_packs=["common", "cartoon"],
        domain_pack_data=pack,
        custom_relations=RELATIONS,
    )
    assert [(r["head"], r["relation"], r["tail"]) for r in result["relations"]] == [
        ("猪猪侠", "like", "棒棒糖"),
    ]


@pytest.mark.parametrize("bad", [
    {"custom_terms": [{"text": "爱", "type": "PERSON"}]},
    {"custom_terms": [{"text": "猪猪侠", "type": "ANIMAL"}]},
    {"custom_relations": [{"key": "1bad", "label": "喜爱", "head_types": ["PERSON"],
                           "tail_types": ["PRODUCT"], "triggers": ["爱吃"]}]},
    {"custom_relations": [{"key": "like", "label": "喜爱", "head_types": ["PERSON"],
                           "tail_types": ["PRODUCT"], "triggers": ["吃"]}]},
])
def test_validate_config_rejects_bad_entries(bad):
    with pytest.raises(ValueError):
        user_config.validate_config(bad)


def test_api_user_config_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(user_config, "CONFIG_PATH", tmp_path / "user_config.json")
    client = TestClient(app)
    payload = {
        "domain_packs": ["common", "business"],
        "custom_terms": TERMS,
        "custom_triggers": {},
        "custom_relations": RELATIONS,
        "domain_pack_data": {},
    }
    resp = client.put("/api/user-config", json=payload)
    assert resp.status_code == 200
    assert client.get("/api/user-config").json()["custom_terms"] == TERMS
    assert "domain_packs" in client.get("/api/schema").json()

    extracted = client.post(
        "/api/extract", json={"text": "猪猪侠钟情于棒棒糖", "save": False}
    )
    assert extracted.status_code == 200
    assert ("猪猪侠", "like", "棒棒糖") in [
        (r["head"], r["relation"], r["tail"])
        for r in extracted.json()["result"]["relations"]
    ]
    plain = client.post(
        "/api/extract", json={"text": "猪猪侠钟情于棒棒糖", "save": False, "use_user_config": False}
    )
    assert plain.json()["result"]["relations"] == []
