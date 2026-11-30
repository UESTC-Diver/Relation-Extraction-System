# -*- coding: utf-8 -*-
"""评测历史与人工校正的查询层。

写路径统一走 db.connect()，让统计缓存失效、连接复用与事务语义
和数据层保持一致。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from . import db



def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def save_eval_run(report: dict) -> int:
    with db.connect() as conn:
        cur = conn.execute(
            """INSERT INTO eval_runs (created_at, cases, tp, fp, fn,
                                      precision, recall, f1, macro_f1,
                                      dataset, coverage, report_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                _now(), report.get("cases", 0), report.get("tp", 0),
                report.get("fp", 0), report.get("fn", 0),
                report.get("precision", 0), report.get("recall", 0),
                report.get("f1", 0), report.get("macro_f1", 0),
                str(report.get("dataset") or "builtin")[:60],
                round(float(report.get("coverage") or 1.0), 3),
                json.dumps(report, ensure_ascii=False),
            ),
        )
    return int(cur.lastrowid)


def _eval_row(row, full: bool = False) -> dict[str, Any]:
    data = {
        "id": row["id"], "created_at": row["created_at"], "cases": row["cases"],
        "tp": row["tp"], "fp": row["fp"], "fn": row["fn"],
        "precision": row["precision"], "recall": row["recall"],
        "f1": row["f1"], "macro_f1": row["macro_f1"],
        "dataset": row["dataset"], "coverage": row["coverage"],
    }
    if full:
        data["report"] = json.loads(row["report_json"] or "{}")
    return data


def list_eval_runs(limit: int = 30) -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM eval_runs ORDER BY id DESC LIMIT ?", (max(1, min(limit, 100)),)
        ).fetchall()
    return [_eval_row(r) for r in rows]


def get_eval_run(run_id: int) -> dict[str, Any] | None:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM eval_runs WHERE id = ?", (run_id,)).fetchone()
    return _eval_row(row, full=True) if row else None


# --------------------------------------------------------------------------- #
# 规则实验室：配置快照与回滚
# --------------------------------------------------------------------------- #

def replace_entities(
    record_id: int, entities: list[dict], corrections: list[dict]
) -> bool:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT entity_count FROM records WHERE id = ?", (record_id,)
        ).fetchone()
        if not row:
            return False
        previous = int(row["entity_count"] or 0)
        conn.execute(
            "UPDATE records SET entities_json = ?, entity_count = ? WHERE id = ?",
            (json.dumps(entities, ensure_ascii=False), len(entities), record_id),
        )
        db._bump_counters(conn, entities=len(entities) - previous)
        conn.executemany(
            """INSERT INTO entity_corrections
               (record_id, original, corrected, entity_type, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (record_id, str(c.get("original", ""))[:64],
                 str(c.get("corrected", ""))[:64],
                 str(c.get("type", ""))[:20], _now())
                for c in corrections
            ],
        )
    return True


def list_entity_corrections(record_id: int) -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT * FROM entity_corrections WHERE record_id = ? ORDER BY id DESC LIMIT 50",
            (record_id,),
        ).fetchall()
    return [dict(r) for r in rows]
