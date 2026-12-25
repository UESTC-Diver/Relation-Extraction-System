# -*- coding: utf-8 -*-
"""通用领域的用户词典、领域包与自定义关系配置持久化。

设计约定：
* 引擎层（pipeline.analyze）不自动读取磁盘，评测与内部调用保持确定性；
  只有 API 层显式加载并传入配置，用户配置才生效。
* 所有领域包平权，不设"主域"或"冻结层"；准入只限制词形与实体类型，
  禁止单字与停用词，避免破坏 jieba 分词与触发词判定。
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from .lexicon import ENTITY_TYPES

CONFIG_PATH = Path(__file__).resolve().parents[1] / "data" / "user_config.json"
_LOCK = threading.Lock()
_KEY_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{1,31}$")
EMPTY_CONFIG: dict[str, Any] = {
    "domain_packs": None,          # None = 默认全部内置包
    "custom_terms": [],            # [{"text": ..., "type": ...}]
    "custom_triggers": {},         # {关系 key: [触发词...]}
    "custom_relations": [],        # [{key, label, head_types, tail_types, triggers}]
    "domain_pack_data": {},        # {包名: {"ORG": [...], ...}}，用户注册的平权包
}


def _validate_terms(terms: Any) -> list[dict]:
    if not isinstance(terms, list):
        raise ValueError("custom_terms 必须是数组")
    out: list[dict] = []
    for item in terms:
        if not isinstance(item, dict):
            raise ValueError("custom_terms 的每项必须是对象")
        word = str(item.get("text", "")).strip()
        etype = str(item.get("type", "")).strip().upper()
        if not (2 <= len(word) <= 32):
            raise ValueError(f"自定义词「{word}」长度须为 2–32 字")
        if etype not in ENTITY_TYPES:
            raise ValueError(f"自定义词「{word}」的实体类型无效：{etype}")
        out.append({"text": word, "type": etype})
    return out


def _validate_relations(relations: Any) -> list[dict]:
    if not isinstance(relations, list):
        raise ValueError("custom_relations 必须是数组")
    out: list[dict] = []
    for item in relations:
        if not isinstance(item, dict):
            raise ValueError("custom_relations 的每项必须是对象")
        key = str(item.get("key", "")).strip()
        label = str(item.get("label", "")).strip()
        heads = [str(t).strip().upper() for t in (item.get("head_types") or [])]
        tails = [str(t).strip().upper() for t in (item.get("tail_types") or [])]
        triggers = [str(t).strip() for t in (item.get("triggers") or []) if str(t).strip()]
        if not _KEY_RE.fullmatch(key):
            raise ValueError(f"关系 key「{key}」须以字母开头，仅含字母数字下划线（2–32 位）")
        if not (1 <= len(label) <= 16):
            raise ValueError(f"关系「{key}」的标签长度须为 1–16 字")
        if not heads or not tails or any(t not in ENTITY_TYPES for t in heads + tails):
            raise ValueError(f"关系「{key}」的头尾实体类型无效")
        if not triggers or any(len(t) < 2 or len(t) > 16 for t in triggers):
            raise ValueError(f"关系「{key}」的触发词须为 2–16 字")
        out.append({
            "key": key, "label": label, "head_types": heads, "tail_types": tails,
            "triggers": list(dict.fromkeys(triggers)),
            "description": str(item.get("description") or "用户自定义关系类型")[:120],
            "symmetric": bool(item.get("symmetric", False)),
        })
    return out


def validate_config(raw: dict | None) -> dict:
    """校验并归一化用户配置，非法输入直接抛 ValueError。"""
    raw = raw or {}
    if not isinstance(raw, dict):
        raise ValueError("配置必须是对象")
    packs = raw.get("domain_packs")
    if packs is not None:
        if not isinstance(packs, list) or not all(isinstance(p, str) and p.strip() for p in packs):
            raise ValueError("domain_packs 必须是包名字符串数组")
        packs = list(dict.fromkeys(p.strip() for p in packs))
    triggers = raw.get("custom_triggers") or {}
    if not isinstance(triggers, dict):
        raise ValueError("custom_triggers 必须是对象")
    clean_triggers = {
        str(k).strip(): [str(t).strip() for t in v if str(t).strip() and len(str(t).strip()) >= 2]
        for k, v in triggers.items() if isinstance(v, list)
    }
    pack_data = raw.get("domain_pack_data") or {}
    if not isinstance(pack_data, dict):
        raise ValueError("domain_pack_data 必须是对象")
    return {
        "domain_packs": packs,
        "custom_terms": _validate_terms(raw.get("custom_terms") or []),
        "custom_triggers": clean_triggers,
        "custom_relations": _validate_relations(raw.get("custom_relations") or []),
        "domain_pack_data": pack_data,
    }


def load_user_config() -> dict:
    """读取持久化配置；文件不存在或损坏时返回空配置，不影响主链路。"""
    with _LOCK:
        if not CONFIG_PATH.exists():
            return dict(EMPTY_CONFIG)
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return dict(EMPTY_CONFIG)
    try:
        return validate_config(data)
    except ValueError:
        return dict(EMPTY_CONFIG)


def save_user_config(raw: dict) -> dict:
    """校验、持久化并立即生效；返回归一后的配置。"""
    config = validate_config(raw)
    with _LOCK:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(CONFIG_PATH)
    return config


def config_to_kwargs(config: dict | None) -> dict[str, Any]:
    """把持久化配置映射为 pipeline.analyze 的显式参数（引擎不读磁盘）。"""
    config = config or {}
    return {
        "domain_packs": config.get("domain_packs"),
        "domain_pack_data": config.get("domain_pack_data") or {},
        "custom_terms": config.get("custom_terms") or [],
        "custom_triggers": config.get("custom_triggers") or {},
        "custom_relations": config.get("custom_relations") or [],
    }
