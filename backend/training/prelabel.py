# -*- coding: utf-8 -*-
"""训练数据构造第一步：DeepSeek 预标注 + 结构化校验（B2 路线）。

用法（在 backend 目录下执行）：
    python training/prelabel.py --corpus-only              # 只合并种子语料（不需要 key）
    python training/prelabel.py --generate 250 --prelabel   # 生成新领域句 + 预标全部
    python training/prelabel.py --prelabel --limit 20       # 试标 20 条看格式
    python training/prelabel.py --prelabel                  # 断点续跑，补齐未标条目

密钥：在 backend/.env 写 DEEPSEEK_API_KEY=sk-...（该文件已被 .gitignore 忽略）。
    也可以直接设置系统环境变量 DEEPSEEK_API_KEY。

输出：
    training/corpus.jsonl   待标注语料（id / source / text）
    training/labels.jsonl   预标注 + 校验通过的样本（实体带 start/end，关系带实体下标）
    training/rejects.jsonl  两次校验仍不通过的样本与原因（下次重跑会重试）

校验规则（生成式输出最容易在这里出问题，程序强制拦截）：
    1. 实体 text 必须在原文中逐字出现，自动回算 start/end 字符偏移；
    2. 实体 type 必须属于 ENTITY_TYPES 的 8 个键；
    3. 关系 head / tail 必须在 entities 里；不在目录的关系键降级为 action（保留原 label）；
    4. 实体重叠按「长优先」保留；重复实体 / 重复关系去重。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]  # backend/
TRAIN_DIR = BASE / "training"
CORPUS_PATH = TRAIN_DIR / "corpus.jsonl"
LABELS_PATH = TRAIN_DIR / "labels.jsonl"
REJECTS_PATH = TRAIN_DIR / "rejects.jsonl"
FAILURES_PATH = TRAIN_DIR / "failures.txt"

sys.path.insert(0, str(BASE))
from app.nlp.lexicon import ENTITY_TYPES, ENTITY_TYPE_ORDER, RELATION_RULES  # noqa: E402

ENTITY_KEYS = set(ENTITY_TYPES)
RELATION_MAP = {r.key: r for r in RELATION_RULES}


# ---------------------------------------------------------------- 环境 / 客户端

def _load_env() -> None:
    try:
        from dotenv import load_dotenv
    except Exception:  # noqa: BLE001
        return
    for p in (BASE / ".env", BASE.parent / ".env"):
        if p.exists():
            load_dotenv(p, override=False)


def _client():
    from openai import OpenAI

    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise SystemExit(
            "未找到 DEEPSEEK_API_KEY：请在 backend/.env 写入 "
            "DEEPSEEK_API_KEY=sk-... 后重试（该文件不会被提交）"
        )
    base_url = (
        os.environ.get("DEEPSEEK_BASE_URL", "").strip() or "https://api.deepseek.com"
    )
    return OpenAI(api_key=key, base_url=base_url, timeout=90.0, max_retries=1)


def call_json(
    client, model: str, system: str, user: str,
    temperature: float = 0.0, max_tokens: int = 1200, tries: int = 3,
) -> dict:
    last: Exception | None = None
    for i in range(tries):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            content = resp.choices[0].message.content or "{}"
            return json.loads(content)
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"DeepSeek 调用失败: {last}")


# ---------------------------------------------------------------- 语料构造

def _add(rows: list[dict], seen: set[str], sid: str, source: str, text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) < 4 or t in seen:
        return False
    seen.add(t)
    rows.append({"id": sid, "source": source, "text": t})
    return True


def _read_base(include_eval: bool = False) -> list[tuple[str, str, str]]:
    """默认只收 failures（真实失败句）；gold / 通用矩阵是评测集，绝不进训练语料。"""
    out: list[tuple[str, str, str]] = []
    if include_eval:
        gold = json.loads((BASE / "eval" / "gold.json").read_text(encoding="utf-8"))
        for c in gold.get("cases", []):
            out.append((f"gold-{c.get('id', '')}", "gold", c.get("text", "")))
        gen = json.loads((BASE / "eval" / "general_cases.json").read_text(encoding="utf-8"))
        for c in gen.get("cases", []):
            out.append((f"gen-{c.get('id', '')}", "general", c.get("text", "")))
    if FAILURES_PATH.exists():
        for i, line in enumerate(
            FAILURES_PATH.read_text(encoding="utf-8").splitlines(), 1
        ):
            out.append((f"fail-{i:02d}", "failure", line))
    return out


GEN_SYSTEM = "你是中文语料构造助手，只输出 JSON。"

GEN_USER_TMPL = """请生成 {n} 条用于关系抽取训练的中文短句，要求：
1. 每条 8–30 个字，场景自然，互相不重复；
2. 覆盖不同领域：游戏/电竞、体育、影视音乐、校园、职场、社交生活、医疗、科技互联网、公司商业、地理旅行、家庭亲属、阅读创作、餐饮、赛事活动；
3. 每条包含 2–4 个明确可命名的实体（人物/机构/地点/时间/金额/产品/概念/属性），以及 1–2 个清晰关系（收购、投资、控股、任职于、总部位于、创立、成立于、毕业于、出生于、合作、竞争、供应、签署协议、起诉、发布、隶属于、喜欢、住在、创作、亲属、社交、就读、动作、是/属于、属性、参加赛事等）；
4. 不要否定句、疑问句、比喻句、口号，也不要只有单个名词的片段；
5. 人名可用常见中文名或角色名，机构/产品/赛事可以是真实或虚构名称。
只输出 JSON：{{"sentences": ["句子1", "句子2", ...]}}"""

KEY_USER_TMPL = """请生成 {n} 条中文短句，用于训练「{label}」关系（key={key}）的抽取。

