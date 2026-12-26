# -*- coding: utf-8 -*-
"""系词属性句兜底：把「A 是 B」这类判断句补成实体与属性关系。

问题来源
--------
关系规则都挂在实词动词与名词后缀上。「什么是星座，我是射手座，他是
狮子座」「小明是一名老师」「苹果是水果」这类句子既没有动词触发词，
两端也不是词典里的专名或带后缀机构名，实体识别与关系抽取会同时落空
（整句输出 0 实体 0 关系）。而判断句是自然语言里最常见的定义方式，
不能靠逐个往词典里加「射手座 / 狮子座 / 星座」来补。

做法
----
只在**整句一条关系都没抽出来**时启用（避免干扰已有高置信度结果），
按逗号 / 分号分句处理：
1. 定义问句「什么是 X / X 是什么」：把 X 识别为概念实体（CONCEPT）；
2. 判断句「A 是 [量词] B」「A 属于 B」：
   * A 是代词或像人名的片段 → PERSON；已有实体则直接复用；其余 → CONCEPT；
   * B 去掉量词后按类属概念回填为 CONCEPT（「中国人」这类包含已有短
     实体的整体短语，整体替换被包住的旧实体，避免跨度交叠）；
   * 关系走内置 is_a（标签「是」；「属于」句标签用「属于」）。
3. 否定句（不是 / 没是）、形容词谓语（是…的）、疑问语气（吗 / 呢）不猜，
   避免把「他不是老师」「苹果是红的」误抽成肯定关系。
"""

from __future__ import annotations

import re

from .entity import Entity
from .lexicon import COMPOUND_SURNAMES, KIN_TERMS, PERSON_SURNAMES, RELATION_MAP
from .tokenizer import Sentence

COPULA_SOURCE = "copula"
COPULA_SCORE = 62
COPULA_CONFIDENCE = 0.62
COPULA_REL = "is_a"

_CLAUSE_RE = re.compile(r"[^，,；;：:]+")
_DEF_Q_HEAD = re.compile(r"^(?:什么|啥)(?:是|叫做?|算作?)(?P<term>.+)$")
_DEF_Q_TAIL = re.compile(r"^(?P<term>.+?)(?:是|叫做?)(?:什么|啥)$")
# 文言 / 书面系词「为 / 乃 / 系」：排除常见非系词搭配（因为 / 为了 / 认为 /
# 作为 / 成为 / 行为 / 以为 / 视为 / 称为 / 关系·体系·联系·维系·派系 / 系列·系统
# / 约为 / 为何 / 为此…），只把独立的系词位置交给判断句兜底。
_COPULA_WORD = re.compile(
    r"叫做|叫作|算是|属于|是"
    r"|(?<![因认作成行以视称关体联系维派语谱])为(?![了何止此主准由例期人什约该新])"
    r"|乃"
    r"|(?<![关体联系维派语谱])系(?![列统鞋])"
)
# 「A 是 / 为 [who] [最]喜爱 之 / 的 B」：书面的喜好判断句，语义上等于
# 「who 喜欢 A」。直译成 is_a(A, 我生平最喜爱之事) 既不是自然概念也丢了施事，
# 单独抽出 fond(who, A)。
_PREFER_RE = re.compile(
    r'^(?P<obj>[《“"‘]?[\u4e00-\u9fffA-Za-z0-9]{2,8}?[》”"’]?)'
    r"(?:是|为)"
    r"(?P<who>我|你|您|他|她|我们|你们|他们|她们|大家|自己|[\u4e00-\u9fff]{2,3}?)"
    r"(?:生平|一生|平生|平时|向来|一直)?"
    r"(?:最|非常|特别|十分|很|超级|最为|比较|相当|挺|太)?"
    r"(?P<verb>喜爱|喜欢|热爱|钟爱|偏爱)"
    r"(?:之|的)"
    r"(?:事|物|东西|事情|活动|爱好|爱好之一|食物|人|类型|一类|事物"
    r"|[\u4e00-\u9fffA-Za-z0-9]{1,4})?$"
)
_PREFER_PRONOUNS = (
    "我", "你", "您", "他", "她", "我们", "你们", "他们", "她们", "大家", "自己",
)
_MEASURE_RE = re.compile(
    r"^(?:一[个名位种门头只条座家所篇本辆架颗块片群套份项类代对件台部间朵棵双批支根把杯碗盘]"
    r"|每[个名位种])"
)

