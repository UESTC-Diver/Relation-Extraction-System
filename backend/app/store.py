# -*- coding: utf-8 -*-
"""人工校正的查询层。

写路径统一走 db.connect()，让统计缓存失效、连接复用与事务语义
和数据层保持一致。评测历史表在 3.1.0 随界面评测台一并下线，
评测改用 CLI 输出，不写数据库。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from . import db


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


# --------------------------------------------------------------------------- #
# 人工校正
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
