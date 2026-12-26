# -*- coding: utf-8 -*-
"""多候选解读：代词指代歧义（他 / 她 → 前文哪个人物）。

为什么需要
----------
「小明和小王打架了，他的爸爸打了他」这种句子里，「他 / 他的」既可以指小明，
也可以指小王，两种解读都成立。规则引擎只给一份答案，信息就丢了。
这里不做概率模型，只做**有边界的启发式枚举**：

1. 先识别并列人物句「A 和 B + 动词」（A / B 像人名）→ 补出两个人物实体与
   动作关系（「小明 —打架→ 小王」），把它们记成前文人物候选；
2. 再识别「他的 + 亲属称谓 + 动词 + 他」这种领属代词句，把前文出现的多个人物
   都当作候选先行词，逐个生成一份解读（关系 + 涉及实体），并附一个启发式
   置信度：先说到的优先（0.58 / 0.42 …），**不是**统计模型概率；
3. 主结果采纳置信度最高的那份（进入 `relations` / `entities`），其余候选写入
   `result["alternatives"]`，前端并列展示，每个候选都带置信度。

边界（刻意保持克制）
--------------------
* 只处理「他的 <亲属称谓> <动词> 他 / 她」这一种有明确人物槽位的句式；
* 候选先行词只取同一句里的前文人物（没有同句人物时取全篇最近两个人物）；
* 找不到任何人物候选就不生成，避免把「他的爸爸」凭空猜成关系。
"""

from __future__ import annotations

from .entity import Entity
from .lexicon import KIN_TERMS
from .open_rel import _BAD_VERBS, _clean_left, _clauses, _looks_person
from .relation import Triple
from .tokenizer import Sentence, tokenize

PRIMARY_CONF = 0.58
REST_CONF = 0.42
_GUESS_SCORE = 55
_CONJ = ("和", "与", "跟", "同")
_THIRD_PERSON = ("他", "她", "它")
_KIN_SET = set(KIN_TERMS)


def _covered(triples: list, abs_start: int, abs_end: int) -> bool:
    """分句是否已有关系覆盖（按已有三元组头 / 尾实体与分句是否重叠）。"""
    for t in triples:
        for ent in (t.head, t.tail):
            if ent.start < abs_end and abs_start < ent.end:
                return True
    return False


def _resolve(
    entities: list[Entity],
    added: list[Entity],
    start: int,
    end: int,
    text: str,
    etype: str,
    sentence_index: int,
) -> Entity | None:
    """复用已有 / 已补实体，否则为未登录词补一个 guess 实体。"""
    for e in (*entities, *added):
        if e.start < end and start < e.end:
            if e.start == start and e.end == end:
                return e
            return None
    ent = Entity(start, end, text, etype, _GUESS_SCORE, "guess", sentence_index)
    added.append(ent)
    return ent


def _coordination(
    clause: list,
    text: str,
    sent: Sentence,
    base: int,
    entities: list[Entity],
    added: list[Entity],
    new_triples: list[Triple],
) -> list[Entity]:
    """「A 和 B + 动词」→ (A, action/动词, B)；返回新识别出的人物实体。"""
    clause_start = clause[0].start
    for i, t in enumerate(clause):
        if t.text not in _CONJ or i == 0:
            continue
        verb = None
        for j in range(i + 1, len(clause)):
            tj = clause[j]
            if tj.flag == "v" and tj.text not in _BAD_VERBS:
                verb = tj
                break
        if verb is None:
            continue
        a_raw = text[clause_start:t.start]
        a = _clean_left(a_raw)
        if not a or not _looks_person(a):
            continue
        b = text[t.end:verb.start].strip()
        if not b or not _looks_person(b):
            continue
        a_off = a_raw.find(a)
        b_idx = text.find(b, t.end, verb.start)
        if a_off < 0 or b_idx < 0:
            continue
        a_ent = _resolve(
            entities, added, base + clause_start + a_off,
            base + clause_start + a_off + len(a), a, "PERSON", sent.index,
        )
        b_ent = _resolve(
            entities, added, base + b_idx, base + b_idx + len(b),
            b, "PERSON", sent.index,
        )
        if a_ent is None or b_ent is None or a_ent is b_ent:
            continue
        new_triples.append(Triple(
            head=a_ent, tail=b_ent, key="action", confidence=0.55,
            sentence_index=sent.index, evidence=text, trigger=verb.text,
            rule_base="open", relation_label=verb.text,
            score_parts={"base": 0.55, "distance_penalty": 0.0, "adjust": 0.0},
        ))
        return [e for e in (a_ent, b_ent) if e in added]
    return []


