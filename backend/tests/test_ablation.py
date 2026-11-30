# -*- coding: utf-8 -*-
"""2.8.0 消融实验：守住的不是一个数字，而是「机制确实有用」这件事。

如果某次改动让关掉机制反而 F1 上升，说明该机制已经退化成装饰——
这时测试应当失败，逼着人去查是机制写错了还是金标准过时了。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ABLATION_PATH = BACKEND / "eval" / "ablation.py"


def _load_ablation():
    spec = importlib.util.spec_from_file_location("ablation", ABLATION_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["ablation"] = module
    spec.loader.exec_module(module)
    return module


def test_ablation_script_runs_and_restores_state():
    """脚本跑完后生产模块必须完全复原，不能把 patch 泄漏给别的用例。"""
    from app.nlp import pipeline, relation

    original_flexible = relation._COMPILED_FLEXIBLE
    original_judge = pipeline.judge_polarity

    ablation = _load_ablation()
    rows = ablation.run_all(ablation.load_gold())

    assert [r["key"] for r in rows] == [
        "baseline", "no_coref", "no_chain", "no_flexible", "no_polarity", "all_off",
    ]
    assert relation._COMPILED_FLEXIBLE is original_flexible
    assert pipeline.judge_polarity is original_judge


def test_baseline_matches_published_metric():
    """消融表里的基线必须与评测报告一致，防止两份文档各自漂移。"""
    ablation = _load_ablation()
    baseline = ablation.run_all(ablation.load_gold())[0]
    assert baseline["f1"] == 0.893
    assert (baseline["tp"], baseline["fp"], baseline["fn"]) == (71, 4, 13)


def test_each_mechanism_contributes():
    """四项机制逐项关掉后 F1 都应当下降；全关跌幅最大。"""
    ablation = _load_ablation()
    rows = {r["key"]: r for r in ablation.run_all(ablation.load_gold())}
    base = rows["baseline"]["f1"]
    for key in ("no_coref", "no_chain", "no_flexible", "no_polarity"):
        assert rows[key]["f1"] < base, f"{key} 关掉后没有变差：机制可能已退化"
    assert rows["all_off"]["f1"] == min(r["f1"] for r in rows.values())


def test_polarity_filters_spurious_negations():
    """关掉极性后 FP 应上升——这正是负例不该被当成事实抽出的证据。"""
    ablation = _load_ablation()
    rows = {r["key"]: r for r in ablation.run_all(ablation.load_gold())}
    assert rows["no_polarity"]["fp"] > rows["baseline"]["fp"]
    assert rows["no_polarity"]["excluded_non_fact"] == 0