关系约束：
- 头实体类型：{head_types}；尾实体类型：{tail_types}
- 语义：{desc}
- 触发词可以变化，例如：{triggers}
- 领域提示：{domain}

要求：
1. 每条 8–30 个字，自然、像真实语料，句子之间不重复；
2. 每条包含 2–4 个可明确命名的实体（人物/机构/地点/时间/金额/产品/概念/属性），其中至少有一对在句中明确表达「{label}」关系；
3. 如句中还有其他明确关系可以一并表达，但不要臆造；
4. 不要否定句、疑问句、比喻句、口号，也不要只有名词的片段；
5. 专名可以真实也可以虚构；不要输出序号或解释。
只输出 JSON：{{"sentences": ["句子1", "句子2", ...]}}"""

EXTRA_USER_TMPL = """请生成 {n} 条中文短句，主题：{theme}。
要求：
1. 每条 8–30 字，自然、不重复；
2. 包含 2–4 个可明确命名的实体（人物/机构/地点/时间/金额/产品/概念/属性）和 1–2 个明确关系或属性；
3. 优先使用日常句式：如「Y主播X」「X在Z赛中表现出色」「X参加Y比赛」「X是Y的…」「X喜欢Y」「X很…」「X创作了Y」；
4. 不要否定句、疑问句、比喻句、口号、纯名词片段；专名可真实也可虚构。
只输出 JSON：{{"sentences": ["句子1", "句子2", ...]}}"""

_DOMAIN_HINTS = [
    "游戏/电竞/直播", "体育/赛事", "影视/音乐", "校园/学习", "公司与商业/职场",
    "社交/家庭生活", "科技/互联网/产品", "地理/旅行", "饮食/日常", "动漫/文学",
]
_EXTRA_THEMES = [
    ("esports", "游戏/电竞/直播：主播、选手、战队、游戏、赛事、平台"),
    ("sports", "体育赛事：运动员、教练、俱乐部、比赛、奖项、城市"),
    ("anime", "动漫/卡通：角色、作品、作者、喜欢的事物、性格属性"),
    ("food", "饮食/日常生活：人物、食物、口味偏好、属性、地点"),
    ("business", "公司/商业/科技：企业、人物、产品、投资、合作、收购、发布"),
    ("campus", "校园/学习：学生、老师、学校、专业、社团、朋友"),
]
_HINT_TRIGGERS = {
    "action": "参加、夺冠、击败、举办、效力于、出演、在…中表现出色、获得…冠军、担任…",
    "social": "是…的朋友、是…的同学、是…的同事、是…的老师、和…合作、认识",
    "study": "就读于、在…读书、在…上学、读…专业",
    "is_a": "是、是一名、属于、是一种",
    "has_attr": "很、非常、特别、真、又…又…、是…的",
}

NEG_USER_TMPL = """请生成 {n} 条中文短句，用于训练关系抽取的「负例/边界句」识别：
句子包含 2–4 个可命名的实体（人物/机构/地点/时间/金额/产品/概念/属性），但**不表达任何肯定、可抽取的实体关系**。
本批次类型：{kind}（{hint}）

