# -*- coding: utf-8 -*-
"""通用领域配置接口：平权领域包、用户词典与自定义关系类型。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..nlp.lexicon import domain_pack_catalog
from ..nlp.user_config import load_user_config, save_user_config

router = APIRouter(prefix="/api", tags=["通用领域配置"])


class UserConfigRequest(BaseModel):
    domain_packs: list[str] | None = Field(
        default=None, description="要挂载的领域包（平权可叠加），null 表示默认全部内置包"
    )
    custom_terms: list[dict] = Field(default_factory=list, description="用户自定义词")
    custom_triggers: dict[str, list[str]] = Field(
        default_factory=dict, description="已有关系类型的自定义触发词"
    )
    custom_relations: list[dict] = Field(
        default_factory=list, description="用户自定义关系类型"
    )
    domain_pack_data: dict = Field(
        default_factory=dict, description="用户注册的平权领域包"
    )


@router.get("/user-config", summary="读取当前通用领域配置")
def get_user_config() -> dict:
    return load_user_config()


@router.put("/user-config", summary="保存并使通用领域配置生效")
def put_user_config(payload: UserConfigRequest) -> dict:
    try:
        return save_user_config(payload.model_dump())
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.get("/domain-packs", summary="列出可用的平权领域包")
def get_domain_packs() -> dict:
    config = load_user_config()
    return {
        "active": config.get("domain_packs"),
        "packs": domain_pack_catalog(),
    }
