# -*- coding: utf-8 -*-
"""汇总开源数据 + DeepSeek 合成数据，切成模型训练用的 NER / 关系分类数据集。

输入：
    training/open/duie_ner.jsonl   training/open/duie_rel.jsonl
    training/open/cluener_train.jsonl / cluener_dev.jsonl
    training/labels.jsonl          （DeepSeek 预标，source=generated/failure）
输出（training/kaggle_data/）：
    ner_train.jsonl / ner_dev.jsonl   句子 + 实体 span
    rel_train.jsonl / rel_dev.jsonl   实体对 + 关系 key（负例 label=NONE）
    stats.json                        统计

切分原则：我们的金标准 gold.json 与通用矩阵 general_cases.json 绝不进入这里，
保持「独立考试集」。DuIE / CLUENER / 合成各自切分，shuffle 固定种子保证可复现。
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
TRAIN_DIR = BASE / "training"
OPEN_DIR = TRAIN_DIR / "open"
OUT_DIR = TRAIN_DIR / "kaggle_data"
LABELS_PATH = TRAIN_DIR / "labels.jsonl"

SEED = 42
# 单关系最多保留多少条正样本（防止 action/author/kin 三家独大）
CAP_PER_KEY = {"action": 6000, "author": 6000, "kin": 6000}
# 每条句子最多采多少个负例对
MAX_NEG_PER_SENT = 3

sys.path.insert(0, str(BASE))
from app.nlp.lexicon import RELATION_RULES  # noqa: E402

REL_KEYS = [r.key for r in RELATION_RULES]
REL_LABELS = {r.key: r.label for r in RELATION_RULES}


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
              rng: random.Random) -> list[dict]:
    """把一句的标注展开成「(头实体, 尾实体) -> key」样本，并补负例。"""
    out = []
    pos: set[tuple[int, int]] = set()
    for r in rels or []:
        hi, ti, key = r.get("head_idx"), r.get("tail_idx"), r.get("key")
        if not isinstance(hi, int) or not isinstance(ti, int) or key not in REL_LABELS:
            continue
        if hi == ti or not (0 <= hi < len(ents)) or not (0 <= ti < len(ents)):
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
        k = min(len(cands), max(1, min(MAX_NEG_PER_SENT, len(pos) or 1)))
        for hi, ti in rng.sample(cands, k):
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

    # ---------- NER 数据
    duie_ner = _dedupe(load_jsonl(OPEN_DIR / "duie_ner.jsonl"))
    clu_train = _dedupe(load_jsonl(OPEN_DIR / "cluener_train.jsonl"))
    clu_dev = _dedupe(load_jsonl(OPEN_DIR / "cluener_dev.jsonl"))

    duie_tr, duie_dv = _split(duie_ner, 0.1, rng)

    syn_ner = []
    for r in load_jsonl(LABELS_PATH):
        if r.get("source") == "generated" and r.get("ok") and r.get("entities"):
            syn_ner.append({"id": r["id"], "text": r["text"], "entities": r["entities"]})
    syn_ner = _dedupe(syn_ner)
    syn_tr, syn_dv = _split(syn_ner, 0.1, rng)

    def ner_row(r: dict) -> dict:
        return {"id": r["id"], "text": r["text"], "entities": _norm_ents(r.get("entities", []))}

    ner_train = [ner_row(r) for r in (duie_tr + clu_train + syn_tr)]
    ner_dev = [ner_row(r) for r in (duie_dv + clu_dev + syn_dv)]
    ner_train = [r for r in ner_train if r["entities"]]
    ner_dev = [r for r in ner_dev if r["entities"]]

    # ---------- 关系数据
    duie_rel = _dedupe(load_jsonl(OPEN_DIR / "duie_rel.jsonl"))
    rel_tr_src, rel_dv_src = _split(duie_rel, 0.1, rng)

    syn_rel_src = [
        {"id": r["id"], "text": r["text"], "entities": r.get("entities", []),
         "relations": r.get("relations", [])}
        for r in load_jsonl(LABELS_PATH)
        if r.get("source") == "generated" and r.get("ok") and r.get("relations")
    ]
    syn_rel_src = _dedupe(syn_rel_src)
    syn_rel_tr, syn_rel_dv = _split(syn_rel_src, 0.1, rng)

    def expand(rows: list[dict]) -> list[dict]:
        out: list[dict] = []
        for r in rows:
            ents = _norm_ents(r.get("entities", []))
            # 关系里的 head_idx/tail_idx 对应 labels 里的 entities 顺序，_norm_ents 不改顺序
            out.extend(pair_rows(r.get("id", ""), r["text"], ents, r.get("relations", []), rng))
        return out

    rel_train = cap_positives(expand(rel_tr_src + syn_rel_tr), rng)
    rel_dev = expand(rel_dv_src + syn_rel_dv)
    # 验证集同样限一下规模
    rel_dev_pos = [r for r in rel_dev if r["label"] != "NONE"]
    rel_dev_neg = [r for r in rel_dev if r["label"] == "NONE"]
    rng.shuffle(rel_dev_neg)
    rel_dev = cap_positives(rel_dev_pos + rel_dev_neg[:min(len(rel_dev_neg), 6000)], rng)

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
            "duie_ner": len(duie_ner), "cluener_train": len(clu_train),
            "synthetic_ner": len(syn_ner), "synthetic_rel_sents": len(syn_rel_src),
        },
    }
    (OUT_DIR / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(stats, ensure_ascii=False, indent=1)[:1800])


if __name__ == "__main__":
    main()