要求：
1. 每条 6–30 字，自然、不重复；
2. 不要表达任何肯定成立的关系（收购、投资、任职、总部、创立、毕业、合作、发布、喜欢、亲属、社交、就读、属于、是…）；本批次类型要求的否定 / 疑问 / 程度 / 假设表达可以出现；
3. 不要用双重否定，也不要用「否定一个事实却暗示另一个肯定关系」的句子；
4. 形容词、动词短语要自然，主体尽量是具体的人 / 物 / 机构 / 地点名称；
5. 只输出 JSON：{{"sentences": ["句子1", "句子2", ...]}}"""

NEG_KINDS = [
    ("negation", "否定句：句子用「不 / 没 / 未 / 别」否定一个动作或性质，例如某人不去某地、某物不具某性质"),
    ("neg_attr", "性质否定句：用「不 / 不太 / 并不 / 不算 / 没有」否定一个形容词性质，句中有主体（人/物/机构/地点）和单独的形容词，如「某人不太细心」「某设备并不稳定」"),
    ("question", "疑问句：句子只提问、不陈述事实，以「吗 / 呢 / 哪儿 / 什么时候」等发问"),
    ("question_attr", "性质疑问句：询问主体是否具有某性质或程度，如「……很……吗」「……是否……」「……有多……」，句中有主体和形容词"),
    ("fragment", "不完整片段 / 称呼 / 名词短语 / 口号：没有谓语，只并列几个词或短称呼"),
    ("intransitive", "主语 + 不及物动词 / 方位句 / 时间句：只说某人在某时做某事、某物在某处，不涉及本目录关系"),
    ("degree", "主谓 + 程度补语 / 比较 / 状态变化：用「得」「比」「越来越」等描述程度或变化，不涉及对象关系"),
    ("degree_comp", "程度补语句：用「……得……」「……比……」「越来越……」描述动作或性质的程度，形容词跟在「得 / 比」后面，如「某人跑得很快」「某物比…更…」"),
    ("neg_action", "动作否定句：用「不 / 没 / 没有 / 从未 / 并非 / 未必」否定某动作或经历，句中有人物/机构/地点/物品等实体，但动作未发生"),
    ("conditional", "条件 / 假设 / 纯日常：用「如果 / 假如 / 只要」引出假设，或只有天气、时间等无对象关系的日常陈述"),
]


def generate_neg(client, model: str, total: int, per_batch: int = 40) -> list[tuple[str, str, str]]:
    """生成无关系负例/边界句；返回 [(id, source, text)]。"""
    jobs = []
    per_kind = max(1, total // len(NEG_KINDS))
    for ci, (kind, hint) in enumerate(NEG_KINDS):
        batches = (per_kind + per_batch - 1) // per_batch
        for bi in range(batches):
            n = min(per_batch, per_kind - bi * per_batch)
            jobs.append((ci, kind, hint, bi, n))
    out: list[tuple[str, str, str]] = []
    lock = threading.Lock()

    def work(job):
        ci, kind, hint, bi, n = job
        user = NEG_USER_TMPL.format(n=n, kind=kind, hint=hint)
        data = call_json(client, model, GEN_SYSTEM, user, temperature=0.9, max_tokens=2200)
        return ci, bi, _clean_sents(data)

    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for fut in as_completed(futs):
            try:
                ci, bi, sents = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] 负例生成批次失败: {exc}", file=sys.stderr)
                continue
            with lock:
                for i, txt in enumerate(sents):
                    out.append((f"neg-{ci:02d}-{bi:02d}-{i:02d}", "neg", txt))
    return out


def _clean_sents(data: dict) -> list[str]:
    out: list[str] = []
    for s in data.get("sentences") or []:
        if isinstance(s, str):
            s = s.strip()
            if 6 <= len(s) <= 40:
                out.append(s)
    return out


def generate_keyed(client, model: str, per_key: int, per_batch: int = 40) -> list[tuple[str, str, str]]:
    """按 28 个关系 key 定向生成句子；返回 [(id, source, text)]。"""
    jobs = []
    for ki, r in enumerate(RELATION_RULES):
        batches = (per_key + per_batch - 1) // per_batch
        for bi in range(batches):
            n = min(per_batch, per_key - bi * per_batch)
            jobs.append((ki, r, bi, n))
    out: list[tuple[str, str, str]] = []
    lock = threading.Lock()

    def work(job):
        ki, r, bi, n = job
        dom = _DOMAIN_HINTS[(ki + bi) % len(_DOMAIN_HINTS)]
        hints = _HINT_TRIGGERS.get(r.key) or "、".join((r.triggers or [])[:6]) or r.label
        user = KEY_USER_TMPL.format(
            n=n, label=r.label, key=r.key,
            head_types="/".join(r.head_types), tail_types="/".join(r.tail_types),
            desc=" ".join((r.description or "").split())[:90],
            triggers=hints, domain=dom,
        )
        data = call_json(client, model, GEN_SYSTEM, user, temperature=0.9, max_tokens=2400)
        return ki, bi, _clean_sents(data)

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for fut in as_completed(futs):
            try:
                ki, bi, sents = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] 定向生成批次失败: {exc}", file=sys.stderr)
                continue
            with lock:
                for i, s in enumerate(sents):
                    out.append((f"key-{ki:02d}-{bi:02d}-{i:02d}", "keyed", s))
    return out


def generate_extra(client, model: str, total: int, per_batch: int = 40) -> list[tuple[str, str, str]]:
    """按主题生成补充句；返回 [(id, source, text)]。"""
    jobs = []
    per_theme = max(1, total // len(_EXTRA_THEMES))
    for ti, (tag, theme) in enumerate(_EXTRA_THEMES):
        batches = (per_theme + per_batch - 1) // per_batch
        for bi in range(batches):
            n = min(per_batch, per_theme - bi * per_batch)
            jobs.append((ti, tag, theme, bi, n))
    out: list[tuple[str, str, str]] = []
    lock = threading.Lock()

    def work(job):
        ti, tag, theme, bi, n = job
        user = EXTRA_USER_TMPL.format(n=n, theme=theme)
        data = call_json(client, model, GEN_SYSTEM, user, temperature=0.9, max_tokens=2400)
        return ti, tag, bi, _clean_sents(data)

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for fut in as_completed(futs):
            try:
                ti, tag, bi, sents = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] 主题生成批次失败: {exc}", file=sys.stderr)
                continue
            with lock:
                for i, s in enumerate(sents):
                    out.append((f"extra-{ti:02d}-{bi:02d}-{i:02d}", "topic", s))
    return out


def add_to_corpus(new_rows: list[dict]) -> int:
    """把新句子按文本去重后并入 corpus.jsonl；返回实际新增条数。"""
    rows: list[dict] = []
    seen: set[str] = set()
    if CORPUS_PATH.exists():
        for line in CORPUS_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            _add(rows, seen, row.get("id", ""), row.get("source", ""), row.get("text", ""))
    added = 0
    for r in new_rows:
        if _add(rows, seen, r.get("id", ""), r.get("source", ""), r.get("text", "")):
            added += 1
    with CORPUS_PATH.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"[gen] 新增 {added} 条（候选 {len(new_rows)}），corpus 共 {len(rows)} 条 -> {CORPUS_PATH}")
    return added


def generate_sentences(client, model: str, need: int, per_batch: int = 50) -> list[str]:
    batches = (need + per_batch - 1) // per_batch
    out: list[str] = []
    lock = threading.Lock()

    def work(i: int) -> None:
        n = min(per_batch, need - i * per_batch)
        user = GEN_USER_TMPL.format(n=n)
        data = call_json(
            client, model, GEN_SYSTEM, user, temperature=0.9, max_tokens=2400
        )
        sents = data.get("sentences") or []
        clean = []
        for s in sents:
            if not isinstance(s, str):
                continue
            s = s.strip()
            if 6 <= len(s) <= 40:
                clean.append(s)
        with lock:
            out.extend(clean)

    with ThreadPoolExecutor(max_workers=min(3, max(1, batches))) as ex:
        futures = [ex.submit(work, i) for i in range(batches)]
        for f in as_completed(futures):
            exc = f.exception()
            if exc:
                print(f"[warn] 生成批次失败: {exc}", file=sys.stderr)
    return out


def build_corpus(client, model: str, gen_n: int, include_eval: bool = False) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    if CORPUS_PATH.exists():
        for line in CORPUS_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            _add(rows, seen, row.get("id", ""), row.get("source", ""), row.get("text", ""))
    for sid, source, text in _read_base(include_eval):
        _add(rows, seen, sid, source, text)

    have_gen = sum(1 for r in rows if r["source"] == "generated")
    need = max(0, gen_n - have_gen)
    if need > 0:
        if client is None:
            raise SystemExit("需要 DeepSeek 客户端才能生成新句子")
        print(f"[gen] 请求生成 {need} 条新领域句子…")
        new_sents = generate_sentences(client, model, need)
        counter = have_gen
        added = 0
        for s in new_sents:
            counter += 1
            if _add(rows, seen, f"llm-{counter:03d}", "generated", s):
                added += 1
        print(f"[gen] 实际新增 {added} 条（去重后）")

    with CORPUS_PATH.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"[corpus] 共 {len(rows)} 条 -> {CORPUS_PATH}")
    return rows


# ---------------------------------------------------------------- 预标注与校验

LABEL_SYSTEM = "你是中文信息抽取标注员，只输出 JSON。"

LABEL_USER_TMPL = """请对下面这句中文做实体与关系标注。

