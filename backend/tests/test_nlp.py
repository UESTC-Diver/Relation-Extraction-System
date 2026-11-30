# -*- coding: utf-8 -*-
"""关键抽取机制的点状回归。

总体 F1 由 eval/gold.json 负责；这里固定几条最容易在重构中被悄悄改坏的
具体句式，避免“总指标没掉、但某个机制已经失效”。
"""

from __future__ import annotations

from app.nlp.pipeline import analyze


def _triples(text: str) -> set[tuple[str, str, str]]:
    return {
        (r["head"], r["relation"], r["tail"])
        for r in analyze(text)["relations"]
    }


def test_subject_chain_inherits_previous_clause_subject():
    triples = _triples("腾讯控股已投资搜狗多年，并与搜狐签署了相关协议。")
    assert ("腾讯控股", "sign", "搜狐") in triples
    assert ("搜狗", "sign", "搜狐") not in triples


def test_both_parties_resolve_across_sentences():
    triples = _triples(
        "特斯拉宣布在上海投资建设第二座超级工厂。"
        "宁德时代将为该工厂供应磷酸铁锂电池，双方已签订长期供货协议。"
    )
    assert ("宁德时代", "sign", "特斯拉") in triples


def test_latter_party_supply_direction():
    triples = _triples("华为与京东方签署供货协议，后者将为新机供应OLED屏幕。")
    assert ("华为", "sign", "京东方") in triples
    assert ("京东方", "supply", "华为") in triples


def test_state_owned_org_name_not_split_by_ordinal():
    """央企名里的「中国第一」不能被切成「重型机械」（REPORT §6.1 的修复）。"""
    from app.nlp.entity import canonical_name

    assert canonical_name("中国第一重型机械集团公司", "ORG") == "中国第一重型机械"
    result = analyze("中国第一重型机械集团公司宣布任命刘明忠为公司董事长。")
    canonical_pairs = {
        (r["head_canonical"], r["relation"], r["tail_canonical"])
        for r in result["relations"]
    }
    assert ("中国第一重型机械", "appoint", "刘明忠") in canonical_pairs
    assert ("重型机械", "appoint", "刘明忠") not in canonical_pairs


def test_foreign_brand_prefix_still_not_absorbed():
    """修央企前缀时不能把一般地名吞进机构名（德国默克集团仍是两个实体）。"""
    from app.nlp.entity import EntityRecognizer
    from app.nlp.tokenizer import split_sentences

    text = "德国默克集团与恒瑞医药签署合作协议。"
    entities = EntityRecognizer().recognize(text, split_sentences(text))
    texts = {e.text for e in entities}
    assert "默克集团" in texts
    assert "德国默克集团" not in texts


def test_court_not_treated_as_litigant():
    """法院是诉讼地点不是诉讼主体，机构后缀白名单不能把它收进来。"""
    triples = _triples("腾讯在北京知识产权法院起诉字节跳动。")
    assert ("法院", "sue", "字节跳动") not in triples
