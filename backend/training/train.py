# -*- coding: utf-8 -*-
"""在 Kaggle GPU / 本机 CPU 上训练两个模型：实体识别（BIO）+ 实体对关系分类。

用法：
    # Kaggle 上（数据在 /kaggle/input/<slug>/，输出在 /kaggle/working/out/）
    python train.py --data-dir /kaggle/input/nlp-ie-training-data --out-dir /kaggle/working/out

    # 本机冒烟测试（CPU 也能几分钟跑完）
    python train.py --data-dir training/kaggle_data --out-dir training/smoke_out \
        --base-model hfl/rbt3 --limit-ner 400 --limit-rel 600 --epochs 1 \
        --batch-size 16 --no-amp

输出：
    out/ner/   finetuned token-classification 模型 + tokenizer
    out/rel/   finetuned sequence-classification 模型 + tokenizer（含实体标记特殊 token）
    out/label_maps.json   实体类型 / 关系 key 顺序 + 标记格式版本
    out/metrics.json      dev 指标（含分来源 / 分类别明细）

关系输入格式（marker_v1，推理端 app/nlp/model_extract.py 必须保持一致）：
    在原文中把实体包上位置与类型标记，例如
    王者荣耀主播<e1><t:PERSON>顺子</e1>在<e2><t:CONCEPT>抖王杯赛</e2>赛中表现出色
    <e1>…</e1> 为头实体，<e2>…</e2> 为尾实体；<t:TYPE> 紧跟开标记之后。
    特殊 token 在训练前加入 tokenizer，并 resize 模型 embedding。
"""

from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter
from pathlib import Path

import torch

try:  # Kaggle 基础镜像里通常已带 transformers；缺了就现装
    import transformers  # noqa: F401
except ImportError:  # pragma: no cover
    import subprocess
    import sys as _sys
    subprocess.check_call([_sys.executable, "-m", "pip", "install", "-q", "transformers"])

import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoModelForTokenClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
)

ENTITY_TYPES = ["PERSON", "ORG", "LOC", "TIME", "MONEY", "PRODUCT", "CONCEPT", "ATTR"]
REL_KEYS = [
    "acquire", "invest", "control", "subsidiary", "employ", "appoint",
    "headquarter", "locate", "found", "founded_at", "graduate", "born",
    "cooperate", "compete", "supply", "sign", "sue", "launch", "belong",
    "fond", "reside", "author", "kin", "action", "social", "study",
    "is_a", "has_attr",
]
NER_LABELS = ["O"] + [f"{p}-{t}" for t in ENTITY_TYPES for p in ("B", "I")]
REL_LABELS = ["NONE"] + REL_KEYS  # 0 = 无关系
MARKER_FORMAT = "marker_v1"
MARKER_TOKENS = ["<e1>", "</e1>", "<e2>", "</e2>"] + [f"<t:{t}>" for t in ENTITY_TYPES]


# ---------------------------------------------------------------- 通用

def set_seed(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)


def pick_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def resolve_data_dir(data_dir: str | None) -> Path:
    if data_dir:
        return Path(data_dir)
    # Kaggle 自动发现（挂载路径因版本而异，直接递归找 ner_train.jsonl）
    root = Path("/kaggle/input")
    if root.exists():
        hits = sorted(root.rglob("ner_train.jsonl"))
        if hits:
            return hits[0].parent
        try:
            print("[train] /kaggle/input 内容:", [str(p) for p in root.rglob("*")][:30], flush=True)
        except Exception:  # noqa: BLE001
            pass
    for cand in ("training/kaggle_data", "kaggle_data"):
        if (Path(cand) / "ner_train.jsonl").exists():
            return Path(cand)
    raise SystemExit("找不到数据目录，请用 --data-dir 指定")


def build_marked(text: str, head: dict, tail: dict) -> str | None:
    """把 (head, tail) 两个实体以 marker_v1 格式嵌进原文；越界/重叠返回 None。

    与推理端 app/nlp/model_extract.py 的 build_marked 必须逐字符一致。
    """
    try:
        hs, he = int(head["start"]), int(head["end"])
        ts, te = int(tail["start"]), int(tail["end"])
    except (KeyError, TypeError, ValueError):
        return None
    n = len(text)
    if not (0 <= hs < he <= n and 0 <= ts < te <= n):
        return None
    if hs < te and ts < he:  # 两个实体重叠，无法干净加标记
        return None
    htype = str(head.get("type") or "")
    ttype = str(tail.get("type") or "")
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


# ---------------------------------------------------------------- NER

