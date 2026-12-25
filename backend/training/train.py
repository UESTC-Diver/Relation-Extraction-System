# -*- coding: utf-8 -*-
"""在 Kaggle GPU / 本机 CPU 上训练两个模型：实体识别（BIO）+ 实体对关系分类。

用法：
    # Kaggle 上（数据在 /kaggle/input/<slug>/，输出在 /kaggle/working/out/）
    python train.py --data-dir /kaggle/input/nlp-ie-training-data --out-dir /kaggle/working/out

    # 本机冒烟测试（CPU 也能几分钟跑完）
    python train.py --data-dir training/kaggle_data --out-dir training/smoke_out \
        --limit-ner 400 --limit-rel 600 --epochs 1 --batch-size 16

输出：
    out/ner/   finetuned token-classification 模型 + tokenizer
    out/rel/   finetuned sequence-classification 模型 + tokenizer
    out/label_maps.json   实体类型 / 关系 key 的固定顺序
    out/metrics.json      dev 指标

注意：REL_KEYS 的顺序必须与 backend/app/nlp/lexicon.py 的 RELATION_RULES 一致，
      label_maps.json 会落盘，接入时以它为准。
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import torch

try:  # Kaggle 基础镜像里通常已带 transformers；缺了就现装
    import transformers  # noqa: F401
except ImportError:  # pragma: no cover
    import subprocess
    import sys as _sys
    subprocess.check_call([_sys.executable, "-m", "pip", "install", "-q", "transformers"])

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


# ---------------------------------------------------------------- NER

class NerDataset(Dataset):
    def __init__(self, rows: list[dict], tokenizer, max_len: int):
        self.tokenizer = tokenizer
        self.max_len = max_len
        self.rows = rows
        self.label2id = {l: i for i, l in enumerate(NER_LABELS)}

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int) -> dict:
        r = self.rows[i]
        text = r["text"]
        enc = self.tokenizer(
            text, truncation=True, max_length=self.max_len,
            return_offsets_mapping=True, add_special_tokens=True,
        )
        offsets = enc["offset_mapping"]
        labels = [-100] * len(offsets)
        # 先给非特殊 token 标 O
        for idx, (s, e) in enumerate(offsets):
            if not (s == 0 and e == 0):
                labels[idx] = 0
        for ent in r["entities"]:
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
        return {
            "input_ids": enc["input_ids"],
            "attention_mask": enc["attention_mask"],
            "labels": labels,
            "offsets": offsets,
        }

    def collate(self, batch: list[dict]) -> dict:
        maxlen = max(len(b["input_ids"]) for b in batch)
        pad = self.tokenizer.pad_token_id
        input_ids, attn, labels, offsets = [], [], [], []
        for b in batch:
            n = maxlen - len(b["input_ids"])
            input_ids.append(b["input_ids"] + [pad] * n)
            attn.append(b["attention_mask"] + [0] * n)
            labels.append(b["labels"] + [-100] * n)
            offsets.append(b["offsets"])
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
            "offsets": offsets,
        }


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
    # 过滤掉空/异常 span（特殊 token 等）
    return {e for e in ents if e[0] < e[1]}


def evaluate_ner(model, dataset: NerDataset, device, batch_size: int = 64) -> dict:
    model.eval()
    tp = fp = fn = 0
    order = sorted(range(len(dataset)), key=lambda i: len(dataset.rows[i]["text"]))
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
                gold = {
                    (int(e["start"]), int(e["end"]), e["type"])
                    for e in dataset.rows[i]["entities"]
                }
                pred = decode_ner(batch["offsets"][j], preds[j])
                tp += len(pred & gold)
                fp += len(pred - gold)
                fn += len(gold - pred)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4),
            "tp": tp, "fp": fp, "fn": fn}


def train_ner(rows_train, rows_dev, args, tokenizer, device, out_dir: Path) -> dict:
    train_ds = NerDataset(rows_train, tokenizer, args.max_len_ner)
    dev_ds = NerDataset(rows_dev, tokenizer, args.max_len_ner)
    model = AutoModelForTokenClassification.from_pretrained(
        args.base_model, num_labels=len(NER_LABELS),
        id2label={i: l for i, l in enumerate(NER_LABELS)},
        label2id={l: i for i, l in enumerate(NER_LABELS)},
    ).to(device)

    loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True,
        collate_fn=lambda b: _move(train_ds.collate(b), device),
    )
    total_steps = max(1, len(loader) * args.epochs)
    warmup = int(total_steps * 0.1)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    sched = get_linear_schedule_with_warmup(opt, warmup, total_steps)

    best = {"f1": -1.0}
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for step, batch in enumerate(loader, 1):
            out = model(**batch)
            loss = out.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            total_loss += float(loss)
            if step % 200 == 0:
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
    def __init__(self, rows: list[dict], tokenizer, max_len: int):
        self.tokenizer = tokenizer
        self.max_len = max_len
        self.rows = rows
        self.label2id = {l: i for i, l in enumerate(REL_LABELS)}

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, i: int) -> dict:
        r = self.rows[i]
        text = r["text"]

        def _span(ent: dict) -> str:
            return ent.get("text") or text[int(ent["start"]):int(ent["end"])]

        head = _span(r["head"])
        tail = _span(r["tail"])
        enc = self.tokenizer(
            r["text"], f"{head} [SEP] {tail}",
            truncation=True, max_length=self.max_len, add_special_tokens=True,
        )
        return {
            "input_ids": enc["input_ids"],
            "attention_mask": enc["attention_mask"],
            "label": self.label2id.get(r["label"], 0),
        }

    def collate(self, batch: list[dict]) -> dict:
        maxlen = max(len(b["input_ids"]) for b in batch)
        pad = self.tokenizer.pad_token_id
        input_ids, attn, labels = [], [], []
        for b in batch:
            n = maxlen - len(b["input_ids"])
            input_ids.append(b["input_ids"] + [pad] * n)
            attn.append(b["attention_mask"] + [0] * n)
            labels.append(b["label"])
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attn, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }


def _move(batch: dict, device) -> dict:
    return {k: (v.to(device) if torch.is_tensor(v) else v) for k, v in batch.items()}


def evaluate_rel(model, dataset: RelDataset, device, batch_size: int = 64) -> dict:
    model.eval()
    preds_all: list[int] = []
    gold_all: list[int] = []
    order = sorted(range(len(dataset)), key=lambda i: len(dataset.rows[i]["text"]))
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
    # 正类（忽略 NONE）的 micro P/R/F1
    tp = sum(1 for p, g in zip(preds_all, gold_all) if p == g and g != 0)
    fp = sum(1 for p, g in zip(preds_all, gold_all) if p != g and p != 0)
    fn = sum(1 for p, g in zip(preds_all, gold_all) if p != g and g != 0)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    # 有/无关系二分类（关系正例 vs NONE）
    btp = sum(1 for a, b in zip(preds_all, gold_all) if a != 0 and b != 0)
    bfp = sum(1 for a, b in zip(preds_all, gold_all) if a != 0 and b == 0)
    bfn = sum(1 for a, b in zip(preds_all, gold_all) if a == 0 and b != 0)
    bp = btp / (btp + bfp) if btp + bfp else 0.0
    br = btp / (btp + bfn) if btp + bfn else 0.0
    bf = 2 * bp * br / (bp + br) if bp + br else 0.0
    return {
        "acc_all": round(correct / max(1, n), 4),
        "p": round(p, 4), "r": round(r, 4), "f1": round(f, 4),
        "n": n, "tp": tp, "fp": fp, "fn": fn,
        "has_rel_p": round(bp, 4), "has_rel_r": round(br, 4), "has_rel_f1": round(bf, 4),
    }


def train_rel(rows_train, rows_dev, args, tokenizer, device, out_dir: Path) -> dict:
    train_ds = RelDataset(rows_train, tokenizer, args.max_len_rel)
    dev_ds = RelDataset(rows_dev, tokenizer, args.max_len_rel)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.base_model, num_labels=len(REL_LABELS),
        id2label={i: l for i, l in enumerate(REL_LABELS)},
        label2id={l: i for i, l in enumerate(REL_LABELS)},
    ).to(device)

    loader = DataLoader(
        train_ds, batch_size=args.batch_size, shuffle=True,
        collate_fn=lambda b: _move(train_ds.collate(b), device),
    )
    total_steps = max(1, len(loader) * args.epochs)
    warmup = int(total_steps * 0.1)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    sched = get_linear_schedule_with_warmup(opt, warmup, total_steps)

    best = {"f1": -1.0}
    t0 = time.time()
    for ep in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for step, batch in enumerate(loader, 1):
            out = model(**batch)
            loss = out.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            total_loss += float(loss)
            if step % 300 == 0:
                print(f"[rel] epoch {ep} step {step}/{len(loader)} "
                      f"loss={total_loss / step:.4f} elapsed={time.time() - t0:.0f}s", flush=True)
        metrics = evaluate_rel(model, dev_ds, device)
        print(f"[rel] epoch {ep} dev: {metrics} ({time.time() - t0:.0f}s)", flush=True)
        if metrics["f1"] > best["f1"]:
            best = {**metrics, "epoch": ep}
            out_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(out_dir)
            tokenizer.save_pretrained(out_dir)
    print(f"[rel] best: {best}", flush=True)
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
    ap.add_argument("--base-model", default="hfl/rbt3")
    ap.add_argument("--task", choices=["all", "ner", "rel"], default="all")
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--max-len-ner", type=int, default=160)
    ap.add_argument("--max-len-rel", type=int, default=144)
    ap.add_argument("--limit-ner", type=int, default=0)
    ap.add_argument("--limit-rel", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    set_seed(args.seed)
    data_dir = resolve_data_dir(args.data_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    device = pick_device()
    print(f"[train] data={data_dir} out={out_dir} device={device} base={args.base_model}", flush=True)

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    metrics: dict = {"base_model": args.base_model, "device": str(device)}

    if args.task in ("all", "ner"):
        tr = maybe_limit(read_jsonl(data_dir / "ner_train.jsonl"), args.limit_ner, args.seed)
        dv = maybe_limit(read_jsonl(data_dir / "ner_dev.jsonl"), args.limit_ner // 3, args.seed)
        print(f"[ner] train={len(tr)} dev={len(dv)}", flush=True)
        metrics["ner"] = train_ner(tr, dv, args, tokenizer, device, out_dir / "ner")

    if args.task in ("all", "rel"):
        tr = maybe_limit(read_jsonl(data_dir / "rel_train.jsonl"), args.limit_rel, args.seed)
        dv = maybe_limit(read_jsonl(data_dir / "rel_dev.jsonl"), args.limit_rel // 3, args.seed)
        print(f"[rel] train={len(tr)} dev={len(dv)}", flush=True)
        metrics["rel"] = train_rel(tr, dv, args, tokenizer, device, out_dir / "rel")

    (out_dir / "label_maps.json").write_text(
        json.dumps({"entity_types": ENTITY_TYPES, "ner_labels": NER_LABELS,
                    "rel_labels": REL_LABELS}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    (out_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("[train] done:", json.dumps(metrics, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