_HEAD_LEAD = (
    "然后", "接着", "于是", "但是", "可是", "不过", "而且", "并且", "另外", "此外",
    "同时", "所以", "因此", "其实", "原来", "当然", "结果", "最后", "总之", "如果",
    "虽然", "因为", "再者", "再说", "甚至",
)
_HEAD_ADV_WORDS = (
    "其实", "真的", "确实", "原来", "本来", "一直", "一向", "究竟", "到底",
)
_HEAD_ADV_CHARS = "也就还又再却并可才只更最都"
_PRONOUNS = {"我", "你", "您", "他", "她", "我们", "你们", "他们", "她们", "大家", "人们", "自己"}
_HEAD_SKIP = {"这", "那", "其", "此", "该", "本", "它", "谁", "什么", "啥", "哪里", "哪儿", "哪"}
_DEMONSTRATIVES = {
    "这个", "那个", "这些", "那些", "这样", "那样", "这种", "那种", "这里", "那里",
}
_TAIL_TRAIL = "了呢吧啊呀嘛哦啦"
_TAIL_BAD_CHARS = set("的了着过吗呢吧啊呀嘛哦啦？?！!。，,；;：:、（）()“”\"'")
_TAIL_BAD_PREFIX = (
    "很", "非常", "十分", "太", "不", "没", "别", "也", "都", "在", "有", "会", "能", "要", "可",
    "应该", "可能", "喜欢", "爱", "想", "觉得", "认为", "像", "好像", "一样", "那么",
    "这么", "多么", "最", "更", "挺", "比较", "相当", "真的", "确实", "属于", "是",
)
_TAIL_BAD_EXACT = {
    "的", "了", "是", "有", "在", "个", "这", "那", "我", "你", "他", "她", "它", "谁", "啥",
    "什么", "吗", "呢", "吧", "啊", "不", "没", "很", "太", "会", "能", "要", "可",
    "去", "来", "做", "说", "想", "爱", "像",
}
_PERSON_ENDS = (
    "博士", "教授", "先生", "女士", "医生", "大夫", "老师", "律师", "校长", "院长",
    "经理", "总监", "总裁", "董事长", "将军", "大师", "冠军", "作家", "画家", "歌手",
    "演员", "导演", "记者", "专家", "院士", "船长", "机长", "公主", "王子", "超人",
    "队长", "大侠", "侠客", "魔王", "侠", "王", "狼", "羊", "猫", "兔", "熊", "龙", "狐",
    "鹰", "仙子",
)


def _clean_head(raw: str) -> tuple[str, int]:
    """剥掉句首连接词与主语前的副词，返回 (清洗后的主语, 起始偏移)。"""
    s = raw.strip()
    start = len(raw) - len(raw.lstrip())
    changed = True
    while changed and s:
        changed = False
        for word in _HEAD_LEAD + _HEAD_ADV_WORDS:
            if s.startswith(word) and len(s) > len(word):
                s = s[len(word):]
                start += len(word)
                changed = True
                break
        if changed:
            continue
        if s and s[0] in _HEAD_ADV_CHARS:
            rest = s[1:]
            if rest and (len(rest) >= 2 or rest in _PRONOUNS):
                s = rest
                start += 1
                changed = True
    # 「时间就是金钱」「他也是老师」：主语后的副词 / 语气词不属于实体
    while len(s) > 1 and s[-1] in "就也还又才只更最很真太可却并都":
        s = s[:-1]
    return s, start


def _clean_tail(raw: str) -> tuple[str, int, int]:
    """去掉量词与句末语气词，返回 (清洗后的宾语, 起始偏移, 结束偏移)。"""
    s = raw
    start = len(raw) - len(raw.lstrip())
    s = s.lstrip()
    m = _MEASURE_RE.match(s)
    if m:
        start += m.end()
        s = s[m.end():]
    end = start + len(s)
    while s and s[-1] in _TAIL_TRAIL:
        s = s[:-1]
        end -= 1
    return s, start, end


def _looks_person(span: str) -> bool:
    if not 2 <= len(span) <= 4:
        return False
    if span in _HEAD_SKIP or span in _TAIL_BAD_EXACT:
        return False
    if span[0] in "小老阿" and 2 <= len(span) <= 3:
        return True
    if span.endswith(_PERSON_ENDS):
        return True
    if len(span) >= 2 and span[:2] in COMPOUND_SURNAMES:
        return True
    if span[0] in PERSON_SURNAMES and not any(
        ch in "的了是在于有和与及为这那" for ch in span[1:]
    ):
        return True
    return len(span) == 2 and span[0] == span[1]


