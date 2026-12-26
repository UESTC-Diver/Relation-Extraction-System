# -*- coding: utf-8 -*-
"""通用领域压力集：规则引擎 vs spaCy 中文模型旁路对照。

对照设计（只变一个变量）：
* 规则侧：jieba + 领域包 + 五路实体识别 + 触发词关系规则（生产链路）。
* 模型侧：spaCy zh_core_web_sm 的 NER 替换实体识别层，关系仍用同一套
  RelationExtractor，从而量化「模型到底补了哪一步、补不了哪一步」。
* 若模型未安装，仅输出规则侧与各步断点，不报错、不臆造模型结果。

用法：python eval/compare_models.py [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.nlp.entity import Entity, refresh_gazetteers  # noqa: E402
from app.nlp.lexicon import apply_domain_packs  # noqa: E402
from app.nlp.pipeline import analyze  # noqa: E402
from app.nlp.relation import RelationExtractor  # noqa: E402
from app.nlp.tokenizer import split_sentences, sync_jieba_dictionary  # noqa: E402
from app.nlp.trace import trace_analyze  # noqa: E402

STRESS_PATH = Path(__file__).resolve().parent / "stress.json"

_SPA_TYPE = {
    "PERSON": "PERSON", "ORG": "ORG", "LOC": "LOC", "GPE": "LOC",
    "FAC": "LOC", "PRODUCT": "PRODUCT", "WORK_OF_ART": "PRODUCT",
}


def _load_spacy():
    try:
        import spacy
        return spacy.load("zh_core_web_sm")
    except Exception:
        return None


def _spacy_entities(nlp, text: str, sentences) -> list[Entity]:
    doc = nlp(text)
    raw = [
        Entity(e.start, e.end, e.text, _SPA_TYPE[e.label_], 100.0, "spacy")
        for e in doc.ents if e.label_ in _SPA_TYPE
    ]
    for i, e in enumerate(raw, start=1):
        e.id = f"e{i}"
    for s in sentences:
        for e in raw:
            if s.start <= e.start < s.end:
                e.sentence_index = s.index
    return raw


def _triples(extractor: RelationExtractor, sentences, entities) -> list[tuple[str, str, str]]:
    return [
        (t.head.text, t.key, t.tail.text)
        for t in extractor.extract(sentences, entities)
    ]


def _matched(gold, pred) -> int:
    return sum(1 for g in gold if (g["head"], g["relation"], g["tail"]) in pred)


def main() -> None:
    parser = argparse.ArgumentParser(description="通用压力集：规则引擎与 spaCy 模型旁路对照")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON")
    args = parser.parse_args()

    cases = json.loads(STRESS_PATH.read_text(encoding="utf-8"))["cases"]
    nlp = _load_spacy()
    extractor = RelationExtractor()
    rows = []

    for c in cases:
        text = c["text"]
        gold = [(g["head"], g["relation"], g["tail"]) for g in c["relations"]]
        rule = analyze(text, use_llm=False)
        trace = trace_analyze(text)
        stages = {s["key"]: s for s in trace["stages"]}
        rule_rels = [(r["head"], r["relation"], r["tail"]) for r in rule["relations"]]
        hit = _matched(c["relations"], rule_rels)
        if stages["dedupe"]["status"] == "error":
            breakpoint = (
                stages["entities"]["title"]
                if stages["entities"]["status"] == "error"
                else stages["triggers"]["title"]
            )
        elif hit < len(gold):
            breakpoint = "部分失手（实体边界）"
        else:
            breakpoint = "无"
        row = {
            "id": c["id"], "title": c["title"],
            "out_of_ontology": c.get("out_of_ontology", False),
            "gold": gold,
            "rule_entities": [(e["text"], e["type"]) for e in rule["entities"]],
            "rule_relations": rule_rels,
            "rule_hit": hit,
            "breakpoint": breakpoint,
        }
        if nlp is not None:
            apply_domain_packs(None)
            refresh_gazetteers()
            sync_jieba_dictionary()
            sentences = split_sentences(text)
            sp_ents = _spacy_entities(nlp, text, sentences)
            sp_rels = _triples(extractor, sentences, sp_ents)
            row["spacy_entities"] = [(e.text, e.type) for e in sp_ents]
            row["spacy_relations"] = sp_rels
            row["spacy_hit"] = _matched(c["relations"], sp_rels)
        rows.append(row)

    summary = {
        "model_available": nlp is not None,
        "cases": len(rows),
        "rule_hit_in_ontology": sum(r["rule_hit"] for r in rows if not r["out_of_ontology"]),
        "gold_in_ontology": sum(len(r["gold"]) for r in rows if not r["out_of_ontology"]),
        "rule_hit_out_of_ontology": sum(r["rule_hit"] for r in rows if r["out_of_ontology"]),
        "gold_out_of_ontology": sum(len(r["gold"]) for r in rows if r["out_of_ontology"]),
    }
    if nlp is not None:
        summary["spacy_hit_in_ontology"] = sum(
            r["spacy_hit"] for r in rows if not r["out_of_ontology"]
        )
        summary["spacy_hit_out_of_ontology"] = sum(
            r["spacy_hit"] for r in rows if r["out_of_ontology"]
        )

    report = {"summary": summary, "rows": rows}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    print("通用领域压力集 · 规则引擎 vs spaCy 中文模型旁路")
    print("=" * 88)
    print(f"spaCy 中文模型：{'可用' if nlp else '未安装（仅规则侧）'}")
    for r in rows:
        tag = "本体外" if r["out_of_ontology"] else "本体内"
        print(f"\n[{r['id']}] {r['title']}（{tag}，断点：{r['breakpoint']}）")
        print(f"  金标：{r['gold']}")
        print(f"  规则：实体 {r['rule_entities']} → 命中 {r['rule_hit']}/{len(r['gold'])}")
        if nlp is not None:
            print(f"  模型：实体 {r['spacy_entities']} → 命中 {r['spacy_hit']}/{len(r['gold'])}")
    print("\n" + "-" * 88)
    print(
        f"本体内命中：规则 {summary['rule_hit_in_ontology']}/{summary['gold_in_ontology']}"
        + (f" ｜ 模型旁路 {summary['spacy_hit_in_ontology']}/{summary['gold_in_ontology']}"
           if nlp else "")
    )
    print(
        f"本体外命中：规则 {summary['rule_hit_out_of_ontology']}/{summary['gold_out_of_ontology']}"
        + (f" ｜ 模型旁路 {summary['spacy_hit_out_of_ontology']}/{summary['gold_out_of_ontology']}"
           if nlp else "")
    )
    print("说明：只替换实体识别层，关系规则不变；本体外关系模型同样抽不出。")


if __name__ == "__main__":
    main()
