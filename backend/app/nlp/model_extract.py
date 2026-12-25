# -*- coding: utf-8 -*-
"""可选深度学习通道：微调中文 RoBERTa 的实体识别（BIO）+ 实体对关系分类。

- 模型默认位于 backend/models/ie/{ner,rel,label_maps.json}（training/train.py 产出），
  也可用环境变量 IE_MODEL_DIR 指定别的目录；
- 模型文件缺失、格式版本不符、transformers/torch 未安装或标签映射损坏时
  available() 返回 False，调用方自动退回纯规则链路；
- 输出与规则引擎同构：实体为 dict（句内相对偏移），关系为 (head_idx, tail_idx, key, prob)；
- 关系分类输入采用 marker_v1（与 training/train.py 逐字符一致）：
  在原文里给头尾实体加 `<e1><t:TYPE>…</e1>` / `<e2><t:TYPE>…</e2>` 标记，
  特殊 token 随模型 tokenizer 一起保存/加载。

仅供 app/nlp/pipeline.py 在 use_model 模式下调用，线程安全由 pipeline 的
全局 analysis_lock 保证，这里只做一次性懒加载。
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from .lexicon import ENTITY_TYPE_ORDER, RELATION_RULES

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "ie"
ENTITY_TYPES = list(ENTITY_TYPE_ORDER)
REL_KEYS = [r.key for r in RELATION_RULES]
NER_LABELS = ["O"] + [f"{p}-{t}" for t in ENTITY_TYPES for p in ("B", "I")]
REL_LABELS = ["NONE"] + REL_KEYS
MARKER_FORMAT = "marker_v1"
MARKER_TOKENS = ["<e1>", "</e1>", "<e2>", "</e2>"] + [f"<t:{t}>" for t in ENTITY_TYPES]
_TYPE_COMPAT = {
    (h, t) for r in RELATION_RULES for h in r.head_types for t in r.tail_types
}

_state: dict = {"tried": False, "ok": False}
_lock = threading.Lock()

_QUESTION_ENDINGS = ("吗", "呢", "么")
_QUESTION_WORDS = ("是否", "是不是", "有没有", "能不能", "会不会")
_ATTR_NEG_CHARS = "不没未非别勿莫"
_ATTR_NEG_TOKENS = ("没有", "并非", "不算", "不太", "并不", "从未", "未能")
# 含「不」但语义是肯定性质的固定词（“生意不错”仍是肯定属性句）
_ATTR_POS_NEG_WORDS = (
    "不错", "不少", "不久", "不断", "不停", "不同", "不仅", "不但", "不过",
    "不凡", "不菲", "不乏", "不逊", "不乏",
)


def is_interrogative(text: str) -> bool:
    """疑问句 / 反问句：只提问不陈述事实，模型通道不作为关系来源。"""
    t = (text or "").strip()
    if not t:
        return False
    core = t.rstrip("。.!！…；; ")
    if core.endswith("?") or core.endswith("？"):
        return True
    if core.endswith(_QUESTION_ENDINGS):
        return True
    return any(w in core for w in _QUESTION_WORDS)


def attr_relation_valid(text: str, head: dict, tail: dict) -> bool:
    """has_attr 的语义有效性：属性关系必须是否定 / 疑问 / 程度补语之外的肯定陈述。

    与规则引擎 has_attr 的口径一致（“否定 / 疑问 / 无程度副词不猜”）：
    * 主语与属性词之间出现否定成分（“小明不聪明”“这朵花不漂亮”）不成立；
    * 属性词本身以否定开头（“不稳定”“不耐用”）不成立，固定肯定词（“不错”）除外；
    * 「V + 得 + 补语」（“小王跑得很快”）是程度补语而非属性断言。
    """
    try:
        hs, he = int(head["start"]), int(head["end"])
        ts, te = int(tail["start"]), int(tail["end"])
    except (KeyError, TypeError, ValueError):
        return False
    n = len(text)
    if not (0 <= hs < he <= n and 0 <= ts < te <= n):
        return False
    tail_text = text[ts:te]
    if not tail_text.strip(_ATTR_NEG_CHARS):
        return False
    if tail_text.startswith("得"):
        return False
    if any(tail_text.startswith(w) for w in _ATTR_NEG_TOKENS):
        return False
    if tail_text[0] in _ATTR_NEG_CHARS and not any(
        tail_text.startswith(w) for w in _ATTR_POS_NEG_WORDS
    ):
        return False
    if he <= ts:
        ctx, span = text[he:ts], text[he:te]
    else:
        ctx, span = text[te:hs], text[hs:te]
    if any(w in ctx for w in _ATTR_NEG_TOKENS):
        return False
    if any(ch in ctx for ch in _ATTR_NEG_CHARS):
        return False
    if "得" in span:
        return False
    return True


def model_root() -> Path:
    env = os.environ.get("IE_MODEL_DIR", "").strip()
    return Path(env) if env else DEFAULT_MODEL_DIR


def build_marked(text: str, head: dict, tail: dict) -> str | None:
    """把 (head, tail) 两个实体以 marker_v1 格式嵌进原文；越界/重叠返回 None。

    与 training/train.py 的 build_marked 必须逐字符一致。
    """
    try:
        hs, he = int(head["start"]), int(head["end"])
        ts, te = int(tail["start"]), int(tail["end"])
    except (KeyError, TypeError, ValueError):
        return None
    n = len(text)
    if not (0 <= hs < he <= n and 0 <= ts < te <= n):
        return None
    if hs < te and ts < he:
        return None
    htype = str(head.get("type") or "")
    ttype = str(tail.get("type") or "")
    if htype not in ENTITY_TYPES or ttype not in ENTITY_TYPES:
        return None
    segs = sorted([(hs, he, htype, 1), (ts, te, ttype, 2)])
    parts: list[str] = []
    pos = 0
    for s, e, typ, idx in segs:
        parts.append(text[pos:s])
        parts.append(f"<e{idx}><t:{typ}>")
        parts.append(text[s:e])
        parts.append(f"</e{idx}>")
        pos = e
    parts.append(text[pos:])
    return "".join(parts)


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
            maps_path = root / "label_maps.json"
            if not (
                (ner_dir / "config.json").exists()
                and (rel_dir / "config.json").exists()
                and maps_path.exists()
            ):
                return False
            maps = json.loads(maps_path.read_text(encoding="utf-8"))
            # 旧版（3.12.0 的无标记拼接模型）格式不符：直接判不可用，避免错配输入
            if maps.get("format") != MARKER_FORMAT:
                return False
            ner_labels = list(maps.get("ner_labels") or NER_LABELS)
            rel_labels = list(maps.get("rel_labels") or REL_LABELS)
            if len(ner_labels) != 17 or len(rel_labels) != 29:
                return False
            import torch
            from transformers import (
                AutoModelForSequenceClassification,
                AutoModelForTokenClassification,
                AutoTokenizer,
            )

            tokenizer = AutoTokenizer.from_pretrained(str(ner_dir))
            vocab = tokenizer.get_vocab()
            if any(t not in vocab for t in MARKER_TOKENS):
                return False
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
    """BIO 预测 -> 实体列表 [{start,end,type,score,text}]（句内偏移）。"""
    out: list[list] = []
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
                     max_len_ner: int = 160, max_len_rel: int = 160) -> dict:
    """对单个句子做实体 + 关系联合预测；未加载模型时返回空结构。

    rel_threshold 为 None 时读环境变量 IE_MODEL_THRESHOLD（默认 0.95：
    只在高置信时补充规则零关系句，避免在负例/边界句上误报）。
    """
    if not _load() or not text.strip():
        return {"entities": [], "relations": []}
    if rel_threshold is None:
        try:
            rel_threshold = float(os.environ.get("IE_MODEL_THRESHOLD", "0.95"))
        except ValueError:
            rel_threshold = 0.95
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
    # 只对「实体类型组合至少被一个关系 schema 允许」的有序对跑关系分类
    pairs = [
        (i, j) for i in range(len(ents)) for j in range(len(ents))
        if i != j and (ents[i]["type"], ents[j]["type"]) in _TYPE_COMPAT
    ]
    marked: list[tuple[int, int, str]] = []
    for i, j in pairs:
        m = build_marked(text, ents[i], ents[j])
        if m is not None:
            marked.append((i, j, m))
    if marked:
        batch = tok(
            [m for _, _, m in marked], padding=True, truncation=True,
            max_length=max_len_rel, return_tensors="pt",
        )
        with torch.no_grad():
            logits = rel(**batch).logits
            prob = torch.softmax(logits, dim=-1)
            top_prob, top_idx = prob.max(dim=-1)
        for (hi, ti, _), pid, p in zip(marked, top_idx.tolist(), top_prob.tolist()):
            if pid == 0 or p < rel_threshold:
                continue
            key = _state["rel_labels"][pid]
            relations.append({
                "head_idx": hi, "tail_idx": ti,
                "key": key if key in REL_KEYS else "action",
                "confidence": round(float(p), 4),
            })
    # 语义有效性约束：疑问句不产生关系；has_attr 需通过否定/程度补语检查
    if is_interrogative(text):
        relations = []
    else:
        relations = [
            r for r in relations
            if r["key"] != "has_attr"
            or attr_relation_valid(text, ents[r["head_idx"]], ents[r["tail_idx"]])
        ]
    return {"entities": ents, "relations": relations}