def _parse_possessive_kin(clause: list) -> tuple[object, str] | None:
    """匹配「他 / 她的 <亲属称谓> <动词> 他 / 她」→ (kin_token, verb_text)。"""
    if len(clause) < 4 or clause[0].text not in _THIRD_PERSON:
        return None
    i = 1
    if i < len(clause) and clause[i].text == "的":
        i += 1
    if i >= len(clause) or clause[i].text not in _KIN_SET:
        return None
    kin_tok = clause[i]
    verb = None
    for j in range(i + 1, len(clause)):
        t = clause[j]
        if t.text in ("了", "着", "过"):
            continue
        if j == len(clause) - 1 and t.text in _THIRD_PERSON:
            if verb is None:
                return None
            return kin_tok, verb.text
        if verb is None and t.flag == "v" and t.text not in _BAD_VERBS:
            verb = t
            continue
        return None
    return None


def resolve_ambiguities(
    sentences: list[Sentence],
    entities: list[Entity],
    triples: list,
) -> tuple[list[Entity], list[Triple], list[dict]]:
    """生成多候选解读。

    返回 (新增实体, 需要并入主结果的新增三元组, 候选解读列表)。
    候选解读里的 `triples` 是 Triple 对象，`entities` 是涉及的 Entity。
    """
    added: list[Entity] = []
    new_triples: list[Triple] = []
    alternatives: list[dict] = []
    for sent in sentences:
        text = sent.text
        if not text.strip():
            continue
        tokens = tokenize(text)
        base = sent.start
        clauses = _clauses(tokens)
        for clause in clauses:
            abs_start = base + clause[0].start
            abs_end = base + clause[-1].end
            if _covered(triples, abs_start, abs_end) or _covered(new_triples, abs_start, abs_end):
                continue
            _coordination(clause, text, sent, base, entities, added, new_triples)

        for clause in clauses:
            parsed = _parse_possessive_kin(clause)
            if parsed is None:
                continue
            kin_tok, verb_text = parsed
            abs_start = base + clause[0].start
            abs_end = base + clause[-1].end
            if _covered(triples, abs_start, abs_end) or _covered(new_triples, abs_start, abs_end):
                continue
            all_persons = [
                e for e in (*entities, *added)
                if e.type == "PERSON" and e.end <= abs_start
            ]
            in_sent = [e for e in all_persons if e.start >= base]
            pool = in_sent if in_sent else all_persons[-2:]
            seen: set[str] = set()
            candidates: list[Entity] = []
            for e in sorted(pool, key=lambda e: e.start):
                if e.text in seen or e.text in _THIRD_PERSON:
                    continue
                seen.add(e.text)
                candidates.append(e)
            if not candidates:
                continue
            kin_ent = _resolve(
                entities, added, base + kin_tok.start, base + kin_tok.end,
                kin_tok.text, "PERSON", sent.index,
            )
            if kin_ent is None:
                continue
            n = len(candidates)
            confs = (
                [PRIMARY_CONF] + [round(REST_CONF / (n - 1), 2)] * (n - 1)
                if n > 1 else [PRIMARY_CONF]
            )
            local_triples: list[Triple] = []
            local_alts: list[dict] = []
            p1 = clause[0].text
            for i, ante in enumerate(candidates):
                conf = confs[i]
                parts = {"base": conf, "distance_penalty": 0.0, "adjust": 0.0}
                action = Triple(
                    head=kin_ent, tail=ante, key="action", confidence=conf,
                    sentence_index=sent.index, evidence=text, trigger=verb_text,
                    rule_base="pronoun", relation_label=verb_text,
                    score_parts=dict(parts),
                )
                kin_rel = Triple(
                    head=ante, tail=kin_ent, key="kin", confidence=conf,
                    sentence_index=sent.index, evidence=text, trigger="的",
                    rule_base="pronoun", score_parts=dict(parts),
                )
                local_triples.extend([action, kin_rel])
                local_alts.append({
                    "id": f"alt{len(alternatives) + len(local_alts) + 1}",
                    "label": f"{p1} → {ante.text}（{kin_tok.text}、{verb_text}）",
                    "antecedent": ante.text,
                    "confidence": round(conf, 2),
                    "primary": i == 0,
                    "note": "先说到的候选人物优先" if i == 0 else "其余人物候选",
                    "entities": [kin_ent, ante],
                    "triples": [action, kin_rel],
                })
            alternatives.extend(local_alts)
            # 主结果采纳置信度最高的第一候选
            new_triples.extend(local_alts[0]["triples"])
    return added, new_triples, alternatives
