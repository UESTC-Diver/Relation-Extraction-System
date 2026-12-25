# -*- coding: utf-8 -*-
"""生成「负例/边界句」语料：先用规则引擎过滤掉能抽出关系的句子，再并入 corpus.jsonl。

用法：
    python training/gen_negatives.py --n 900
之后正常执行：
    python training/prelabel.py --prelabel --workers 14
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "training"))

import prelabel  # noqa: E402
from app.nlp.pipeline import analyze  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=900)
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    prelabel._load_env()
    client = prelabel._client()
    rows = prelabel.generate_neg(client, "deepseek-chat", args.n)
    print(f"[neg] 原始生成 {len(rows)} 条，开始规则过滤（只保留规则 0 关系的句子）…")
    kept, dropped = [], 0
    for sid, source, text in rows:
        if not (6 <= len(text) <= 36):
            dropped += 1
            continue
        res = analyze(text, language="zh")
        if res["relations"]:
            dropped += 1
            continue
        kept.append({"id": sid, "source": source, "text": text})
    print(f"[neg] 保留 {len(kept)} 条 / 丢弃 {dropped} 条（规则能抽出的不算负例）")
    prelabel.add_to_corpus(kept)


if __name__ == "__main__":
    main()