句子：{text}

实体类型（type 只能取这些英文键，取最贴近的一个）：
{types}

关系目录（key 只能取这些键；若句中的关系不在目录里，用 action 并在 label 写关系词）：
{rels}

输出 JSON：
{{"entities": [{{"text": "原文连续片段", "type": "PERSON"}}],
 "relations": [{{"head": "实体文本", "tail": "实体文本", "key": "acquire", "label": "收购"}}]}}

要求：
1. text 必须逐字照抄原句中的连续片段，不要改写、不要加修饰词；
2. 只标句中明确表达的关系，不要臆造省略或猜测的关系；
3. 没有实体给 []，没有关系给 []；
4. relations 里的 head / tail 必须在 entities 的 text 里能精确找到；
5. 不要输出任何解释，只输出 JSON。"""


def _type_catalog() -> str:
    return "，".join(f"{k}={ENTITY_TYPES[k]['label']}" for k in ENTITY_TYPE_ORDER)


def _rel_catalog() -> str:
    parts = []
    for r in RELATION_RULES:
        head = "/".join(r.head_types)
        tail = "/".join(r.tail_types)
        desc = " ".join((r.description or "").split())[:36]
        parts.append(f"{r.key}（{r.label}；{head}→{tail}）：{desc}")
    return "\n".join(parts)


def _find_span(text: str, frag: str, used: list[tuple[int, int]]):
    start = 0
    while True:
        i = text.find(frag, start)
        if i < 0:
            return None
        j = i + len(frag)
        if all(j <= a or i >= b for a, b in used):
            return i, j
        start = i + 1


def validate_sample(text: str, raw: dict) -> tuple[dict, list[str]]:
    """把模型输出转成严格样本：回算偏移、类型校验、去重叠、关系落位。"""
    problems: list[str] = []
    ents: list[dict] = []
    used: list[tuple[int, int]] = []
    seen_span: set[tuple[int, int, str]] = set()

    for e in raw.get("entities") or []:
        if not isinstance(e, dict):
            continue
        frag = str(e.get("text") or "").strip()
        typ = str(e.get("type") or "").strip().upper()
        if not frag:
            continue
        if typ not in ENTITY_KEYS:
            problems.append(f"未知实体类型 {typ!r}: {frag}")
            continue
        span = _find_span(text, frag, used)
        if span is None:
            problems.append(f"实体未在原文出现: {frag!r}")
            continue
        s, en = span
        if (s, en, typ) in seen_span:
            continue
        seen_span.add((s, en, typ))
        used.append((s, en))
        ents.append({"text": frag, "type": typ, "start": s, "end": en})

    # 跨度重叠：长优先保留（与生产 _resolve_overlaps 同向）
    ents.sort(key=lambda x: (-(x["end"] - x["start"]), x["start"]))
    keep: list[dict] = []
    for e in ents:
        if any(e["start"] < k["end"] and k["start"] < e["end"] for k in keep):
            continue
        keep.append(e)
    keep.sort(key=lambda x: x["start"])

    by_text: dict[str, int] = {}
    for i, e in enumerate(keep):
        by_text.setdefault(e["text"], i)

    rels: list[dict] = []
    seen_rel: set[tuple[int, int, str]] = set()
    for r in raw.get("relations") or []:
        if not isinstance(r, dict):
            continue
        head = str(r.get("head") or "").strip()
        tail = str(r.get("tail") or "").strip()
        key = str(r.get("key") or "").strip()
        label = str(r.get("label") or "").strip()
        if not head or not tail:
            continue
        if head not in by_text or tail not in by_text:
            problems.append(f"关系实体缺失: {head!r} / {tail!r}")
            continue
        if key not in RELATION_MAP:
            if not label:
                label = key
            key = "action"
        hi, ti = by_text[head], by_text[tail]
        if hi == ti:
            continue
        if not label:
            label = RELATION_MAP[key].label
        sig = (hi, ti, key)
        if sig in seen_rel:
            continue
        seen_rel.add(sig)
        rels.append({
            "head": head, "head_idx": hi,
            "tail": tail, "tail_idx": ti,
            "key": key, "label": label,
        })

    return {"entities": keep, "relations": rels}, problems


def prelabel_one(client, model: str, item: dict, max_attempts: int = 2):
    text = item["text"]
    base = {"id": item["id"], "source": item["source"], "text": text}
    last_problems: list[str] = []
    for attempt in range(1, max_attempts + 1):
        try:
            raw = call_json(
                client, model, LABEL_SYSTEM,
                LABEL_USER_TMPL.format(
                    text=text, types=_type_catalog(), rels=_rel_catalog()
                ),
                temperature=0.0, max_tokens=900,
            )
        except Exception as exc:  # noqa: BLE001
            last_problems = [f"调用失败: {exc}"]
            continue
        sample, problems = validate_sample(text, raw)
        if not problems:
            sample.update({**base, "model": model, "attempt": attempt, "ok": True})
            return sample, []
        last_problems = problems
    return {**base, "entities": [], "relations": [], "ok": False}, last_problems


def run_prelabel(client, model: str, limit: int, workers: int) -> None:
    items = [
        json.loads(line)
        for line in CORPUS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    done: set[str] = set()
    if LABELS_PATH.exists():
        for line in LABELS_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                done.add(json.loads(line).get("id", ""))
            except json.JSONDecodeError:
                continue
    todo = [it for it in items if it.get("id") not in done]
    if limit > 0:
        todo = todo[:limit]
    if not todo:
        print("[prelabel] 没有待标注条目")
        return
    print(f"[prelabel] 待标 {len(todo)} 条，并发 {workers}，模型 {model}")

    lock = threading.Lock()
    n_ok = 0
    n_bad = 0
    with LABELS_PATH.open("a", encoding="utf-8") as f_out, \
            REJECTS_PATH.open("a", encoding="utf-8") as f_rej:
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(prelabel_one, client, model, it): it for it in todo}
            for idx, fut in enumerate(as_completed(futs), 1):
                try:
                    sample, problems = fut.result()
                except Exception as exc:  # noqa: BLE001
                    sample = {"id": futs[fut].get("id"), "ok": False}
                    problems = [f"未捕获异常: {exc}"]
                with lock:
                    if sample.get("ok"):
                        f_out.write(json.dumps(sample, ensure_ascii=False) + "\n")
                        f_out.flush()
                        n_ok += 1
                    else:
                        rec = {**sample, "problems": problems}
                        f_rej.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        f_rej.flush()
                        n_bad += 1
                    if idx % 20 == 0 or idx == len(todo):
                        print(f"[prelabel] {idx}/{len(todo)} ok={n_ok} bad={n_bad}")
    print(f"[prelabel] 完成 ok={n_ok} bad={n_bad}")


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="DeepSeek 预标注（含校验）")
    ap.add_argument("--generate", type=int, default=0,
                    help="让 DeepSeek 另生成多少条新领域句子（目标总数）")
    ap.add_argument("--gen-keys", type=int, default=0,
                    help="每个关系 key 定向生成多少条句（28 个 key 平分，按 key 均衡覆盖）")
    ap.add_argument("--gen-extra", type=int, default=0,
                    help="再按电竞/体育/动漫/饮食/商业/校园主题补多少条句")
    ap.add_argument("--corpus-only", action="store_true", help="只合并语料，不调模型")
    ap.add_argument("--include-eval", action="store_true",
                    help="把 gold/通用矩阵也并进语料（默认关闭：评测集不进训练）")
    ap.add_argument("--prelabel", action="store_true", help="执行预标")
    ap.add_argument("--limit", type=int, default=0, help="本次最多预标多少条")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--model", default=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"))
    args = ap.parse_args(argv)

    _load_env()
    TRAIN_DIR.mkdir(parents=True, exist_ok=True)

    client = None
    if args.generate > 0 or args.gen_keys > 0 or args.gen_extra > 0 or args.prelabel:
        client = _client()

    if args.corpus_only or args.generate > 0 or not CORPUS_PATH.exists():
        build_corpus(client, args.model, args.generate, include_eval=args.include_eval)

    if args.gen_keys > 0 or args.gen_extra > 0:
        new_rows: list[dict] = []
        if args.gen_keys > 0:
            print(f"[gen] 按 28 个关系 key 定向生成：每 key {args.gen_keys} 条…")
            new_rows += [
                {"id": i, "source": s, "text": t}
                for i, s, t in generate_keyed(client, args.model, args.gen_keys)
            ]
        if args.gen_extra > 0:
            print(f"[gen] 按主题额外生成约 {args.gen_extra} 条…")
            new_rows += [
                {"id": i, "source": s, "text": t}
                for i, s, t in generate_extra(client, args.model, args.gen_extra)
            ]
        add_to_corpus(new_rows)

    if args.prelabel:
        run_prelabel(client, args.model, args.limit, max(1, args.workers))


if __name__ == "__main__":
    main()