class NerDataset(Dataset):
    """预先整批 tokenize（每个 epoch 只做 padding），避免 DataLoader 反复分词拖慢训练。"""

    def __init__(self, rows: list[dict], tokenizer, max_len: int, keep_offsets: bool = False):
        self.tokenizer = tokenizer
        self.max_len = max_len
        self.rows = rows
        self.label2id = {l: i for i, l in enumerate(NER_LABELS)}
        self.items: list[dict] = []
        for r in rows:
            text = r["text"]
            enc = tokenizer(
                text, truncation=True, max_length=max_len,
                return_offsets_mapping=True, add_special_tokens=True,
            )
            offsets = enc["offset_mapping"]
            labels = [-100] * len(offsets)
            for idx, (s, e) in enumerate(offsets):
                if not (s == 0 and e == 0):
                    labels[idx] = 0
            for ent in r.get("entities", []):
                s, e, typ = int(ent["start"]), int(ent["end"]), ent["type"]
                b_id = self.label2id.get(f"B-{typ}")
                i_id = self.label2id.get(f"I-{typ}")
                if b_id is None:
                    continue
                for idx, (ts, te) in enumerate(offsets):
                    if te == 0 and ts == 0:
                        continue
                    if te <= s or ts >= e:
                        continue
                    if labels[idx] in (0, -100) or ts <= s < te:
                        labels[idx] = b_id if ts <= s < te else i_id
            item = {
                "input_ids": enc["input_ids"],
                "attention_mask": enc["attention_mask"],
                "labels": labels,
            }
            if keep_offsets:
                item["offsets"] = offsets
            self.items.append(item)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int) -> dict:
        return self.items[i]

    def collate(self, batch: list[dict]) -> dict:
        maxlen = max(len(b["input_ids"]) for b in batch)
        pad = self.tokenizer.pad_token_id
        input_ids, attn, labels = [], [], []
        for b in batch:
            n = maxlen - len(b["input_ids"])
            input_ids.append(b["input_ids"] + [pad] * n)
            attn.append(b["attention_mask"] + [0] * n)
            labels.append(b["labels"] + [-100] * n)
        out = {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }
        if "offsets" in batch[0]:
            out["offsets"] = [b["offsets"] for b in batch]
        return out


def decode_ner(offsets: list[tuple[int, int]], pred: list[int]) -> set[tuple[int, int, str]]:
    """BIO 预测 -> 字符级实体集合 {(start, end, type)}。"""
    ents: set[tuple[int, int, str]] = set()
    cur: list | None = None

    def flush():
        nonlocal cur
        if cur is not None:
            ents.add((cur[0], cur[1], cur[2]))
            cur = None

    for (ts, te), pid in zip(offsets, pred):
        if ts == 0 and te == 0:  # 特殊 token
            flush()
            continue
        if pid <= 0:
            flush()
            continue
        prefix, _, typ = NER_LABELS[pid].partition("-")
        if prefix == "B":
            flush()
            cur = [ts, te, typ]
        else:
            if cur is not None and cur[2] == typ:
                cur[1] = max(cur[1], te)
            else:
                flush()
                cur = [ts, te, typ]
    flush()
    return {e for e in ents if e[0] < e[1]}


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4),
            "tp": tp, "fp": fp, "fn": fn}


def evaluate_ner(model, dataset: NerDataset, device, batch_size: int = 64) -> dict:
    model.eval()
    tp = fp = fn = 0
    by_source: dict[str, list[int]] = {}
    order = sorted(range(len(dataset)), key=lambda i: len(dataset.items[i]["input_ids"]))
    with torch.no_grad():
        for start in range(0, len(order), batch_size):
            idx = order[start:start + batch_size]
            batch = dataset.collate([dataset[i] for i in idx])
            logits = model(
                input_ids=batch["input_ids"].to(device),
                attention_mask=batch["attention_mask"].to(device),
            ).logits
            preds = logits.argmax(-1).cpu().tolist()
            for j, i in enumerate(idx):
                row = dataset.rows[i]
                gold = {(int(e["start"]), int(e["end"]), e["type"]) for e in row["entities"]}
                pred = decode_ner(batch["offsets"][j], preds[j])
                a, b, c = len(pred & gold), len(pred - gold), len(gold - pred)
                tp += a
                fp += b
                fn += c
                src = row.get("source") or "other"
                acc = by_source.setdefault(src, [0, 0, 0])
                acc[0] += a
                acc[1] += b
                acc[2] += c
    out = _prf(tp, fp, fn)
    out["by_source"] = {k: _prf(*v) for k, v in sorted(by_source.items())}
    return out


