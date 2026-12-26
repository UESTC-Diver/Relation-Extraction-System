# -*- coding: utf-8 -*-
"""分步追踪：把 analyze() 每一步的中间快照暴露出来，用于定位断点。

追踪复用 entity.py / relation.py 的真实识别方法，不复制规则、不另起一套口径；
最终 result 直接调用 analyze() 取得，保证与生产结果完全一致。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from .attr import attr_extract
from .backfill import backfill_entities
from .copula import copula_extract
from .entity import Entity, refresh_gazetteers
from .lexicon import (
    apply_custom_triggers,
    apply_domain_packs,
    register_domain_pack,
)
from .open_rel import open_extract
from .pipeline import _engines, _item_to_triple, analysis_lock, analyze
from .relation import DocumentContext, Triple
from .tokenizer import split_sentences, sync_jieba_dictionary, tokenize

_ENTITY_SOURCES = (
    ("custom", "用户词典", lambda r, text, tokens, terms: r._custom_entities(text, terms)),
    ("gazetteer", "领域词典", lambda r, text, tokens, terms: r._dict_entities(text)),
    ("suffix", "后缀构词", lambda r, text, tokens, terms: r._suffix_entities(tokens)),
    ("context", "上下文规则", lambda r, text, tokens, terms: r._context_entities(text)),
    ("pattern", "正则与英文", lambda r, text, tokens, terms: r._pattern_entities(text)),
    ("pos", "词性兜底", lambda r, text, tokens, terms: r._pos_entities(tokens)),
)


def _entity_dict(e: Entity) -> dict:
    return {
        "text": e.text, "type": e.type, "score": e.score,
        "source": e.source, "start": e.start, "end": e.end,
        "sentence_index": e.sentence_index,
    }


def _triple_dict(t: Triple) -> dict:
    return {
        "head": t.head.text, "relation": t.key, "tail": t.tail.text,
        "head_type": t.head.type, "tail_type": t.tail.type,
        "trigger": t.trigger, "rule_base": t.rule_base,
        "confidence": round(t.confidence, 2),
        "sentence_index": t.sentence_index, "evidence": t.evidence.strip(),
    }


def _stage(key: str, title: str, status: str, summary: str, data: Any, note: str = "") -> dict:
    return {
        "key": key, "title": title, "status": status,
        "summary": summary, "note": note, "data": data,
    }


def trace_analyze(text: str, **kwargs: Any) -> dict:
    """执行与 analyze() 相同的链路，返回各步快照与最终结果。"""
    text = (text or "").strip()
    custom_terms = kwargs.get("custom_terms") or []
    if not text:
        return {
            "text": "",
            "stages": [_stage("input", "输入", "warn", "文本为空", {})],
            "result": analyze("", **kwargs),
        }

    with analysis_lock:
        for pack_name, pack_terms in (kwargs.get("domain_pack_data") or {}).items():
            register_domain_pack(pack_name, pack_terms)
        active_packs = apply_domain_packs(kwargs.get("domain_packs"))
        refresh_gazetteers()
        sync_jieba_dictionary(custom_terms)
        apply_custom_triggers(
            kwargs.get("custom_triggers"), kwargs.get("custom_relations")
        )
        recognizer, extractor = _engines()

        # ① 分句
        sentences = split_sentences(text)
        sent_data = [
            {"index": s.index, "start": s.start, "end": s.end, "text": s.text}
            for s in sentences
        ]
        stages = [_stage(
            "sentences", "分句", "ok", f"{len(sentences)} 句", sent_data,
            "按 。！？!?；; 与换行切分，保留全文字符偏移；不足 6 字的碎片并入上一句。",
        )]

        # ② 分词
        tokens = tokenize(text)
        tok_data = [
            {"text": t.text, "flag": t.flag, "start": t.start, "end": t.end}
            for t in tokens
        ]
        tok_summary = " · ".join(f"{t.text}/{t.flag}" for t in tokens[:24])
        if len(tokens) > 24:
            tok_summary += " …"
        stages.append(_stage(
            "tokens", "分词", "ok", tok_summary, tok_data,
            f"jieba.posseg + {len(active_packs)} 个平权领域包（{', '.join(active_packs)}）注入词典；此时只有词与词性，尚无实体。",
        ))

        # ③ 实体：五路候选 + 重叠消解
        raw_candidates = {
            source: fn(recognizer, text, tokens, custom_terms)
            for source, _, fn in _ENTITY_SOURCES
        }
        candidate_data = {
            label: [_entity_dict(e) for e in raw_candidates[source]]
            for source, label, _ in _ENTITY_SOURCES
        }
        all_cands = [e for group in raw_candidates.values() for e in group]
        accepted = recognizer._resolve_overlaps(all_cands)
        recognizer._assign_sentence(accepted, sentences)
        # ⑥ 关系触发词回填：触发词两侧缺实体时按规则类型约束补齐未登录词
        backfilled, replaced = backfill_entities(text, sentences, accepted)
        candidate_data["关系回填"] = [_entity_dict(e) for e in backfilled]
        gone = {id(e) for e in replaced}
        accepted = sorted(
            [*(e for e in accepted if id(e) not in gone), *backfilled],
            key=lambda e: e.start,
        )
        for i, e in enumerate(accepted, start=1):
            e.id = f"e{i}"
        accepted_spans = {(e.start, e.end) for e in accepted}
        rejected = [e for e in all_cands if (e.start, e.end) not in accepted_spans]
        ent_status = "error" if not accepted else ("ok" if backfilled else ("warn" if rejected else "ok"))
        ent_note = (
            "词典、后缀、上下文、正则与词性全落空，关系触发词两侧也取不到可回填的词语。"
            if not accepted else
            f"按跨度最长优先、同跨度分数优先消解重叠，{len(rejected)} 个候选被合并或丢弃；"
            f"关系触发词回填补出 {len(backfilled)} 个未登录实体（来源 trigger，置信度 0.62）。"
        )
        stages.append(_stage(
            "entities", "实体识别", ent_status,
            f"{len(accepted)} 个实体（{len(all_cands)} 个候选 + {len(backfilled)} 个回填）",
            {
                "candidates": candidate_data,
                "accepted": [_entity_dict(e) for e in accepted],
                "rejected": [_entity_dict(e) for e in rejected],
            },
            ent_note,
        ))

        # ④⑤ 关系：指代消解 → 句式模板 → 触发词扫描 → 去重
        by_sentence: dict[int, list[Entity]] = {}
        for e in accepted:
            by_sentence.setdefault(e.sentence_index, []).append(e)
        doc = DocumentContext()
        pseudo_all: list[dict] = []
        template_all: list[dict] = []
        trigger_all: list[dict] = []
        raw_triples: list[Triple] = []

        for sent in sentences:
            abs_ents = sorted(by_sentence.get(sent.index, []), key=lambda x: x.start)
            ents = []
            for e in abs_ents:
                start, end = e.start - sent.start, e.end - sent.start
                if start < 0 or end > len(sent.text):
                    continue
                ents.append(replace(e, start=start, end=end))
            pseudo = extractor._resolve_pronouns(sent, ents, doc)
            if not ents and not pseudo:
                doc.observe(abs_ents)
                doc.observe_objects(sent, ents)
                continue
            pseudo_all.extend({
                "sentence": sent.index, "text": p.text, "resolved": [r.text for r in p.resolved],
            } for p in pseudo)
            tpl = extractor._special_patterns(sent, ents)
            template_all.extend({"sentence": sent.index, **_triple_dict(t)} for t in tpl)
            trig = extractor._trigger_scan(sent, ents, pseudo, doc)
            trigger_all.extend({"sentence": sent.index, **_triple_dict(t)} for t in trig)
            raw_triples.extend(tpl)
            raw_triples.extend(trig)
            doc.observe(abs_ents)
            doc.observe_objects(sent, ents)

        # 整句没有关系的系词判断（什么是 X / A 是 B）先走系词兜底
        copula_new, copula_dropped, copula_items = copula_extract(
            sentences, accepted, raw_triples
        )
        if copula_dropped:
            gone = {id(e) for e in copula_dropped}
            accepted = [e for e in accepted if id(e) not in gone]
        if copula_new:
            accepted = sorted([*accepted, *copula_new], key=lambda e: e.start)
            for i, e in enumerate(accepted, start=1):
                e.id = f"e{i}"
            stages[2]["data"]["accepted"] = [_entity_dict(e) for e in accepted]
            stages[2]["status"] = "ok"
            stages[2]["summary"] = (
                f"{len(accepted)} 个实体（含 {len(copula_new)} 个系词回填概念）"
            )
            stages[2]["note"] = stages[2].get("note", "") + (
                f" 系词兜底补出 {len(copula_new)} 个概念实体（来源 copula，置信度 0.62）。"
            )
        copula_data: list[dict] = []
        for item in copula_items:
            ct = _item_to_triple(item)
            raw_triples.append(ct)
            copula_data.append({"sentence": ct.sentence_index, **_triple_dict(ct)})

        # 分句仍无关系时走形容词属性兜底（X 很 / 真 / 是…的 + 形容词）
        attr_new, attr_dropped, attr_items = attr_extract(
            sentences, accepted, raw_triples
        )
        if attr_dropped:
            gone = {id(e) for e in attr_dropped}
            accepted = [e for e in accepted if id(e) not in gone]
        if attr_new:
            accepted = sorted([*accepted, *attr_new], key=lambda e: e.start)
            for i, e in enumerate(accepted, start=1):
                e.id = f"e{i}"
            stages[2]["data"]["accepted"] = [_entity_dict(e) for e in accepted]
            stages[2]["status"] = "ok"
            stages[2]["summary"] = (
                f"{len(accepted)} 个实体（含 {len(attr_new)} 个属性句回填）"
            )
            stages[2]["note"] = stages[2].get("note", "") + (
                f" 属性句兜底补出 {len(attr_new)} 个实体（来源 attr，置信度 0.60）。"
            )
        attr_data: list[dict] = []
        for item in attr_items:
            at = _item_to_triple(item)
            raw_triples.append(at)
            attr_data.append({"sentence": at.sentence_index, **_triple_dict(at)})

        # 没有任何关系命中的句子走开放谓词兜底，同步回写追踪快照
        extra_ents, open_items = open_extract(sentences, accepted, raw_triples)
        if open_items:
            if extra_ents:
                accepted = sorted([*accepted, *extra_ents], key=lambda e: e.start)
                for i, e in enumerate(accepted, start=1):
                    e.id = f"e{i}"
                stages[2]["data"]["accepted"] = [_entity_dict(e) for e in accepted]
                stages[2]["status"] = "ok"
                stages[2]["summary"] = (
                    f"{len(accepted)} 个实体（含 {len(extra_ents)} 个开放谓词猜测）"
                )
                stages[2]["note"] = stages[2].get("note", "") + (
                    f" 开放谓词兜底按主谓宾猜出 {len(extra_ents)} 个实体（来源 guess，置信度 0.55）。"
                )
                stages[2]["status"] = "ok"
                stages[2]["summary"] = (
                    f"{len(accepted)} 个实体（含 {len(extra_ents)} 个开放谓词猜测）"
                )
                stages[2]["note"] = stages[2].get("note", "") + (
                    f" 开放谓词兜底按主谓宾猜出 {len(extra_ents)} 个实体（来源 guess，置信度 0.55）。"
                )
            for item in open_items:
                ot = Triple(
                    head=item["head"], tail=item["tail"], key=item["key"],
                    confidence=item["confidence"],
                    sentence_index=item["sentence_index"],
                    evidence=item["evidence"], trigger=item["trigger"],
                    rule_base=item["rule_base"], score_parts=item["score_parts"],
                    matched_template=item["matched_template"],
                    relation_label=item["relation_label"],
                )
                trigger_all.append({"sentence": ot.sentence_index, "open": True, **_triple_dict(ot)})
                raw_triples.append(ot)

        stages.append(_stage(
            "pronouns", "指代消解", "ok", f"{len(pseudo_all)} 个指代词", pseudo_all,
            "把「该公司 / 双方 / 后者」生成指向上下文实体的伪实体，落地后不进入输出。",
        ))
        stages.append(_stage(
            "templates", "句式模板", "ok" if template_all else "warn",
            f"{len(template_all)} 条命中", template_all,
            "在实体掩码句上跑正则，处理语序特殊或就近配对会搞反的句式。",
        ))
        stages.append(_stage(
            "triggers", "触发词扫描", "ok" if trigger_all else "error",
            f"{len(trigger_all)} 条命中", trigger_all,
            "按长度降序扫描触发词，跳过实体内部命中，在窗口内按头尾类型约束取最近兼容实体；并/且开头继承主语。",
        ))

        stages.append(_stage(
            "copula", "系词属性兜底", "ok" if copula_data else "warn",
            f"{len(copula_data)} 条关系",
            copula_data,
            "整句没有命中任何已登记关系时，按「A 是 B / A 属于 B / 什么是 X」补出 is_a 属性关系与概念实体（来源 copula，置信度 0.62）。",
        ))
        stages.append(_stage(
            "attr", "属性句兜底", "ok" if attr_data else "warn",
            f"{len(attr_data)} 条关系",
            attr_data,
            "分句没有任何已登记关系时，按「主语 + 很/真/越来越/有点 + 形容词」「X 又 A 又 B」「X 是 A 的」，以及无程度副词的「X + 形容词 / 叠词形容词（的、了、起来）」补出 ATTR 属性实体与 has_attr 关系（来源 attr，置信度 0.60）。",
        ))

        deduped = extractor._dedupe(raw_triples)
        dropped = [t for t in raw_triples if t not in deduped]
        stages.append(_stage(
            "dedupe", "去重与输出", "ok" if deduped else "error",
            f"{len(deduped)} 条三元组（去重前 {len(raw_triples)} 条）",
            {"final": [_triple_dict(t) for t in deduped], "dropped": [_triple_dict(t) for t in dropped]},
            "按置信度与句序合并冲突，去除自环与重复关系。",
        ))

    result = analyze(text, **kwargs)
    # 解释字段只做展示，与追踪快照并列返回，便于对照
    return {"text": text, "active_packs": list(active_packs), "stages": stages, "result": result}
