# -*- coding: utf-8 -*-
"""零关系句的 LLM 兜底（默认开启，可用开关 / 环境变量关闭）。

问题来源
--------
规则引擎是「实体 → 触发词 / 句式 → 关系」的确定性链路：新闻里的命名实体 +
动词触发词能稳定抽；但散文 / 抒情句常常没有任何可锚定实体（「偶尔停下来
喘口气也没关系……慢慢赶来」），或写成文言判断句（「吃饭为我生平最喜爱
之事」）。前者规则层面合理输出 0，后者由 copula / backfill 规则补齐；剩下
确实想要语义级结果的句子，用 LLM 补一次比继续堆规则划算。

做法
----
只在**规则 + 模型 + 歧义解读都没有产出任何关系**时调用（fallback 语义，
不覆盖已有高置信结果）：
1. 开关：单次请求 use_llm=true/false，或环境变量 IE_LLM_FALLBACK=0 关闭；默认开
   （有 DEEPSEEK_API_KEY 且规则 / 模型 / 候选解读全为 0 关系时自动调用）；
2. 密钥：环境变量 DEEPSEEK_API_KEY，或 backend/.env 里的同名项；
3. 输出约束在项目同一套 schema：8 类实体 + 28 类关系（谓词表外走 action +
   中文谓词标签），实体必须是原文逐字子串、由本地重新定位偏移；不合法
   实体 / 类型不匹配的关系直接丢弃；
4. 来源标记 source="llm" / rule_base="llm"，关系置信度与实体置信度都压到
   0.55–0.74 低置信区间；疑问句整句不调用；网络失败静默回退规则结果；
5. 结果按文本在进程内 LRU 缓存（128 条），重复抽取不再花钱。

注意：LLM 输出是概率性的、可能幻觉；它只在开关打开时生效，评测与默认
链路不受影响（`eval/run_eval.py`、`eval/general_eval.py` 均不启用）。
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.request
from collections import OrderedDict
from pathlib import Path

from .entity import Entity, canonical_name
from .lexicon import ENTITY_TYPES, RELATION_MAP, RELATION_RULES
from .relation import Triple

LLM_SOURCE = "llm"
LLM_CONF_MIN = 0.55
LLM_CONF_MAX = 0.74
LLM_CONF_DEFAULT = 0.64
_CACHE_MAX = 128
_CACHE: "OrderedDict[str, dict]" = OrderedDict()
_CACHE_LOCK = threading.Lock()
_QUESTION_TAILS = ("？", "?", "吗", "呢")


def _env_file_value(name: str) -> str:
    """从 backend/.env 读取一项（项目未依赖 python-dotenv，手工解析即可）。"""
    try:
        path = Path(__file__).resolve().parents[2] / ".env"
        if not path.exists():
            return ""
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == name:
                return value.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def _cfg(name: str, default: str = "") -> str:
    """读取 LLM 配置：进程环境变量优先，其次 backend/.env 同名项。"""
    return os.environ.get(name, "").strip() or _env_file_value(name) or default


def _api_key() -> str:
    return _cfg("DEEPSEEK_API_KEY")


def enabled(requested: bool | None = None) -> bool:
    """本次是否启用 LLM 兜底：显式参数优先，其次环境变量；必须有可用密钥。"""
    if requested is None:
        # 默认开启：只有显式设 IE_LLM_FALLBACK=0/false/no/off 才关闭
        raw = _cfg("IE_LLM_FALLBACK", "1").strip().lower()
        requested = raw not in ("0", "false", "no", "off")
    return bool(requested) and bool(_api_key())


def clear_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def _system_prompt() -> str:
    ent_lines = "；".join(
        f"{key}={ENTITY_TYPES[key]['label']}" for key in ENTITY_TYPES
    )
    rel_lines = "\n".join(
        f"- {r.key}({r.label})：head∈[{','.join(r.head_types)}]，tail∈[{','.join(r.tail_types)}]"
        for r in RELATION_RULES
    )
    return (
        "你是中文信息抽取器，只能输出一个 JSON 对象，不要任何解释、markdown 或代码块。\n"
        "任务：从用户文本中抽取实体与关系，按下面固定 schema 输出。\n\n"
        f"实体类型只用：{ent_lines}。\n"
        "普通名词、抽象概念、事件/动作的名词化（如 吃饭、节奏、清醒、耐心、稳定、"
        "光亮、风、窗沿、暖意）用 CONCEPT；只有作为 has_attr 属性尾时才用 ATTR；"
        "人物代词（我、你、他、她、我们、你们、他们、大家）可标 PERSON。\n\n"
        "关系 key 只能取下列之一，且头尾实体类型必须满足对应约束：\n"
        f"{rel_lines}\n"
        "若句子的谓词不在上面 28 个 key 里（如 保持、稳住、想要、掠过、赶来），"
        "key 用 action，并在 label 写原句谓词（2–6 字）；action 的 head/tail 也"
        "必须满足上面标注的类型。\n\n"
        "硬性规则：\n"
        "1. 实体 text 必须是原文里逐字出现的连续子串，不要改写、不要补全；"
        "不得编造原文没有的字。\n"
        "2. head/tail 是 entities 数组的下标（从 0 开始），必须指向已输出实体。\n"
        "3. 疑问句、否定句或纯抒情若没有明确的实体与谓词关系，可以少抽或返回"
        "空数组；不要硬凑、不要把形容词谓语当作关系、不要输出疑问 / 否定"
        "命题。\n"
        "4. 主语必须在原文中真实出现才输出关系：祈使句 / 无主语句（如「好好吃饭，"
        "稳住节奏，保持清醒和耐心」）不要凭空补主语，也不要跨分句把远处的人物"
        "套到这些动作上——这类分句只保留实体、不输出关系。\n"
        "5. confidence 取 0–1，对不确定结果给低分；宁缺毋滥。\n\n"
        "输出格式示例（仅示意结构，不是固定答案）：\n"
        '文本「你想要的稳定与光亮都在赶来」应输出 {"entities":[{"text":"你","type":"PERSON",'
        '"confidence":0.7},{"text":"稳定","type":"CONCEPT","confidence":0.7},'
        '{"text":"光亮","type":"CONCEPT","confidence":0.7}],'
        '"relations":[{"head":0,"tail":1,"key":"action","label":"想要","confidence":0.6},'
        '{"head":0,"tail":2,"key":"action","label":"想要","confidence":0.6}]}。'
    )


def _post_chat(system_prompt: str, user_text: str) -> dict:
    """调用 DeepSeek chat/completions，返回解析后的 JSON 对象。"""
    key = _api_key()
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY 未配置")
    base_url = _cfg("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = _cfg("DEEPSEEK_MODEL", "deepseek-chat")
    try:
        timeout = max(2.0, float(_cfg("IE_LLM_TIMEOUT", "12")))
    except ValueError:
        timeout = 12.0
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
        "temperature": 0.0,
        "max_tokens": 900,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001 - 失败时回退规则，不让接口 500
        raise RuntimeError(f"LLM 请求失败: {exc}") from exc
    try:
        return json.loads(content)
    except (TypeError, ValueError):
        match = re.search(r"\{.*\}", str(content), re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except ValueError:
                pass
        raise RuntimeError("LLM 返回不是合法 JSON")


def _predict(text: str) -> dict:
    with _CACHE_LOCK:
        if text in _CACHE:
            _CACHE.move_to_end(text)
            return _CACHE[text]
    raw = _post_chat(_system_prompt(), text)
    if not isinstance(raw, dict):
        raw = {}
    with _CACHE_LOCK:
        _CACHE[text] = raw
        _CACHE.move_to_end(text)
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)
    return raw


def _clamp(conf: object, default: float) -> float:
    try:
        value = float(conf)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        value = default
    if value <= 0:
        value = default
    return round(max(LLM_CONF_MIN, min(LLM_CONF_MAX, value)), 2)


def _all_questions(sentences) -> bool:
    texts = [s.text.strip() for s in sentences if s.text.strip()]
    if not texts:
        return False
    return all(t.rstrip("。！! ").endswith(_QUESTION_TAILS) for t in texts)


def _find_span(text: str, piece: str, used: list[tuple[int, int]]) -> tuple[int, int] | None:
    start = 0
    while True:
        pos = text.find(piece, start)
        if pos < 0:
            return None
        end = pos + len(piece)
        if not any(pos < e and s < end for s, e in used):
            return pos, end
        start = pos + 1


def _sentence_index(sentences, start: int, fallback: int = 0) -> int:
    for sent in sentences:
        if sent.start <= start < sent.end:
            return sent.index
    return sentences[fallback].index if sentences else 0


def _build(
    text: str,
    sentences,
    existing_entities: list[Entity],
    raw: dict,
) -> tuple[list[Entity], list[Triple]]:
    raw_entities = raw.get("entities")
    raw_relations = raw.get("relations")
    if not isinstance(raw_entities, list):
        raw_entities = []
    if not isinstance(raw_relations, list):
        raw_relations = []

    used: list[tuple[int, int]] = []
    mapped: list[Entity | None] = []
    new_entities: list[Entity] = []
    by_span = {(e.start, e.end): e for e in existing_entities}
    for item in raw_entities:
        if not isinstance(item, dict):
            mapped.append(None)
            continue
        piece = str(item.get("text") or "").strip()
        etype = str(item.get("type") or "").strip().upper()
        conf = _clamp(item.get("confidence"), 0.66)
        if not piece or len(piece) > 32 or etype not in ENTITY_TYPES or piece not in text:
            mapped.append(None)
            continue
        span = _find_span(text, piece, used)
        if span is None:
            mapped.append(None)
            continue
        start, end = span
        if (start, end) in by_span:
            ent = by_span[(start, end)]
            used.append(span)
            mapped.append(ent)
            continue
        if any(e.start < end and start < e.end for e in existing_entities):
            # 与已有实体部分交叠：不制造交叉跨度
            mapped.append(None)
            continue
        used.append(span)
        ent = Entity(
            start=start,
            end=end,
            text=piece,
            type=etype,
            score=round(conf * 100, 2),
            source=LLM_SOURCE,
            sentence_index=_sentence_index(sentences, start),
        )
        new_entities.append(ent)
        mapped.append(ent)

    def resolve(endpoint) -> Entity | None:
        if isinstance(endpoint, bool):
            return None
        if isinstance(endpoint, int):
            if 0 <= endpoint < len(mapped):
                return mapped[endpoint]
            return None
        if isinstance(endpoint, str):
            name = endpoint.strip()
            for ent in mapped:
                if ent is not None and ent.text == name:
                    return ent
        return None

    new_triples: list[Triple] = []
    seen: set[tuple[str, str, str]] = set()
    action_rule = RELATION_MAP.get("action")
    for item in raw_relations:
        if not isinstance(item, dict):
            continue
        head = resolve(item.get("head"))
        tail = resolve(item.get("tail"))
        if head is None or tail is None or head is tail:
            continue
        if head.start == tail.start and head.end == tail.end:
            continue
        key = str(item.get("key") or "").strip().lower()
        predicate = str(
            item.get("label") or item.get("predicate") or item.get("relation") or ""
        ).strip()
        if len(predicate) > 8:
            predicate = predicate[:8]
        use_key = ""
        label = ""
        rule = RELATION_MAP.get(key)
        if rule is not None and rule.accepts(head.type, tail.type):
            use_key = key
            label = predicate if key == "action" and predicate else ""
        elif (
            predicate
            and action_rule is not None
            and action_rule.accepts(head.type, tail.type)
        ):
            use_key, label = "action", predicate
        if not use_key:
            continue
        if use_key == "action" and label and label in (head.text, tail.text):
            # 把「吃饭」这类动宾碎片同时当谓词与宾语是自环噪声，丢弃
            continue
        sig = (head.text, use_key, tail.text)
        if sig in seen:
            continue
        seen.add(sig)
        conf = _clamp(item.get("confidence"), LLM_CONF_DEFAULT)
        sidx = head.sentence_index
        evidence = text
        for sent in sentences:
            if sent.start <= head.start < sent.end:
                evidence = sent.text.strip() or text
                sidx = sent.index
                break
        new_triples.append(
            Triple(
                head=head,
                tail=tail,
                key=use_key,
                confidence=conf,
                sentence_index=sidx,
                evidence=evidence,
                trigger=predicate if use_key == "action" else "",
                rule_base=LLM_SOURCE,
                score_parts={"base": conf, "distance_penalty": 0.0, "adjust": 0.0},
                relation_label=label,
            )
        )
    return new_entities, new_triples


def extract(
    text: str,
    sentences,
    existing_entities: list[Entity],
) -> tuple[list[Entity], list[Triple]]:
    """对规则零关系句调用 LLM 兜底；失败返回空（不影响调用方结果）。"""
    if not text.strip() or _all_questions(sentences):
        return [], []
    try:
        raw = _predict(text)
    except Exception:  # noqa: BLE001 - 外部依赖失败不应中断抽取
        return [], []
    try:
        return _build(text, sentences, existing_entities, raw)
    except Exception:  # noqa: BLE001 - 防御畸形模型输出
        return [], []


class _PlainSentence:
    """英文 sentences（dict）到 _build 所需属性对象的适配器。"""

    __slots__ = ("index", "start", "end", "text")

    def __init__(self, item: dict):
        self.index = int(item["index"])
        self.start = int(item["start"])
        self.end = int(item["end"])
        self.text = str(item["text"])


def extract_en(
    text: str,
    sentences: list[dict],
    entities: list[dict],
) -> tuple[list[dict], list[dict]]:
    """英文链路 LLM 兜底：与中文 extract 对称，但产出英文侧使用的 dict 形状。

    复用同一套 prompt / 缓存 / schema 校验：实体仍要求是原文逐字子串并逐字
    定位跨度，关系 key 仍受 19 类商业关系与类型约束限制。返回：
    - 新增实体 dict（来源 llm，置信 0.55–0.74）
    - 关系 dict：带 head/tail 的字符跨度，由 english.llm_fallback_apply 落回实体。
    """
    if not (text or "").strip():
        return [], []
    sent_objs = [_PlainSentence(s) for s in sentences]
    if _all_questions(sent_objs):
        return [], []
    try:
        raw = _predict(text)
    except Exception:  # noqa: BLE001 - 外部依赖失败不应中断抽取
        return [], []
    ent_objs = [
        Entity(
            start=int(e["start"]), end=int(e["end"]), text=str(e["text"]),
            type=str(e["type"]),
            score=round(float(e.get("confidence", 0.95)) * 100, 2),
            source=str(e.get("source") or "spacy_ner"),
            sentence_index=int(e.get("sentence_index", 0)),
        )
        for e in entities
    ]
    try:
        new_ents, new_triples = _build(text, sent_objs, ent_objs, raw)
    except Exception:  # noqa: BLE001 - 防御畸形模型输出
        return [], []

    ent_dicts: list[dict] = []
    for ent in new_ents:
        ent_dicts.append({
            "id": "",
            "text": ent.text,
            "canonical": canonical_name(ent.text, ent.type),
            "type": ent.type,
            "type_label": ENTITY_TYPES[ent.type]["label"],
            "color": ENTITY_TYPES[ent.type]["color"],
            "start": ent.start,
            "end": ent.end,
            "sentence_index": ent.sentence_index,
            "source": LLM_SOURCE,
            "confidence": round(min(0.99, ent.score / 100), 2),
        })
    rel_dicts: list[dict] = []
    for triple in new_triples:
        rel_dicts.append({
            "key": triple.key,
            "label": triple.relation_label or "",
            "head_start": triple.head.start,
            "head_end": triple.head.end,
            "tail_start": triple.tail.start,
            "tail_end": triple.tail.end,
            "confidence": triple.confidence,
            "trigger": triple.trigger or "",
            "evidence": triple.evidence,
            "sentence_index": triple.sentence_index,
        })
    return ent_dicts, rel_dicts
