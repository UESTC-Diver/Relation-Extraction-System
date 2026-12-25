# -*- coding: utf-8 -*-
"""抽取流水线：分句 -> 实体识别 -> 关系抽取 -> 结构化输出。"""

from __future__ import annotations

import threading
import time

from .attr import attr_extract
from .backfill import backfill_entities
from .copula import copula_extract
from .entity import Entity, EntityRecognizer, refresh_gazetteers
from .explanation import attach as attach_explanations
from .language import resolve_language
from .lexicon import (
    ENTITY_TYPE_ORDER,
    ENTITY_TYPES,
    apply_custom_triggers,
    apply_domain_packs,
    register_domain_pack,
)
from .open_rel import open_extract
from .relation import RelationExtractor, Triple
from .tokenizer import split_sentences, sync_jieba_dictionary, warmup

_recognizer: EntityRecognizer | None = None
_extractor: RelationExtractor | None = None

# apply_custom_triggers 原地改写全局触发词索引。analyze 允许调用方传入自定义
# 触发词，两次并发 analyze 若不串行，A 的索引会被 B 覆盖，抽出错误结果。
# 同一配置下 apply 是签名相同的 O(1) 空操作，锁的开销可忽略。
analysis_lock = threading.RLock()


def _item_to_triple(item: dict) -> Triple:
    """把 copula / open_rel 的字典结果转成统一的 Triple。"""
    return Triple(
        head=item["head"], tail=item["tail"], key=item["key"],
        confidence=item["confidence"],
        sentence_index=item["sentence_index"],
        evidence=item["evidence"], trigger=item["trigger"],
        rule_base=item["rule_base"], score_parts=item["score_parts"],
        matched_template=item["matched_template"],
        relation_label=item["relation_label"],
    )


def _engines() -> tuple[EntityRecognizer, RelationExtractor]:
    global _recognizer, _extractor
    if _recognizer is None:
        warmup()
        _recognizer = EntityRecognizer()
        _extractor = RelationExtractor()
    assert _extractor is not None
    return _recognizer, _extractor


