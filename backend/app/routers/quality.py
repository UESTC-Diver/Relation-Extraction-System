# -*- coding: utf-8 -*-
"""评测接口：界面化 P/R/F1 与实体级人工校正。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .. import db, store
from ..nlp.entity import canonical_name
from ..nlp.evaluation import evaluate, load_gold
from ..nlp.lexicon import ENTITY_TYPES

router = APIRouter(prefix="/api", tags=["质量"])


class EvalRequest(BaseModel):
    cases: list[dict] | None = Field(default=None, description="自定义金标准；留空用内置 eval/gold.json")
    save: bool = Field(default=True, description="是否留一条回归历史")


class EntityReplaceRequest(BaseModel):
    entities: list[dict] = Field(default_factory=list)
    corrections: list[dict] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# 评测台
# --------------------------------------------------------------------------- #

@router.get("/eval/gold", summary="内置金标准集（只读）")
def eval_gold() -> dict:
    try:
        cases = load_gold()
    except (OSError, ValueError) as err:
        raise HTTPException(status_code=500, detail=f"金标准集不可读：{err}")
    return {
        "cases": [
            {
                "id": c.get("id"), "title": c.get("title", ""),
                "text": c.get("text", ""),
                "relations": [
                    {"head": h, "relation": rel, "tail": t}
                    for h, rel, t in (c.get("relations") or [])
                ],
            }
            for c in cases
        ],
        "total": len(cases),
    }


@router.post("/eval", summary="跑一次 P/R/F1 评测并保存回归历史")
def run_eval(payload: EvalRequest) -> dict:
    try:
        cases = payload.cases if payload.cases is not None else load_gold()
    except (OSError, ValueError) as err:
        raise HTTPException(status_code=500, detail=f"金标准集不可读：{err}")
    if not cases:
        raise HTTPException(status_code=400, detail="评测用例为空")
    if len(cases) > 100:
        raise HTTPException(status_code=413, detail="单次评测最多 100 条用例")

    report = evaluate(cases)
    report["dataset"] = "builtin"
    report["coverage"] = 1.0
    run_id = store.save_eval_run(report) if payload.save else None
    return {"run_id": run_id, "report": report}


@router.get("/eval/runs", summary="评测历史（回归曲线）")
def eval_runs(limit: int = Query(default=30, ge=1, le=100)) -> dict:
    items = store.list_eval_runs(limit)
    return {"items": items, "total": len(items)}


@router.get("/eval/runs/{run_id}", summary="单次评测完整报告")
def eval_run_detail(run_id: int) -> dict:
    data = store.get_eval_run(run_id)
    if not data:
        raise HTTPException(status_code=404, detail="评测记录不存在")
    return data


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