def _ner_weights(rows: list[dict], power: float) -> torch.Tensor | None:
    if power <= 0:
        return None
    counts = Counter(e["type"] for r in rows for e in r["entities"])
    if not counts:
        return None
    max_c = max(counts.values())
    w = torch.ones(len(NER_LABELS), dtype=torch.float)
    for i, label in enumerate(NER_LABELS):
        if label == "O":
            continue
        typ = label.split("-", 1)[1]
        c = counts.get(typ, 0)
        w[i] = 1.0 if c == 0 else min(4.0, max(1.0, (max_c / c) ** power))
    return w


def train_ner(rows_train, rows_dev, args, tokenizer, device, out_dir: Path) -> dict:
    train_ds = NerDataset(rows_train, tokenizer, args.max_len_ner, keep_offsets=False)
    dev_ds = NerDataset(rows_dev, tokenizer, args.max_len_ner, keep_offsets=True)
    model = AutoModelForTokenClassification.from_pretrained(
        args.base_model, num_labels=len(NER_LABELS),
        id2label={i: l for i, l in enumerate(NER_LABELS)},
        label2id={l: i for i, l in enumerate(NER_LABELS)},
    )
    model.resize_token_embeddings(len(tokenizer))
    model.to(device)

    weight = _ner_weights(rows_train, args.ner_weight_power)
    loss_fn = nn.CrossEntropyLoss(
        weight=weight.to(device) if weight is not None else None, ignore_index=-100
    )
    loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True,
        collate_fn=train_ds.collate, pin_memory=(device.type == "cuda"),
    )
    total_steps = max(1, len(loader) * args.epochs)
    warmup = int(total_steps * args.warmup_ratio)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    sched = get_linear_schedule_with_warmup(opt, warmup, total_steps)
    use_amp = device.type == "cuda" and not args.no_amp
    scaler = torch.cuda.amp.GradScaler(enabled=use_amp)

    best = {"f1": -1.0}
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for step, batch in enumerate(loader, 1):
            batch = {k: (v.to(device) if torch.is_tensor(v) else v) for k, v in batch.items()}
            opt.zero_grad(set_to_none=True)
            with torch.cuda.amp.autocast(enabled=use_amp):
                logits = model(
                    input_ids=batch["input_ids"], attention_mask=batch["attention_mask"],
                ).logits
                loss = loss_fn(logits.view(-1, logits.size(-1)), batch["labels"].view(-1))
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            total_loss += float(loss)
            if step % 300 == 0:
                print(f"[ner] epoch {ep} step {step}/{len(loader)} "
                      f"loss={total_loss / step:.4f} elapsed={time.time() - t0:.0f}s", flush=True)
        metrics = evaluate_ner(model, dev_ds, device)
        print(f"[ner] epoch {ep} dev: {metrics} ({time.time() - t0:.0f}s)", flush=True)
        if metrics["f1"] > best["f1"]:
            best = {**metrics, "epoch": ep}
            out_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(out_dir)
            tokenizer.save_pretrained(out_dir)
    print(f"[ner] best: {best}", flush=True)
    return best


# ---------------------------------------------------------------- REL

class RelDataset(Dataset):
    """实体对关系分类；输入为 marker_v1 标记后的句子。"""

    def __init__(self, rows: list[dict], tokenizer, max_len: int):
        self.tokenizer = tokenizer
        self.max_len = max_len
        self.label2id = {l: i for i, l in enumerate(REL_LABELS)}
        self.items: list[dict] = []
        self.rows: list[dict] = []
        for r in rows:
            marked = build_marked(r["text"], r["head"], r["tail"])
            if marked is None:
                continue
            enc = tokenizer(
                marked, truncation=True, max_length=max_len, add_special_tokens=True,
            )
            self.items.append({
                "input_ids": enc["input_ids"],
                "attention_mask": enc["attention_mask"],
                "labels": self.label2id.get(r["label"], 0),
            })
            self.rows.append(r)

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int) -> dict:
        return self.items[i]

    def collate(self, batch: list[dict]) -> dict:
        maxlen = max(len(b["input_ids"]) for b in batch)
        pad = self.tokenizer.pad_token_id
        input_ids, attn, labels = [], [], []
        for b in batch:
            n = maxlen - len(b["input_ids"])
            input_ids.append(b["input_ids"] + [pad] * n)
            attn.append(b["attention_mask"] + [0] * n)
            labels.append(b["labels"])
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }


