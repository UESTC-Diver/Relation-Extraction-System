# -*- coding: utf-8 -*-
"""实体级人工校正接口。

3.1.0 起界面评测台与 /api/eval* 已下线：评测以 CLI（eval/run_eval.py）与
消融实验（eval/ablation.py）的形式保留，作为可复现的开发证据，不占产品界面。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import db, store
from ..nlp.entity import canonical_name
from ..nlp.lexicon import ENTITY_TYPES

router = APIRouter(prefix="/api", tags=["质量"])


class EntityReplaceRequest(BaseModel):
    entities: list[dict] = Field(default_factory=list)
    corrections: list[dict] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# 实体级校正
# --------------------------------------------------------------------------- #

@router.put("/records/{record_id}/entities", summary="校正实体边界、类型与归一写法")
def replace_entities(record_id: int, payload: EntityReplaceRequest) -> dict:
    record = db.get_record(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在")
    clean: list[dict[str, Any]] = []
    for i, raw in enumerate(payload.entities):
        if not isinstance(raw, dict):
            raise HTTPException(status_code=400, detail=f"第 {i + 1} 个实体格式错误")
        text = str(raw.get("text") or "").strip()[:64]
        typ = str(raw.get("type") or "").strip()[:20]
        if not text:
            raise HTTPException(status_code=400, detail=f"第 {i + 1} 个实体名称为空")
        if typ not in ENTITY_TYPES:
            raise HTTPException(status_code=400, detail=f"第 {i + 1} 个实体类型未知：{typ}")
        canonical = str(raw.get("canonical") or canonical_name(text, typ)).strip()[:64]
        clean.append({**raw, "text": text, "type": typ, "canonical": canonical})

    corrections = [
        {
            "original": str(c.get("original", ""))[:64],
            "corrected": str(c.get("corrected", ""))[:64],
            "type": str(c.get("type", ""))[:20],
        }
        for c in payload.corrections
        if isinstance(c, dict)
    ]
    store.replace_entities(record_id, clean, corrections)
    return db.get_record(record_id)