def _valid_head(head: str) -> bool:
    if not head or len(head) > 8:
        return False
    if head in _HEAD_SKIP:
        return False
    if head.endswith(("不", "没", "非", "未")):
        return False
    if any(ch in "的了着过吗呢吧啊呀？?！!。，,；;：:、（）()“”\"' " for ch in head):
        return False
    if any(word in head for word in ("什么", "谁", "哪", "怎么")):
        return False
    return all(ch.isalnum() or "\u4e00" <= ch <= "\u9fff" for ch in head)


def _valid_tail(tail: str) -> bool:
    if not tail or len(tail) > 8:
        return False
    if tail in _TAIL_BAD_EXACT:
        return False
    if tail.startswith(_TAIL_BAD_PREFIX):
        return False
    if any(ch in _TAIL_BAD_CHARS for ch in tail):
        return False
    if any(word in tail for word in ("什么", "谁", "哪", "怎么", "为什么", "多少", "是否")):
        return False
    return all(ch.isalnum() or "\u4e00" <= ch <= "\u9fff" for ch in tail)


def _clauses(text: str):
    """按逗号 / 分号切分句，产出 (句内相对偏移, 去掉首尾空白的从句文本)。"""
    for m in _CLAUSE_RE.finditer(text):
        seg = m.group(0)
        lead = len(seg) - len(seg.lstrip())
        clause = seg.strip().rstrip("？?！!。")
        if clause:
            yield m.start() + lead, clause


