# -*- coding: utf-8 -*-
"""中英混排：语言路由（按 CJK 占比）+ 英文专名在机构语境下按 ORG 判（3.23.5）。"""

from __future__ import annotations

import pytest

from app.nlp import english
from app.nlp.language import detect_language
from app.nlp.pipeline import analyze

requires_model = pytest.mark.skipif(
    not english.available(), reason="en_core_web_sm 未安装"
)


def _rels(result):
    return [(r["head"], r["relation"], r["tail"], r["rule_base"]) for r in result["relations"]]


def test_language_route_uses_cjk_ratio():
    """中文为主（CJK 占比 ≥ 0.15）走中文引擎；英文为主走英文引擎。"""
    zh = detect_language("OpenAI 发布了 GPT-4。")
    assert zh["language"] == "zh" and zh["cjk_ratio"] >= 0.15
    en = detect_language("Alibaba acquired 饿了么 for $9.5 billion.")
    assert en["language"] == "en" and en["cjk_ratio"] < 0.15


def test_mixed_zh_verb_en_company_recognized_as_org():
    """腾讯投资了 Riot Games：Riot / Games 紧挨「投资」，按机构判，投资关系就不被类型约束卡住。"""
    r = analyze("腾讯投资了 Riot Games。", language="auto", use_llm=False)
    ents = {e["text"]: e for e in r["entities"]}
    assert ents["Riot"]["type"] == "ORG" and ents["Riot"]["source"] == "regex"
    assert ents["Games"]["type"] == "ORG"
    assert ("腾讯", "invest", "Riot", "trigger") in _rels(r)
    assert r["language"] == "zh"
    for e in r["entities"]:
        assert "腾讯投资了 Riot Games。"[e["start"]:e["end"]] == e["text"]


def test_mixed_acquire_and_sign_between_orgs():
    r = analyze("苹果公司收购了 Shazam。", language="auto", use_llm=False)
    assert {e["text"]: e["type"] for e in r["entities"]} == {
        "苹果公司": "ORG", "Shazam": "ORG",
    }
    assert ("苹果公司", "acquire", "Shazam", "trigger") in _rels(r)

    r = analyze("Microsoft 与 OpenAI 签署了合作协议。", language="auto", use_llm=False)
    ents = {e["text"]: e for e in r["entities"]}
    assert ents["Microsoft"]["type"] == "ORG"
    assert ("Microsoft", "sign", "OpenAI", "conjunction") in _rels(r)


def test_product_names_stay_product_when_launched():
    """"发布"不是机构→机构触发词：Redmi / Note 仍判 PRODUCT，launch 不受影响。"""
    r = analyze("小米发布了 Redmi Note 13。", language="auto", use_llm=False)
    ents = {e["text"]: e for e in r["entities"]}
    assert ents["Redmi"]["type"] == "PRODUCT"
    assert ents["Note"]["type"] == "PRODUCT"
    assert ("小米", "launch", "Redmi", "trigger") in _rels(r)


@requires_model
def test_english_dominant_mixed_goes_to_english_engine():
    r = analyze("Alibaba acquired 饿了么 for $9.5 billion.", language="auto", use_llm=False)
    assert r["language"] == "en" and r["engine"] == "spacy"
