# -*- coding: utf-8 -*-
"""通用日常句式测试集：逐条核对实体与关系是否抽全，统计通过率。

与 evaluation.py 的区别：
* evaluation.py 跑 gold.json，算 P/R/F1，是「评测集」；
* 本文件跑 general_cases.json，只判断每条用例的期望实体、期望关系是否命中，
  输出通过率与缺失明细，不进 F1 口径，不参与训练/调参以外的任何门槛。

用法：
    python eval/general_eval.py            # 打印逐条结果与通过率
    python eval/general_eval.py --json     # 输出 JSON，供 CI 或测试读取
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.nlp.entity import canonical_name  # noqa: E402
from app.nlp.pipeline import analyze  # noqa: E402
from app.nlp.evaluation import same_entity  # noqa: E402

CASES_PATH = Path(__file__).resolve().parent / "general_cases.json"


def load_cases(path: Path | None = None) -> list[dict]:
    data = json.loads((path or CASES_PATH).read_text(encoding="utf-8"))
    return data.get("cases", [])


def _entity_hit(expected_text: str, expected_type: str, entities: list[dict]) -> bool:
    for e in entities:
        if e.get("type") != expected_type:
            continue
        actual = e.get("text", "")
        if expected_type == "ORG":
            if canonical_name(actual, "ORG") == canonical_name(expected_text, "ORG"):
                return True
        if actual == expected_text or same_entity(actual, expected_text):
            return True
    return False


def _relation_hit(expected: list[str], relations: list[dict]) -> bool:
    head, rel, tail = expected
    for r in relations:
        if r.get("relation") != rel:
            continue
        ah = canonical_name(str(r.get("head", "")), "ORG")
        at = canonical_name(str(r.get("tail", "")), "ORG")
        eh = canonical_name(head, "ORG")
        et = canonical_name(tail, "ORG")
        if (ah == eh or same_entity(ah, eh)) and (at == et or same_entity(at, et)):
            return True
    return False


def check_case(case: dict, analyzer=None) -> dict:
    analyzer = analyzer or (lambda text: analyze(text, use_llm=False))
    result = analyzer(case["text"])
    entities = result.get("entities", [])
    relations = result.get("relations", [])
    missing_entities = [
        e for e in case.get("entities", [])
        if not _entity_hit(e[0], e[1], entities)
    ]
    missing_relations = [
        r for r in case.get("relations", [])
        if not _relation_hit(r, relations)
    ]
    # 负例 / 片段用例：不仅不能缺期望，还必须真的没有多余输出
    unexpected_relations = relations if case.get("expect_no_relations") else []
    unexpected_entities = entities if case.get("expect_empty") else []
    if case.get("expect_empty"):
        unexpected_relations = relations
    passed = (
        not missing_entities and not missing_relations
        and not unexpected_relations and not unexpected_entities
    )
    return {
        "id": case.get("id", ""),
        "category": case.get("category", "未分类"),
        "title": case.get("title", ""),
        "text": case["text"],
        "passed": passed,
        "missing_entities": missing_entities,
        "missing_relations": missing_relations,
        "unexpected_relations": [
            [r.get("head"), r.get("relation"), r.get("tail")] for r in unexpected_relations
        ],
        "unexpected_entities": [
            [e.get("text"), e.get("type")] for e in unexpected_entities
        ],
        "entities": [[e.get("text"), e.get("type")] for e in entities],
        "relations": [
            [r.get("head"), r.get("relation"), r.get("tail")] for r in relations
        ],
    }


def run(analyzer=None, path: Path | None = None) -> dict:
    analyzer = analyzer or (lambda text: analyze(text, use_llm=False))
    cases = load_cases(path)
    rows = [check_case(c, analyzer) for c in cases]
    passed = sum(1 for r in rows if r["passed"])
    total = len(rows)
    by_category: dict[str, dict] = {}
    for row in rows:
        bucket = by_category.setdefault(
            row["category"], {"total": 0, "passed": 0, "failed": 0}
        )
        bucket["total"] += 1
        if row["passed"]:
            bucket["passed"] += 1
        else:
            bucket["failed"] += 1
    for bucket in by_category.values():
        bucket["pass_rate"] = (
            round(bucket["passed"] / bucket["total"], 3) if bucket["total"] else 0.0
        )
    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed / total, 3) if total else 0.0,
        "by_category": by_category,
        "cases": rows,
    }


def format_report(report: dict) -> str:
    lines = [f"通用日常句式测试：{report['passed']}/{report['total']} 通过"
             f"（{report['pass_rate'] * 100:.1f}%）"]
    for name, bucket in report.get("by_category", {}).items():
        lines.append(
            f"  [{name}] {bucket['passed']}/{bucket['total']} 通过"
            f"（{bucket['pass_rate'] * 100:.1f}%）"
        )
    for row in report["cases"]:
        mark = "PASS" if row["passed"] else "FAIL"
        lines.append(f"[{mark}] {row['id']} {row['text']}")
        if not row["passed"]:
            if row["missing_entities"]:
                lines.append(f"       缺实体: {row['missing_entities']}")
            if row["missing_relations"]:
                lines.append(f"       缺关系: {row['missing_relations']}")
            if row["unexpected_relations"]:
                lines.append(f"       多余关系: {row['unexpected_relations']}")
            if row["unexpected_entities"]:
                lines.append(f"       多余实体: {row['unexpected_entities']}")
            lines.append(f"       实际实体: {row['entities']}")
            lines.append(f"       实际关系: {row['relations']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="通用日常句式测试集")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)
    report = run()
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