def evaluate_rel(model, dataset: RelDataset, device, batch_size: int = 64) -> dict:
    model.eval()
    preds_all: list[int] = []
    gold_all: list[int] = []
    order = sorted(range(len(dataset)), key=lambda i: len(dataset.items[i]["input_ids"]))
    with torch.no_grad():
        for start in range(0, len(order), batch_size):
            idx = order[start:start + batch_size]
            batch = dataset.collate([dataset[i] for i in idx])
            logits = model(
                input_ids=batch["input_ids"].to(device),
                attention_mask=batch["attention_mask"].to(device),
            ).logits
            preds_all.extend(logits.argmax(-1).cpu().tolist())
            gold_all.extend(batch["labels"].tolist())
    n = len(gold_all)
    correct = sum(1 for p, g in zip(preds_all, gold_all) if p == g)
    tp = sum(1 for p, g in zip(preds_all, gold_all) if p == g and g != 0)
    fp = sum(1 for p, g in zip(preds_all, gold_all) if p != g and p != 0)
    fn = sum(1 for p, g in zip(preds_all, gold_all) if p != g and g != 0)
    btp = sum(1 for a, b in zip(preds_all, gold_all) if a != 0 and b != 0)
    bfp = sum(1 for a, b in zip(preds_all, gold_all) if a != 0 and b == 0)
    bfn = sum(1 for a, b in zip(preds_all, gold_all) if a == 0 and b != 0)

    per: dict[str, list[int]] = {}
    for p, g in zip(preds_all, gold_all):
        if p != 0:
            per.setdefault(REL_LABELS[p], [0, 0, 0, 0])
        if g != 0:
            slot = per.setdefault(REL_LABELS[g], [0, 0, 0, 0])
            slot[3] += 1
        if p == g:
            if g != 0:
                per[REL_LABELS[g]][0] += 1
        else:
            if p != 0:
                per[REL_LABELS[p]][1] += 1
            if g != 0:
                per[REL_LABELS[g]][2] += 1
    per_out = {}
    f1s = []
    for key, (a, b, c, sup) in per.items():
        if sup == 0 and a == 0 and b == 0:
            continue
        pr = _prf(a, b, c)
        per_out[key] = {"p": pr["precision"], "r": pr["recall"], "f1": pr["f1"],
                        "support": sup, "tp": a, "fp": b, "fn": c}
        if sup > 0:
            f1s.append(pr["f1"])
    return {
        "acc_all": round(correct / max(1, n), 4),
        "p": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "r": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "f1": round(2 * tp / (2 * tp + fp + fn), 4) if tp + fp + fn else 0.0,
        "n": n, "tp": tp, "fp": fp, "fn": fn,
        "has_rel_p": round(btp / (btp + bfp), 4) if btp + bfp else 0.0,
        "has_rel_r": round(btp / (btp + bfn), 4) if btp + bfn else 0.0,
        "has_rel_f1": round(2 * btp / (2 * btp + bfp + bfn), 4) if btp + bfp + bfn else 0.0,
        "macro_f1_pos": round(sum(f1s) / len(f1s), 4) if f1s else 0.0,
        "per_class": per_out,
    }


def _rel_weights(rows: list[dict], power: float) -> torch.Tensor | None:
    if power <= 0:
        return None
    counts = Counter(r["label"] for r in rows)
    if not counts:
        return None
    max_c = max(counts.values())
    w = torch.ones(len(REL_LABELS), dtype=torch.float)
    for i, label in enumerate(REL_LABELS):
        c = counts.get(label, 0)
        w[i] = 1.0 if c == 0 else min(4.0, max(0.5, (max_c / c) ** power))
    w = w / w.mean()  # 均值归一到 1，避免等效改变学习率量级
    return w


