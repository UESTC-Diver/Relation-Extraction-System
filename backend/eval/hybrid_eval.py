# -*- coding: utf-8 -*-
"""对比「纯规则」与「规则 + 微调模型」在评测集 / 通用矩阵上的表现。

用法：
    cd backend && python eval/hybrid_eval.py
    cd backend && python eval/hybrid_eval.py --modes rules fallback union

说明：
* rules    —— 不启用模型，即 3.11.0 的纯规则结果；
* fallback —— 只给规则没有任何关系的句子补模型关系；
* union    —— 所有句子都跑模型，仅补充规则没抽到的 (头, 关系, 尾)。
模型文件缺失时（backend/models/ie）自动跳过对应模式。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.nlp import model_extract  # noqa: E402
from app.nlp.evaluation import evaluate, load_gold  # noqa: E402
from app.nlp.pipeline import analyze  # noqa: E402
from eval.general_eval import check_case, load_cases  # noqa: E402


def make_analyzer(mode: str):
    if mode == "rules":
        return lambda text: analyze(text, use_llm=False)
    return lambda text: analyze(text, use_model=True, model_mode=mode, use_llm=False)


def run_general(mode: str) -> dict:
    analyzer = make_analyzer(mode)
    cases = load_cases()
    passed, failed = 0, []
    for c in cases:
        r = check_case(c, analyzer=analyzer)
        passed += int(r["passed"])
        if not r["passed"]:
            failed.append(c.get("id"))
    return {"passed": passed, "total": len(cases), "failed": failed}


def run_gold(mode: str) -> dict:
    analyzer = make_analyzer(mode)
    rep = evaluate(load_gold(), analyzer=analyzer)
    keys = ("precision", "recall", "f1", "macro_f1", "tp", "fp", "fn")
    return {k: (round(rep[k], 4) if isinstance(rep.get(k), float) else rep.get(k))
            for k in keys if k in rep}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", nargs="+", default=["rules", "fallback", "union"])
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    report: dict = {"model_available": model_extract.available(), "modes": {}}
    for mode in args.modes:
        if mode != "rules" and not report["model_available"]:
            report["modes"][mode] = {"skipped": "模型文件缺失或 transformers 不可用"}
            continue
        g = run_general(mode)
        gold = run_gold(mode)
        report["modes"][mode] = {"general": g, "gold": gold}
        print(f"[{mode}] 通用矩阵 {g['passed']}/{g['total']} | 金标准 {gold}")
        if g["failed"]:
            print(f"        未通过: {g['failed']}")

    base_failed = set(report["modes"].get("rules", {}).get("general", {}).get("failed") or [])
    for mode, data in report["modes"].items():
        g = data.get("general")
        if g:
            new_failed = [x for x in g["failed"] if x not in base_failed]
            fixed = [x for x in base_failed if x not in set(g["failed"])]
            print(f"  {mode}: 新失败 {new_failed} | 修复 {fixed}")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
