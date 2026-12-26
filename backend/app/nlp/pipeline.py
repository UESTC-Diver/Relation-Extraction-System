# -*- coding: utf-8 -*-
"""抽取流水线：分句 -> 实体识别 -> 关系抽取 -> 结构化输出。"""

from __future__ import annotations

import os
import threading
import time

from . import llm_fallback, model_extract
from .ambiguity import resolve_ambiguities
from .attr import attr_extract
from .backfill import backfill_entities
from .copula import copula_extract
from .entity import Entity, EntityRecognizer, refresh_gazetteers
from .explanation import attach as attach_explanations, explain
from .language import resolve_language
from .lexicon import (
    ENTITY_TYPE_ORDER,
    ENTITY_TYPES,
    RELATION_MAP,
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


def _model_augment(
    sentences, entities: list[Entity], triples: list[Triple], mode: str
) -> tuple[list[Entity], list[Triple]]:
    """把微调模型的实体 / 关系并入规则结果（就地返回新的两个列表）。

    mode="fallback"：只处理规则没有任何关系的句子（默认，尽量不引入误报）；
    mode="union"   ：所有句子都跑，仅追加规则没抽到的 (头, 关系, 尾)。
    模型实体与已有规则实体按字符区间重叠对齐：重叠就沿用规则实体，不重复
    生成；只有规则没认出来的片段才作为新实体加入（source="model"）。
    """
    covered = {t.sentence_index for t in triples}
    known = {(t.head.text, t.key, t.tail.text) for t in triples}
    new_entities: list[Entity] = []
    new_triples: list[Triple] = []
    for sent in sentences:
        if mode == "fallback" and sent.index in covered:
            continue
        res = model_extract.predict_sentence(sent.text)
        if not res["entities"] or not res["relations"]:
            continue
        sent_abs = [e for e in entities if e.start < sent.end and e.end > sent.start]
        candidates: list[Entity] = []
        mapped: list[Entity] = []
        for me in res["entities"]:
            s_abs, e_abs = sent.start + int(me["start"]), sent.start + int(me["end"])
            hit = next((e for e in sent_abs if e.start < e_abs and s_abs < e.end), None)
            if hit is None:
                hit = next((e for e in new_entities if e.start < e_abs and s_abs < e.end), None)
            if hit is None:
                # 模型新实体先做候选：只有被采纳的关系用到了，才真正进入输出，
                # 避免在片段 / 负例句上凭空多出一堆实体。
                hit = Entity(
                    start=s_abs, end=e_abs, text=me["text"], type=me["type"],
                    score=round(float(me["score"]) * 100, 2), source="model",
                    sentence_index=sent.index,
                )
                candidates.append(hit)
            mapped.append(hit)
        for rel in res["relations"]:
            hi, ti = int(rel["head_idx"]), int(rel["tail_idx"])
            if not (0 <= hi < len(mapped) and 0 <= ti < len(mapped)):
                continue
            key = rel["key"]
            rule = RELATION_MAP.get(key)
            if rule is None:
                continue
            head, tail = mapped[hi], mapped[ti]
            if head is tail or head.text == tail.text:
                continue
            # 只接受头尾实体类型符合该关系 schema 约束的预测
            if head.type not in rule.head_types or tail.type not in rule.tail_types:
                continue
            sig = (head.text, key, tail.text)
            if sig in known:
                continue
            known.add(sig)
            new_triples.append(Triple(
                head=head, tail=tail, key=key, confidence=float(rel["confidence"]),
                sentence_index=sent.index, evidence=sent.text.strip(), trigger="",
                rule_base="model", relation_label="",
            ))
            for ent in (head, tail):
                if any(ent is c for c in candidates) and not any(ent is e for e in new_entities):
                    new_entities.append(ent)
    if new_entities:
        entities = sorted([*entities, *new_entities], key=lambda e: e.start)
        for i, e in enumerate(entities, start=1):
            e.id = f"e{i}"
    if new_triples:
        triples = [*triples, *new_triples]
    return entities, triples


def analyze(
    text: str,
    custom_terms: list[dict] | None = None,
    custom_triggers: dict[str, list[str]] | None = None,
    language: str = "zh",
    domain_packs: list[str] | None = None,
    custom_relations: list[dict] | None = None,
    domain_pack_data: dict | None = None,
    use_model: bool | None = None,
    model_mode: str | None = None,
    use_llm: bool | None = None,
) -> dict:
    """对文本执行实体识别与关系抽取，返回可直接序列化的结果。

    custom_terms     —— 用户自定义词典，[{"text": ..., "type": ...}]，同步注入 jieba
    custom_triggers  —— 用户自定义关系触发词，{关系 key: [触发词...]}
    domain_packs     —— 要挂载的领域包（全部平权、可叠加），默认 common + business
    custom_relations —— 用户自定义关系类型，[{key, label, head_types, tail_types, triggers}]
    language         —— "zh"（默认，内部调用保持中文链路）/ "auto"（按 CJK
                        占比自动选）/ "en"（spaCy 双引擎）
    use_model        —— 是否启用微调模型通道（中文 RoBERTa 实体 BIO + 实体对关系分类，
                        marker_v1 实体标记输入）。
                        None 时读环境变量 IE_MODEL_ENABLED（默认关闭）；模型文件
                        缺失或 transformers 不可用时自动跳过，规则结果不受影响。
    model_mode       —— "fallback"（默认，只给规则零关系的句子补关系）/
                        "union"（规则结果之外再补充模型发现的新关系）。
    use_llm          —— 是否启用零关系句的 LLM 兜底（DeepSeek；默认读环境变量
                        IE_LLM_FALLBACK=0 才关闭，默认开启且有密钥）。开启后仅在规则 / 模型 /
                        候选解读都没有产出任何关系时调用一次，结果标记为
                        source="llm" / rule_base="llm"、低置信 0.55–0.74。

    注意：默认值保留 "zh"，让评测、规则实验室等内部调用维持
    原来的确定性中文链路；面向用户的抽取接口默认传 "auto" 做自动识别。
    双引擎：中文走自研词典 + 触发词规则（零模型依赖），英文走 spaCy 的
    NER + 依存句法。两者输出同一套 schema。english 模块在函数内懒加载，
    因此未装 spaCy 的环境里中文链路完全不受影响。
    自动识别为确定性规则，判别细节写进结果的 language_detection 字段。
    """
    lang, detection = resolve_language(language, text)
    if lang == "en":
        from .english import analyze_en, llm_fallback_apply
        result = analyze_en(text)
        # 英文链路的 AI 兜底：spaCy 依存句法 + 属性兜底都没有产出任何关系时，
        # 再调一次 LLM，与中文链路同一开关 / 同一套 schema。LLM 也说没有关系
        # （或类型约束不过）时，关系列表保持为空。
        if not result["relations"] and llm_fallback.enabled(use_llm):
            result = llm_fallback_apply(text, result)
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
        # 可选模型通道：微调模型补关系（默认关闭；模型文件不在时自动跳过）。
        if use_model is None:
            use_model = os.environ.get("IE_MODEL_ENABLED", "").strip().lower() in (
                "1", "true", "yes", "on",
            )
        if use_model and model_extract.available():
            mode = (model_mode or os.environ.get("IE_MODEL_MODE", "fallback")).strip().lower()
            entities, triples = _model_augment(sentences, entities, triples, mode)
        # 多候选解读：代词指代有歧义时（「小明和小王打架了，他的爸爸打了他」），
        # 除主结果外并列给出各候选先行词的解读与启发式置信度（见 ambiguity.py）。
        amb_entities, amb_triples, alternatives = resolve_ambiguities(
            sentences, entities, triples
        )
        if amb_entities:
            entities = sorted([*entities, *amb_entities], key=lambda e: e.start)
            for i, e in enumerate(entities, start=1):
                e.id = f"e{i}"
        if amb_triples:
            triples = [*triples, *amb_triples]

    # 可选 LLM 兜底（默认关闭）：规则 / 模型 / 候选解读都没有关系的句子，
    # 在 analysis_lock 之外调用，避免网络耗时阻塞其它抽取请求。
    if not triples and llm_fallback.enabled(use_llm):
        llm_entities, llm_triples = llm_fallback.extract(text, sentences, entities)
        if llm_entities:
            entities = sorted([*entities, *llm_entities], key=lambda e: e.start)
            for i, e in enumerate(entities, start=1):
                e.id = f"e{i}"
        if llm_triples:
            triples = [*triples, *llm_triples]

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

    alternative_items = []
    for ai, alt in enumerate(alternatives, start=1):
        rels_out = []
        for ri, t in enumerate(alt["triples"], start=1):
            item = t.as_dict()
            item["id"] = f"a{ai}r{ri}"
            item["explanation"] = explain(item)
            rels_out.append(item)
        ents_out = []
        for e in alt["entities"]:
            d = e.as_dict()
            ents_out.append({
                "text": d["text"], "type": d["type"], "type_label": d["type_label"],
                "confidence": d["confidence"], "source": d["source"],
            })
        alternative_items.append({
            "id": f"alt{ai}",
            "label": alt["label"],
            "antecedent": alt["antecedent"],
            "confidence": alt["confidence"],
            "primary": alt["primary"],
            "note": alt["note"],
            "entities": ents_out,
            "relations": rels_out,
        })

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
        "alternatives": alternative_items,
        "alternatives_note": (
            "代词指代存在多种解读：按候选先行词分别给出关系与启发式置信度"
            "（先说到的候选优先，非模型概率）"
        ) if alternative_items else "",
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
