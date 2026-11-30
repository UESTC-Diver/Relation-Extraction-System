# -*- coding: utf-8 -*-
"""消融实验：逐个关掉手写机制，在同一个金标准集上重跑，量化每项贡献。

    cd backend && python eval/ablation.py
    cd backend && python eval/ablation.py --json

设计约束
--------
1. **不改生产代码**。每项机制用 unittest.mock 在进程内临时替换实现，
   脚本退出后一切复原；`analyze()` 与 `evaluate()` 的源码保持原样。
2. **指标同源**。调用 `app.nlp.evaluation.evaluate()`，与 CLI / 界面评测台
   共用同一份 P/R/F1 算法，数字可以直接相减。
3. **可复现**。金标准固定为 32 篇 / 84 条，判定逻辑全部确定性，
   同一命令任何时候跑出同样的表。

ΔF1 = 关掉该机制后的 F1 − 基线 F1。负数越大，说明这项机制贡献越大。
"""

from __future__ import annotations

import argparse
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.nlp.evaluation import evaluate, load_gold  # noqa: E402

# --------------------------------------------------------------------------- #
# 各机制的"关闭态"替身。签名必须与被替换对象完全一致，否则调用处会 TypeError。
# --------------------------------------------------------------------------- #

def _no_pseudo(self, sent, ents, doc):
    """关掉指代消解：不生成任何伪实体，指代只能当普通文本。"""
    return []


def _no_chain(text, ts):
    """关掉主语链：任何分句都不触发主语继承。"""
    return False


def _fact_verdict(*args, **kwargs):
    """关掉断言极性：所有关系都当事实陈述，不降级、不排除。"""
    return {
        "assertion": "fact",
        "assertion_label": "事实陈述",
        "assertion_cue": "",
        "assertion_clause": "",
        "penalty": 1.0,
    }


# patch 目标 → 替换对象。staticmethod 必须显式包一层，否则实例调用会把
# self 当成第一个参数塞进去。
COREF = [("app.nlp.relation.RelationExtractor._resolve_pronouns", _no_pseudo)]
CHAIN = [("app.nlp.relation.RelationExtractor._chain_clause_start", staticmethod(_no_chain))]
FLEXIBLE = [("app.nlp.relation._COMPILED_FLEXIBLE", [])]
POLARITY = [("app.nlp.pipeline.judge_polarity", _fact_verdict)]

ABLATIONS = [
    ("baseline", "完整系统", []),
    ("no_coref", "关掉指代消解", COREF),
    ("no_chain", "关掉主语链继承", CHAIN),
    ("no_flexible", "关掉触发词容错", FLEXIBLE),
    ("no_polarity", "关掉断言极性", POLARITY),
    ("all_off", "四项全关", COREF + CHAIN + FLEXIBLE + POLARITY),
]


def run_all(cases: list[dict]) -> list[dict]:
    out = []
    for key, label, patches in ABLATIONS:
        with ExitStack() as stack:
            for target, replacement in patches:
                stack.enter_context(patch(target, replacement))
            report = evaluate(cases)
        out.append({
            "key": key,
            "label": label,
            "precision": report["precision"],
            "recall": report["recall"],
            "f1": report["f1"],
            "tp": report["tp"],
            "fp": report["fp"],
            "fn": report["fn"],
            "excluded_non_fact": report["excluded_non_fact"],
        })
    base_f1 = out[0]["f1"]
    for row in out:
        row["delta_f1"] = round(row["f1"] - base_f1, 3)
    return out


def print_table(rows: list[dict]) -> None:
    print()
    print("关系抽取消融实验 · 32 篇 / 84 条金标准（含负例）")
    print("=" * 88)
    print(f"{'配置':<20}{'P':>8}{'R':>8}{'F1':>8}{'ΔF1':>9}{'TP/FP/FN':>14}{'排除非事实':>12}")
    print("-" * 88)
    for row in rows:
        delta = "—" if row["key"] == "baseline" else f"{row['delta_f1']:+.3f}"
        counts = f"{row['tp']}/{row['fp']}/{row['fn']}"
        print(
            f"{row['label']:<20}{row['precision']:>8.3f}{row['recall']:>8.3f}"
            f"{row['f1']:>8.3f}{delta:>9}"
            f"{counts:>14}"
            f"{row['excluded_non_fact']:>12}"
        )
    print("-" * 88)
    print("ΔF1 为负表示该机制对效果有正向贡献；越负贡献越大。")
    print("「关掉断言极性」把负例抽出的关系也计入预测，FP 上升即为极性过滤的价值。")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="关系抽取机制消融实验")
    parser.add_argument("--json", action="store_true", help="输出 JSON 而不是表格")
    args = parser.parse_args()
    rows = run_all(load_gold())
    print(json.dumps(rows, ensure_ascii=False, indent=2)) if args.json else print_table(rows)


if __name__ == "__main__":
    main()