def copula_extract(
    sentences: list[Sentence],
    entities: list[Entity],
    existing: list = (),
) -> tuple[list[Entity], list[Entity], list[dict]]:
    """对没有任何关系的句子做系词属性兜底。

    返回 (新增实体[绝对偏移], 被整体概念替换掉的旧实体, 关系字典列表)。
    关系字典里的 head / tail 是绝对偏移的 Entity 对象（已有实体或新增实体），
    其余字段与 open_rel 的开放谓词输出保持同一形状。
    """
    rule = RELATION_MAP.get(COPULA_REL)
    if rule is None:
        return [], [], []
    added: list[Entity] = []
    dropped: list[Entity] = []
    relations: list[dict] = []

    for sent in sentences:
        text = sent.text
        if not text.strip():
            continue
        sent_rels = [
            t for t in existing
            if getattr(t, "sentence_index", None) == sent.index
        ]
        base = sent.start
        existing_ents = [e for e in entities if sent.start <= e.start < sent.end]
        by_span: dict[tuple[int, int], Entity] = {
            (e.start - base, e.end - base): e for e in existing_ents
        }
        created: dict[tuple[int, int], Entity] = {}

        def place(rs: int, re_: int, piece: str, etype: str) -> Entity | None:
            """取 / 建实体；与已有实体部分交叠则放弃，含旧实体则整体替换。"""
            key = (rs, re_)
            if key in by_span:
                return by_span[key]
            if key in created:
                return created[key]
            for (s0, e0), ent in by_span.items():
                if s0 < re_ and rs < e0:
                    if rs <= s0 and e0 <= re_:
                        continue  # 旧实体被新整体包住，稍后丢弃
                    return None  # 部分交叠，放弃以免跨度错乱
            ent = Entity(base + rs, base + re_, piece, etype,
                         COPULA_SCORE, COPULA_SOURCE, sent.index)
            created[key] = ent
            added.append(ent)
            for (s0, e0), old in list(by_span.items()):
                if rs <= s0 and e0 <= re_ and (rs < s0 or e0 < re_):
                    dropped.append(old)
                    by_span.pop((s0, e0), None)
            return ent

        for clause_start, clause in _clauses(text):
            clause_end = clause_start + len(clause)
            if any(
                getattr(e, "start", -1) < clause_end and clause_start < getattr(e, "end", -1)
                for t in sent_rels
                for e in (getattr(t, "head", None), getattr(t, "tail", None))
                if e is not None
            ):
                continue
            # ① 定义问句：什么是 X / X 是什么
            dm = _DEF_Q_HEAD.match(clause) or _DEF_Q_TAIL.match(clause)
            if dm:
                term = dm.group("term")
                t, t_start, t_end = _clean_tail(term)
                if not _valid_tail(t):
                    continue
                rs = clause_start + dm.start("term") + t_start
                re_ = clause_start + dm.start("term") + t_end
                place(rs, re_, t, "CONCEPT")
                continue

            # ①b 喜好判断句：A 是 / 为 [who] [最] 喜爱 之 / 的 B -> who 喜欢 A
            pm = _PREFER_RE.match(clause)
            if pm:
                raw_obj = pm.group("obj")
                obj_lead = 1 if raw_obj[0] in "《“\"'‘" else 0
                obj_trail = 1 if raw_obj[-1] in "》”\"'’" else 0
                obj = raw_obj[obj_lead:len(raw_obj) - obj_trail]
                who = pm.group("who")
                # 「这个 / 那个」这类指代词不是被喜欢的对象
                if obj in _DEMONSTRATIVES or obj in _HEAD_SKIP or obj in _PRONOUNS:
                    continue
                # 否定 / 疑问不产出喜好关系（「吃饭不是我生平最喜爱之事」）
                if any(
                    ch in "不没非未别"
                    for ch in clause[pm.start("obj"):pm.start("verb")]
                ) or clause.endswith(("吗", "呢", "？", "?")):
                    continue
                if who in _PREFER_PRONOUNS or _looks_person(who):
                    who_type = "PERSON"
                    obj_type = (
                        "PERSON"
                        if obj.endswith(tuple(KIN_TERMS)) or _looks_person(obj)
                        else "CONCEPT"
                    )
                    os_ = clause_start + pm.start("obj") + obj_lead
                    oe_ = clause_start + pm.end("obj") - obj_trail
                    ws_, we_ = clause_start + pm.start("who"), clause_start + pm.end("who")
                    head_ent = place(ws_, we_, who, who_type)
                    tail_ent = place(os_, oe_, obj, obj_type)
                    fond_rule = RELATION_MAP.get("fond")
                    if (
                        head_ent is not None
                        and tail_ent is not None
                        and head_ent is not tail_ent
                        and fond_rule is not None
                        and fond_rule.accepts(head_ent.type, tail_ent.type)
                    ):
                        relations.append({
                            "head": head_ent, "tail": tail_ent, "key": "fond",
                            "relation_label": fond_rule.label,
                            "confidence": COPULA_CONFIDENCE,
                            "trigger": pm.group("verb"), "rule_base": "copula",
                            "evidence": text, "sentence_index": sent.index,
                            "score_parts": {
                                "base": COPULA_CONFIDENCE,
                                "distance_penalty": 0.0, "adjust": 0.0,
                            },
                            "matched_template": "A 是/为 人 最喜爱 之/的 B",
                        })
                continue

            # ② 判断句：A 是 [量词] B / A 属于 B / A 叫做 B / A 为（乃 / 系）B
            cm = _COPULA_WORD.search(clause)
            if cm is None or cm.start() == 0:
                continue
            verb = cm.group(0)
            head_raw = clause[:cm.start()]
            tail_raw = clause[cm.end():]
            head, head_start = _clean_head(head_raw)
            if not _valid_head(head):
                continue
            # 文言系词加严：单字头（「颇为满意」「他为我…」）、角色名头（「创始人为…」）
            # 与带数字的释义（「约为 35 亿」）不当作判断句；介词「为」最常见
            # （「我们为学校争光」），只放行释义型「为一种 / 一类 / 一个…」。
            if verb in ("为", "乃", "系") and (
                len(head) < 2
                or (verb == "为" and (head.endswith(("人", "者", "员", "方"))
                                      or any(ch.isdigit() for ch in tail_raw)))
            ):
                continue
            if verb == "为" and not tail_raw.lstrip().startswith(
                ("一种", "一类", "一个", "一项", "一位", "某种", "什么")
            ):
                continue
            tail, t_start, t_end = _clean_tail(tail_raw)
            if not _valid_tail(tail):
                continue
            hs = clause_start + head_start
            he = clause_start + cm.start()
            ts = clause_start + cm.end() + t_start
            te = clause_start + cm.end() + t_end

            # 头部：已有实体精确复用；代词 / 像人名 → PERSON；其余 → CONCEPT
            if (hs, he) in by_span:
                head_ent = by_span[(hs, he)]
            else:
                htype = "PERSON" if (head in _PRONOUNS or _looks_person(head)) else "CONCEPT"
                head_ent = place(hs, he, head, htype)
            if head_ent is None:
                continue

            # 尾部：类属概念；若恰好等于已有实体则视为同一性判断，不重复抽
            if (ts, te) in by_span:
                continue
            tail_ent = place(ts, te, tail, "CONCEPT")
            if tail_ent is None or tail_ent is head_ent:
                continue
            if not rule.accepts(head_ent.type, tail_ent.type):
                continue

            label = "属于" if verb == "属于" else "是"
            relations.append({
                "head": head_ent, "tail": tail_ent, "key": COPULA_REL,
                "relation_label": label, "confidence": COPULA_CONFIDENCE,
                "trigger": verb, "rule_base": "copula", "evidence": text,
                "sentence_index": sent.index,
                "score_parts": {
                    "base": COPULA_CONFIDENCE, "distance_penalty": 0.0, "adjust": 0.0,
                },
                "matched_template": "",
            })

    return added, dropped, relations