def analyze(
    text: str,
    custom_terms: list[dict] | None = None,
    custom_triggers: dict[str, list[str]] | None = None,
    language: str = "zh",
    domain_packs: list[str] | None = None,
    custom_relations: list[dict] | None = None,
    domain_pack_data: dict | None = None,
) -> dict:
    """对文本执行实体识别与关系抽取，返回可直接序列化的结果。

    custom_terms     —— 用户自定义词典，[{"text": ..., "type": ...}]，同步注入 jieba
    custom_triggers  —— 用户自定义关系触发词，{关系 key: [触发词...]}
    domain_packs     —— 要挂载的领域包（全部平权、可叠加），默认 common + business
    custom_relations —— 用户自定义关系类型，[{key, label, head_types, tail_types, triggers}]
    language         —— "zh"（默认，内部调用保持中文链路）/ "auto"（按 CJK
                        占比自动选）/ "en"（spaCy 双引擎）

    注意：默认值保留 "zh"，让评测、规则实验室等内部调用维持
    原来的确定性中文链路；面向用户的抽取接口默认传 "auto" 做自动识别。
    双引擎：中文走自研词典 + 触发词规则（零模型依赖），英文走 spaCy 的
    NER + 依存句法。两者输出同一套 schema。english 模块在函数内懒加载，
    因此未装 spaCy 的环境里中文链路完全不受影响。
    自动识别为确定性规则，判别细节写进结果的 language_detection 字段。
    """
    lang, detection = resolve_language(language, text)
    if lang == "en":
        from .english import analyze_en
        result = analyze_en(text)
        result["language_detection"] = detection
        return result

    started = time.perf_counter()
    text = (text or "").strip()
    if not text:
        result = _empty_result(text, 0.0)
        result["language"] = "zh"
        result["language_detection"] = detection
        return result

    # 自定义触发词按签名增量同步，同一套配置下是常数级空操作。
    # 索引是全局的，配置→抽取必须在同一把锁内完成，否则领域包并发会串味。
    with analysis_lock:
        # 配置 → 抽取必须在同一把锁内完成：领域包、分词词典、实体词表与
        # 触发词索引都是进程级全局的，并发不同配置会互相串味。
        for pack_name, pack_terms in (domain_pack_data or {}).items():
            register_domain_pack(pack_name, pack_terms)
        apply_domain_packs(domain_packs)
        refresh_gazetteers()
        sync_jieba_dictionary(custom_terms)
        apply_custom_triggers(custom_triggers, custom_relations)
        recognizer, extractor = _engines()
        sentences = split_sentences(text)
        entities = recognizer.recognize(text, sentences, custom_terms=custom_terms)
        # 关系触发词两侧缺实体时，按规则允许的类型回填未登录词（见 backfill.py），
        # 并丢弃被回填结果替换的重叠旧实体（分词把触发字吃进名字的情况）。
        backfilled, replaced = backfill_entities(text, sentences, entities)
        gone = {id(e) for e in replaced}
        entities = sorted(
            [*(e for e in entities if id(e) not in gone), *backfilled],
            key=lambda e: e.start,
        )
        for i, e in enumerate(entities, start=1):
            e.id = f"e{i}"
        triples = extractor.extract(sentences, entities)
        # 整句没有关系的系词判断（什么是 X / A 是 B）先走 copula.py：
        # 补出概念实体与 is_a 关系，避免「我是射手座」这类句子 0 实体 0 关系。
        copula_new, copula_dropped, copula_items = copula_extract(
            sentences, entities, triples
        )
        if copula_dropped:
            gone = {id(e) for e in copula_dropped}
            entities = [e for e in entities if id(e) not in gone]
        if copula_new:
            entities = sorted([*entities, *copula_new], key=lambda e: e.start)
            for i, e in enumerate(entities, start=1):
                e.id = f"e{i}"
        for item in copula_items:
            triples.append(_item_to_triple(item))
        # 分句仍无关系时走形容词属性兜底（见 attr.py）：
        # 「X 很 / 真 / 是…的 + 形容词」补成「主体 + has_attr + 属性实体」。
        attr_new, attr_dropped, attr_items = attr_extract(
            sentences, entities, triples
        )
        if attr_dropped:
            gone = {id(e) for e in attr_dropped}
            entities = [e for e in entities if id(e) not in gone]
        if attr_new:
            entities = sorted([*entities, *attr_new], key=lambda e: e.start)
            for i, e in enumerate(entities, start=1):
                e.id = f"e{i}"
        for item in attr_items:
            triples.append(_item_to_triple(item))
        # 其余没有任何关系的分句走开放谓词兜底（见 open_rel.py）：
        # 按「主语 + 动词 + 宾语」猜实体，并以句中动词当关系名。
        extra_entities, open_items = open_extract(sentences, entities, triples)
        if open_items:
            if extra_entities:
                entities = sorted([*entities, *extra_entities], key=lambda e: e.start)
                for i, e in enumerate(entities, start=1):
                    e.id = f"e{i}"
            for item in open_items:
                triples.append(_item_to_triple(item))

    relations = []
    for i, t in enumerate(triples, start=1):
        item = t.as_dict()
        item["id"] = f"r{i}"
        relations.append(item)

    entity_type_counts = {k: 0 for k in ENTITY_TYPE_ORDER}
    for e in entities:
        entity_type_counts[e.type] = entity_type_counts.get(e.type, 0) + 1

    relation_type_counts: dict[str, int] = {}
    for r in relations:
        relation_type_counts[r["relation"]] = relation_type_counts.get(r["relation"], 0) + 1

    elapsed = (time.perf_counter() - started) * 1000
    return attach_explanations({
        "text": text,
        "language": "zh",
        "language_detection": detection,
        "sentences": [
            {"index": s.index, "start": s.start, "end": s.end, "text": s.text}
            for s in sentences
        ],
        "entities": [e.as_dict() for e in entities],
        "relations": relations,
        "entity_type_counts": entity_type_counts,
        "relation_type_counts": relation_type_counts,
        "stats": {
            "char_count": len(text),
            "sentence_count": len(sentences),
            "entity_count": len(entities),
            "relation_count": len(relations),
            "unique_entity_count": len({e.text for e in entities}),
            "elapsed_ms": round(elapsed, 1),
        },
    })


def highlight_spans(entities: list[Entity]) -> list[dict]:
    """把实体转成前端的标注片段（按 start 升序，不含重叠）。"""
    spans = sorted(entities, key=lambda e: e.start)
    return [
        {
            "start": e.start,
            "end": e.end,
            "text": e.text,
            "type": e.type,
            "type_label": ENTITY_TYPES[e.type]["label"],
            "id": e.id,
        }
        for e in spans
    ]


def _empty_result(text: str, elapsed: float) -> dict:
    return {
        "text": text,
        "sentences": [],
        "entities": [],
        "relations": [],
        "entity_type_counts": {k: 0 for k in ENTITY_TYPE_ORDER},
        "relation_type_counts": {},
        "stats": {
            "char_count": len(text),
            "sentence_count": 0,
            "entity_count": 0,
            "relation_count": 0,
            "unique_entity_count": 0,
            "elapsed_ms": elapsed,
        },
    }