def train_rel(rows_train, rows_dev, args, tokenizer, device, out_dir: Path) -> dict:
    train_ds = RelDataset(rows_train, tokenizer, args.max_len_rel)
    dev_ds = RelDataset(rows_dev, tokenizer, args.max_len_rel)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base_model, num_labels=len(REL_LABELS),
        id2label={i: l for i, l in enumerate(REL_LABELS)},
        label2id={l: i for i, l in enumerate(REL_LABELS)},
    )
    model.resize_token_embeddings(len(tokenizer))
    model.to(device)

    weight = _rel_weights(rows_train, args.class_weight_power)
    loss_fn = nn.CrossEntropyLoss(weight=weight.to(device) if weight is not None else None)
    loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True,
        collate_fn=train_ds.collate, pin_memory=(device.type == "cuda"),
    )
    total_steps = max(1, len(loader) * args.epochs)
    warmup = int(total_steps * args.warmup_ratio)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    sched = get_linear_schedule_with_warmup(opt, warmup, total_steps)
    use_amp = device.type == "cuda" and not args.no_amp
    scaler = torch.cuda.amp.GradScaler(enabled=use_amp)

    best = {"f1": -1.0}
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for step, batch in enumerate(loader, 1):
            batch = {k: v.to(device) for k, v in batch.items()}
            opt.zero_grad(set_to_none=True)
            with torch.cuda.amp.autocast(enabled=use_amp):
                logits = model(
                    input_ids=batch["input_ids"], attention_mask=batch["attention_mask"],
                ).logits
                loss = loss_fn(logits, batch["labels"])
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            total_loss += float(loss)
            if step % 500 == 0:
                print(f"[rel] epoch {ep} step {step}/{len(loader)} "
                      f"loss={total_loss / step:.4f} elapsed={time.time() - t0:.0f}s", flush=True)
        metrics = evaluate_rel(model, dev_ds, device)
        print(f"[rel] epoch {ep} dev: {{'acc_all': {metrics['acc_all']}, 'p': {metrics['p']}, "
              f"'r': {metrics['r']}, 'f1': {metrics['f1']}, 'macro_f1_pos': {metrics['macro_f1_pos']}}} "
              f"({time.time() - t0:.0f}s)", flush=True)
        if metrics["f1"] > best["f1"]:
            best = {**metrics, "epoch": ep}
            out_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(out_dir)
            tokenizer.save_pretrained(out_dir)
    print(f"[rel] best: f1={best['f1']} epoch={best.get('epoch')} "
          f"macro_f1_pos={best.get('macro_f1_pos')}", flush=True)
    return best


# ---------------------------------------------------------------- 主入口

def maybe_limit(rows: list[dict], n: int, seed: int) -> list[dict]:
    if n and n < len(rows):
        rng = random.Random(seed)
        return rng.sample(rows, n)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--out-dir", default="/kaggle/working/out")
    ap.add_argument("--base-model", default="hfl/chinese-roberta-wwm-ext")
    ap.add_argument("--task", choices=["all", "ner", "rel"], default="all")
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--weight-decay", type=float, default=0.01)
    ap.add_argument("--warmup-ratio", type=float, default=0.1)
    ap.add_argument("--max-len-ner", type=int, default=160)
    ap.add_argument("--max-len-rel", type=int, default=160)
    ap.add_argument("--ner-weight-power", type=float, default=0.25)
    ap.add_argument("--class-weight-power", type=float, default=0.3)
    ap.add_argument("--no-amp", action="store_true")
    ap.add_argument("--limit-ner", type=int, default=0)
    ap.add_argument("--limit-rel", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    set_seed(args.seed)
    data_dir = resolve_data_dir(args.data_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    device = pick_device()
    print(f"[train] data={data_dir} out={out_dir} device={device} base={args.base_model} "
          f"epochs={args.epochs} bs={args.batch_size} lr={args.lr}", flush=True)

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    tokenizer.add_special_tokens({"additional_special_tokens": MARKER_TOKENS})
    metrics: dict = {"base_model": args.base_model, "device": str(device),
                     "format": MARKER_FORMAT, "args": vars(args)}

    if args.task in ("all", "ner"):
        tr = maybe_limit(read_jsonl(data_dir / "ner_train.jsonl"), args.limit_ner, args.seed)
        dv = maybe_limit(read_jsonl(data_dir / "ner_dev.jsonl"),
                         args.limit_ner // 3, args.seed)
        print(f"[ner] train={len(tr)} dev={len(dv)}", flush=True)
        metrics["ner"] = train_ner(tr, dv, args, tokenizer, device, out_dir / "ner")

    if args.task in ("all", "rel"):
        tr = maybe_limit(read_jsonl(data_dir / "rel_train.jsonl"), args.limit_rel, args.seed)
        dv = maybe_limit(read_jsonl(data_dir / "rel_dev.jsonl"),
                         args.limit_rel // 3, args.seed)
        print(f"[rel] train={len(tr)} dev={len(dv)}", flush=True)
        metrics["rel"] = train_rel(tr, dv, args, tokenizer, device, out_dir / "rel")

    (out_dir / "label_maps.json").write_text(
        json.dumps({
            "format": MARKER_FORMAT,
            "marker_tokens": MARKER_TOKENS,
            "entity_types": ENTITY_TYPES,
            "ner_labels": NER_LABELS,
            "rel_labels": REL_LABELS,
        }, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    compact = {k: v for k, v in metrics.items() if k != "args"}
    print("[train] done: base=", compact.get("base_model"), "device=", compact.get("device"),
          "ner_f1=", (compact.get("ner") or {}).get("f1"),
          "rel_f1=", (compact.get("rel") or {}).get("f1"),
          "rel_macro=", (compact.get("rel") or {}).get("macro_f1_pos"), flush=True)


if __name__ == "__main__":
    main()
