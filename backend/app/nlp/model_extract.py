# -*- coding: utf-8 -*-
"""可选深度学习通道：微调 hfl/rbt3 的实体识别（BIO）+ 实体对关系分类。

- 模型默认位于 backend/models/ie/{ner,rel}（training/train.py 产出），
  也可用环境变量 IE_MODEL_DIR 指定别的目录；
- 模型文件缺失、transformers/torch 未安装时 available() 返回 False，
  调用方自动退回纯规则链路，不影响现有功能与测试；
- 输出与规则引擎同构：实体为 dict（句内相对偏移），关系为 (head_idx, tail_idx, key, prob)。

仅供 app/nlp/pipeline.py 在 use_model 模式下调用，线程安全由 pipeline 的
全局 analysis_lock 保证，这里只做一次性懒加载。
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from .lexicon import ENTITY_TYPE_ORDER, RELATION_RULES  # noqa: F401

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "ie"
ENTITY_TYPES = list(ENTITY_TYPE_ORDER)
REL_KEYS = [r.key for r in RELATION_RULES]
NER_LABELS = ["O"] + [f"{p}-{t}" for t in ENTITY_TYPES for p in ("B", "I")]
REL_LABELS = ["NONE"] + REL_KEYS

_state: dict = {"tried": False, "ok": False}
_lock = threading.Lock()


def model_root() -> Path:
    env = os.environ.get("IE_MODEL_DIR", "").strip()
    return Path(env) if env else DEFAULT_MODEL_DIR


def _load() -> bool:
    """懒加载模型；失败时记录 ok=False 且不再重试。"""
    global _state
    with _lock:
        if _state["tried"]:
            return bool(_state["ok"])
        _state["tried"] = True
        try:
            root = model_root()
            ner_dir, rel_dir = root / "ner", root / "rel"
            if not ((ner_dir / "config.json").exists() and (rel_dir / "config.json").exists()):
                return False
            import torch
            from transformers import (
                AutoModelForSequenceClassification,
                AutoModelForTokenClassification,
                AutoTokenizer,
            )

            maps_path = root / "label_maps.json"
            ner_labels = NER_LABELS
            rel_labels = REL_LABELS
            if maps_path.exists():
                maps = json.loads(maps_path.read_text(encoding="utf-8"))
                ner_labels = list(maps.get("ner_labels") or NER_LABELS)
                rel_labels = list(maps.get("rel_labels") or REL_LABELS)

            tokenizer = AutoTokenizer.from_pretrained(str(ner_dir))
            ner = AutoModelForTokenClassification.from_pretrained(str(ner_dir))
            rel = AutoModelForSequenceClassification.from_pretrained(str(rel_dir))
            ner.eval()
            rel.eval()
            _state.update({
                "ok": True, "torch": torch, "tokenizer": tokenizer,
                "ner": ner, "rel": rel, "ner_labels": ner_labels,
                "rel_labels": rel_labels,
            })
        except Exception:  # noqa: BLE001 —— 任何加载问题都退回纯规则
            _state["ok"] = False
        return bool(_state["ok"])


def available() -> bool:
    return _load()


def _decode_ner(offsets: list[tuple[int, int]], pred: list[int],
                probs: list[float], labels: list[str]) -> list[dict]:
    """BIO 预测 -> 实体列表 [{start,end,text,type,score}]（句内偏移）。"""
    out: list[dict] = []
    cur: list | None = None

    def flush():
        nonlocal cur
        if cur is not None and cur[0] < cur[1]:
            out.append(cur)
        cur = None

    for (ts, te), pid, pr in zip(offsets, pred, probs):
        if ts == 0 and te == 0:
            flush()
            continue
        if pid <= 0:
            flush()
            continue
        prefix, _, typ = labels[pid].partition("-")
        if prefix == "B":
            flush()
            cur = [ts, te, typ, pr, 1]
        elif cur is not None and cur[2] == typ:
            cur[1] = max(cur[1], te)
            cur[3] += pr
            cur[4] += 1
        else:
            flush()
            cur = [ts, te, typ, pr, 1]
    flush()
    return [
        {"start": s, "end": e, "type": t, "score": round(sc / n, 4), "text": ""}
        for s, e, t, sc, n in out
    ]


def predict_sentence(text: str, rel_threshold: float | None = None,
                     max_len_ner: int = 160, max_len_rel: int = 144) -> dict:
    """对单个句子做实体 + 关系联合预测；未加载模型时返回空结果。

    rel_threshold 为 None 时读环境变量 IE_MODEL_THRESHOLD（默认 0.5）。
    """
    if not _load() or not text.strip():
        return {"entities": [], "relations": []}
    if rel_threshold is None:
        try:
            rel_threshold = float(os.environ.get("IE_MODEL_THRESHOLD", "0.5"))
        except ValueError:
            rel_threshold = 0.5
    torch = _state["torch"]
    tok = _state["tokenizer"]
    ner, rel = _state["ner"], _state["rel"]

    enc = tok(text, truncation=True, max_length=max_len_ner,
              return_offsets_mapping=True, add_special_tokens=True)
    offsets = enc["offset_mapping"]
    with torch.no_grad():
        logits = ner(
            input_ids=torch.tensor([enc["input_ids"]]),
            attention_mask=torch.tensor([enc["attention_mask"]]),
        ).logits[0]
        probs = torch.softmax(logits, dim=-1)
        conf, pred = probs.max(dim=-1)
    ents = _decode_ner(offsets, pred.tolist(), conf.tolist(), _state["ner_labels"])
    for e in ents:
        e["text"] = text[e["start"]:e["end"]]

    relations: list[dict] = []
    if len(ents) >= 2:
        pairs = [(i, j) for i in range(len(ents)) for j in range(len(ents)) if i != j]
        texts_b = [f"{ents[i]['text']} [SEP] {ents[j]['text']}" for i, j in pairs]
        with torch.no_grad():
            batch = tok(
                [text] * len(pairs), texts_b, padding=True, truncation=True,
                max_length=max_len_rel, return_tensors="pt",
            )
            logits = rel(**batch).logits
            prob = torch.softmax(logits, dim=-1)
        top_prob, top_idx = prob.max(dim=-1)
        for (hi, ti), pid, p in zip(pairs, top_idx.tolist(), top_prob.tolist()):
            if pid == 0 or p < rel_threshold:
                continue
            key = _state["rel_labels"][pid]
            relations.append({
                "head_idx": hi, "tail_idx": ti, "key": key if key in REL_KEYS else "action",
                "confidence": round(float(p), 4),
            })
    return {"entities": ents, "relations": relations}
