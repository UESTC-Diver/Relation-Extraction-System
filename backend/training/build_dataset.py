# -*- coding: utf-8 -*-
"""汇总开源数据 + DeepSeek 合成数据，切成模型训练用的 NER / 关系分类数据集。

输入：
    training/open/duie_ner.jsonl   training/open/duie_rel.jsonl
    training/open/cluener_train.jsonl / cluener_dev.jsonl
    training/open/msra_train.jsonl / msra_test.jsonl
    training/labels.jsonl          （DeepSeek 预标，source=generated/keyed/topic/failure）
    training/template_rows.jsonl   （句型模板合成，source=template/template_neg）
输出（training/kaggle_data/）：
    ner_train.jsonl / ner_dev.jsonl   句子 + 实体 span
    rel_train.jsonl / rel_dev.jsonl   实体对 + 关系 key（负例 label=NONE）
    stats.json                        统计

切分原则：我们的金标准 gold.json 与通用矩阵 general_cases.json 绝不进入这里，
保持「独立考试集」。开源数据用官方切分，合成数据整体 9:1 切分，固定种子可复现。
NER 不混入 DuIE（DuIE 是部分标注：只标出现在三元组里的实体，直接当 BIO 金标会教坏模型）。
关系样本只保留头尾实体类型符合该关系 schema 约束的正例（推理端也会按 schema 过滤）。
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
TRAIN_DIR = BASE / "training"
OPEN_DIR = TRAIN_DIR / "open"
OUT_DIR = TRAIN_DIR / "kaggle_data"
LABELS_PATH = TRAIN_DIR / "labels.jsonl"
TEMPLATE_PATH = TRAIN_DIR / "template_rows.jsonl"

SEED = 42
# 单关系最多保留多少条正样本（防止 action/author/kin 三家独大）
CAP_PER_KEY = {"action": 6000, "author": 6000, "kin": 6000}
# 每条句子最多采多少个负例对
MAX_NEG_PER_SENT = 3

sys.path.insert(0, str(BASE))
from app.nlp.lexicon import RELATION_RULES  # noqa: E402

REL_KEYS = [r.key for r in RELATION_RULES]
REL_LABELS = {r.key: r.label for r in RELATION_RULES}
REL_SPEC = {r.key: r for r in RELATION_RULES}
# 与推理端 model_extract._TYPE_COMPAT 一致：只有类型组合被某个关系允许的实体对才会进分类器
TYPE_COMPAT = {(h, t) for r in RELATION_RULES for h in r.head_types for t in r.tail_types}
# 可进入训练/验证的合成数据来源（labels.jsonl / template_rows.jsonl 里的 source 字段）
SYN_SOURCES = {"generated", "keyed", "topic", "neg", "template", "template_neg"}
# 边界负例来源：关系清空、全部类型兼容实体对都标 NONE
NEG_SOURCES = {"neg", "template_neg"}
# 验证集里 MSRA 官方 test 最多取多少句（控制每轮 dev 评估耗时）
MSRA_DEV_SAMPLE = 1000


def _norm_text(s: str) -> str:
    return re.sub(r"[\s，。？！,.?!；;：:、“”\"'（）()《》]", "", s or "")


def _eval_norms() -> set[str]:
    """评测集（gold + 通用矩阵）文本指纹：任何训练/验证文件都不得包含它们。"""
    out: set[str] = set()
    for path in (BASE / "eval" / "gold.json", BASE / "eval" / "general_cases.json"):
        if not path.exists():
            continue
        for c in json.loads(path.read_text(encoding="utf-8")).get("cases", []):
            out.add(_norm_text(c.get("text", "")))
    return out


EVAL_NORMS = _eval_norms()


def _is_eval_text(text: str) -> bool:
    return _norm_text(text) in EVAL_NORMS


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _dedupe(rows: list[dict]) -> list[dict]:
    seen, out = set(), []
    for r in rows:
        t = r.get("text", "")
        if t and t not in seen:
            seen.add(t)
            out.append(r)
    return out


def _split(rows: list[dict], dev_ratio: float, rng: random.Random):
    rows = list(rows)
    rng.shuffle(rows)
    n_dev = max(1, int(len(rows) * dev_ratio))
    return rows[n_dev:], rows[:n_dev]


def _norm_ents(ents: list[dict]) -> list[dict]:
    out = []
    for e in ents or []:
        try:
            s, en, typ = int(e["start"]), int(e["end"]), str(e["type"])
        except (KeyError, TypeError, ValueError):
            continue
        if en > s:
            out.append({"text": str(e.get("text") or ""), "start": s, "end": en,
                        "type": typ})
    out.sort(key=lambda x: x["start"])
    return out


def pair_rows(sent_id: str, text: str, ents: list[dict], rels: list[dict],
              rng: random.Random, all_compat_neg: bool = False) -> list[dict]:
    """把一句的标注展开成「(头实体, 尾实体) -> key」样本，并补负例。

    all_compat_neg=True（负例/边界句）：枚举所有类型组合被某个关系允许的实体对
    作为 NONE 负例，确保「主体—形容词」「人物—地点」等关键对都被训练到。
    """
    out = []
    pos: set[tuple[int, int]] = set()
    for r in rels or []:
        hi, ti, key = r.get("head_idx"), r.get("tail_idx"), r.get("key")
        if not isinstance(hi, int) or not isinstance(ti, int) or key not in REL_LABELS:
            continue
        if hi == ti or not (0 <= hi < len(ents)) or not (0 <= ti < len(ents)):
            continue
        # 头尾实体类型必须符合该关系的 schema（与推理端 pipeline 的过滤一致）
        spec = REL_SPEC.get(key)
        if spec is None:
            continue
        if ents[hi]["type"] not in spec.head_types or ents[ti]["type"] not in spec.tail_types:
            continue
        if (hi, ti) in pos:
            continue
        pos.add((hi, ti))
        out.append({
            "id": f"{sent_id}#{hi}-{ti}", "text": text,
            "head": ents[hi], "tail": ents[ti], "label": key,
        })
    # 负例：同句内没有关系的实体对
    cands = [(i, j) for i in range(len(ents)) for j in range(len(ents))
             if i != j and (i, j) not in pos]
    if cands:
        if all_compat_neg:
            cands = [(i, j) for i, j in cands
                     if (ents[i]["type"], ents[j]["type"]) in TYPE_COMPAT]
            k = len(cands)
        elif pos:
            k = min(len(cands), max(1, min(MAX_NEG_PER_SENT, len(pos))))
        else:
            k = min(len(cands), MAX_NEG_PER_SENT)
        for hi, ti in (cands if k == len(cands) else rng.sample(cands, k)):
            out.append({
                "id": f"{sent_id}#{hi}-{ti}#NEG", "text": text,
                "head": ents[hi], "tail": ents[ti], "label": "NONE",
            })
    return out


def cap_positives(rows: list[dict], rng: random.Random) -> list[dict]:
    negs = [r for r in rows if r["label"] == "NONE"]
    by_key: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["label"] != "NONE":
            by_key[r["label"]].append(r)
    kept: list[dict] = []
    for key, items in by_key.items():
        cap = CAP_PER_KEY.get(key)
        if cap and len(items) > cap:
            items = rng.sample(items, cap)
        kept.extend(items)
    out = kept + negs
    rng.shuffle(out)
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    # ---------- NER 数据（CLUENER + MSRA 官方切分 + 合成 9:1；不使用 DuIE 部分标注）
    clu_train = _dedupe(load_jsonl(OPEN_DIR / "cluener_train.jsonl"))
    clu_dev = _dedupe(load_jsonl(OPEN_DIR / "cluener_dev.jsonl"))
    msra_train = _dedupe(load_jsonl(OPEN_DIR / "msra_train.jsonl"))
    msra_test = _dedupe(load_jsonl(OPEN_DIR / "msra_test.jsonl"))
    msra_dev = (
        rng.sample(msra_test, MSRA_DEV_SAMPLE)
        if len(msra_test) > MSRA_DEV_SAMPLE else msra_test
    )

    syn_ner: list[dict] = []
    syn_rel_all: list[dict] = []
    syn_inputs = load_jsonl(LABELS_PATH) + load_jsonl(TEMPLATE_PATH)
    tmpl_rel = tmpl_neg = 0
    for r in syn_inputs:
        if not r.get("ok") or r.get("source") not in SYN_SOURCES:
            continue
        if _is_eval_text(r.get("text", "")):
            continue
        ents = _norm_ents(r.get("entities", []))
        if not ents:
            continue
        src = str(r.get("source") or "syn")
        if src == "template":
            tmpl_rel += 1
        elif src == "template_neg":
            tmpl_neg += 1
        # 负例/边界句由构造保证「按本项目口径不抽关系」，预标模型给的动作/属性关系
        # 一律清空，只保留实体；这些句子在关系任务里提供 NONE 负样本。
        rels = [] if src in NEG_SOURCES else list(r.get("relations") or [])
        row = {"id": r.get("id", ""), "text": r["text"], "entities": ents, "source": src}
        syn_ner.append(row)
        if rels or src in NEG_SOURCES:
            syn_rel_all.append({**row, "relations": rels})
    syn_ner = _dedupe(syn_ner)
    syn_rel_all = _dedupe(syn_rel_all)
    syn_tr, syn_dv = _split(syn_ner, 0.1, rng)
    dev_texts = {r["text"] for r in syn_dv}
    syn_rel_tr = [r for r in syn_rel_all if r["text"] not in dev_texts]
    syn_rel_dv = [r for r in syn_rel_all if r["text"] in dev_texts]

    def ner_row(r: dict) -> dict | None:
        if _is_eval_text(r.get("text", "")):
            return None
        ents = _norm_ents(r.get("entities", []))
        if not ents:
            return None
        return {"id": r["id"], "text": r["text"],
                "source": r.get("source") or "other", "entities": ents}

    ner_train = [x for r in (clu_train + msra_train + syn_tr) if (x := ner_row(r))]
    ner_dev = [x for r in (clu_dev + msra_dev + syn_dv) if (x := ner_row(r))]

    # ---------- 关系数据（DuIE 9:1 + 合成 9:1；schema 不符的正例在 pair_rows 里剔除）
    duie_rel = _dedupe(load_jsonl(OPEN_DIR / "duie_rel.jsonl"))
    duie_rel_tr, duie_rel_dv = _split(duie_rel, 0.1, rng)

    def expand(rows: list[dict]) -> list[dict]:
        out: list[dict] = []
        for r in rows:
            if _is_eval_text(r.get("text", "")):
                continue
            ents = _norm_ents(r.get("entities", []))
            out.extend(pair_rows(r.get("id", ""), r["text"], ents, r.get("relations", []),
                                 rng, all_compat_neg=(r.get("source") in NEG_SOURCES)))
        return out

    rel_train = cap_positives(expand(duie_rel_tr + syn_rel_tr), rng)
    rel_dev = expand(duie_rel_dv + syn_rel_dv)
    rel_dev_pos = [r for r in rel_dev if r["label"] != "NONE"]
    rel_dev_neg = [r for r in rel_dev if r["label"] == "NONE"]
    rng.shuffle(rel_dev_neg)
    rel_dev = cap_positives(rel_dev_pos + rel_dev_neg[:min(len(rel_dev_neg), 8000)], rng)

    def dump(name: str, rows: list[dict]) -> None:
        with (OUT_DIR / name).open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    dump("ner_train.jsonl", ner_train)
    dump("ner_dev.jsonl", ner_dev)
    dump("rel_train.jsonl", rel_train)
    dump("rel_dev.jsonl", rel_dev)

    stats = {
        "ner_train": len(ner_train), "ner_dev": len(ner_dev),
        "rel_train": len(rel_train), "rel_dev": len(rel_dev),
        "ner_train_entities": dict(Counter(e["type"] for r in ner_train for e in r["entities"])),
        "rel_train_labels": dict(Counter(r["label"] for r in rel_train)),
        "rel_dev_labels": dict(Counter(r["label"] for r in rel_dev)),
        "sources": {
            "duie_ner_excluded": len(load_jsonl(OPEN_DIR / "duie_ner.jsonl")),
            "duie_rel_sents": len(duie_rel),
            "cluener_train": len(clu_train), "cluener_dev": len(clu_dev),
            "msra_train": len(msra_train), "msra_dev_used": len(msra_dev),
            "synthetic_ner": len(syn_ner), "synthetic_rel_sents": len(syn_rel_all),
            "template_rel_sents": tmpl_rel, "template_neg_sents": tmpl_neg,
        },
    }
    (OUT_DIR / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(stats, ensure_ascii=False, indent=1)[:2400])


if __name__ == "__main__":
    main()
