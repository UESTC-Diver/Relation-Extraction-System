# -*- coding: utf-8 -*-
"""形容词属性句兜底：把「主语 + 程度副词 + 形容词」补成属性关系。

问题来源
--------
「动物世界很奇妙」「小明很聪明」「这朵花真漂亮」「香蕉是黄色的」这类句子
不是「实体—关系—实体」的二元关系，而是「主体 + 性质」的属性描述。此前
系词兜底与开放谓词兜底都刻意跳过了形容词谓语，整句会输出 0 实体 0 关系。

做法
----
只在**分句没有任何已登记关系**时启用（不干扰已有高置信度结果）：
1. 「X + 很/真/非常/比较/十分/特别/挺/太/相当/极其/格外/有点儿/有些 + 形容词」
   → 主体实体 + 属性实体 + has_attr（标签「属性」）；
2. 「X 又 A 又 B」→ 两条属性关系；
3. 「X 是 [很/非常…] A 的」→ 属性关系（「香蕉是黄色的」），与 copula 的
   「A 是 B」判断句分工：带「的」的按属性处理；
4. 否定（不 / 没 / 别 / 未）、疑问（吗 / 呢 / ？）不猜；形容词谓语不冒充
   二元关系，避免把「小明不聪明」误抽成属性。
   「妈妈做的饭很好吃」「小明的房间非常干净」会把「的」前定语剥掉，主体
   落到中心语「饭 / 房间」；指示词与量词（这个西瓜 / 这朵花）同样剥掉。

置信度 0.60，低于触发词规则，来源标记为 attr；后续若接入统计模型可作为
低置信兜底层直接替换。
"""

from __future__ import annotations

import re

from .entity import Entity
from .lexicon import COMPOUND_SURNAMES, PERSON_SURNAMES, RELATION_MAP
from .tokenizer import Sentence

ATTR_SOURCE = "attr"
ATTR_SCORE = 60
ATTR_CONFIDENCE = 0.60
ATTR_REL = "has_attr"

_CLAUSE_RE = re.compile(r"[^，,；;：:]+")
_CLAUSE_TRAIL = "。！!？?；;，,：: \t\r\n"
_ADV = (
    "非常|十分|特别|比较|相当|极其|格外|有点儿|有些|多么|真的|"
    "挺|太|真|很|好|超"
)
_ATTR_ADV_RE = re.compile(
    rf"^(?P<subj>.+?)(?:{_ADV})(?P<adj>[\u4e00-\u9fff]{{1,4}})$"
)
_ATTR_YOU_RE = re.compile(
    r"^(?P<subj>.+?)又(?P<a1>[\u4e00-\u9fff]{1,3})又(?P<a2>[\u4e00-\u9fff]{1,3})$"
)
_ATTR_SHIDE_RE = re.compile(
    rf"^(?P<subj>.+?)(?:是)(?:{_ADV})?(?P<adj>[\u4e00-\u9fff]{{1,4}})的$"
)
_DEM_RE = re.compile(
    r"^(?:这|那|每|另|某)?(?:一|两|几)?"
    r"[个只朵条位本座件辆把张头匹片棵颗块杯碗盘双对群册篇首支台部间家所]?"
)
# 主语前后的时间状语（「他今天非常开心」「昨天天气很冷」）
_TIME_WORDS = tuple(sorted((
    "今天", "昨天", "明天", "前天", "后天", "昨晚", "今晚", "明晚",
    "早上", "上午", "中午", "下午", "晚上", "凌晨", "清晨", "傍晚", "夜里",
    "今年", "去年", "明年", "前年", "每天", "天天", "平时", "平常",
    "刚才", "刚刚", "近日", "目前", "现在", "当时", "如今",
), key=len, reverse=True))
_LEAD_WORDS = tuple(sorted((
    "然后", "接着", "于是", "但是", "可是", "不过", "而且", "并且", "另外",
    "此外", "同时", "所以", "因此", "其实", "当然", "结果", "最后", "总之",
    "真的", "确实", "原来", "本来", "一直", "一向",
    "也", "都", "还", "又", "再", "却", "并", "可", "才", "只", "更", "最",
), key=len, reverse=True))
_PERSON_PRONOUNS = {
    "我", "你", "您", "他", "她", "我们", "你们", "他们", "她们", "咱们",
    "大家", "人们", "自己", "它", "它们",
}
_BAD_SUBJECT_CHARS = set("不没吗呢吧啊呀的了着过是在有和与及或把被给让向从对而且但就也又还都")
_BAD_SUBJECT_EXACT = {
    "什么", "谁", "哪", "哪里", "哪儿", "怎么", "为什么", "这", "那", "其",
    "此", "该", "本", "这样", "那样", "这些", "那些", "好", "很", "太",
    "真", "更", "最", "挺", "超", "多", "少", "不", "没",
}
_PLACE_LEADS = ("这里", "那里", "这儿", "那儿", "这边", "那边")
_BAD_ADJ_CHARS = set("不没吗呢吧啊呀哦啦了吗的了着过是在和与及或把被给让向从对而且但就也又还都")
_BAD_ADJ_EXACT = {"很", "太", "真", "非常", "特别", "比较", "相当", "十分"}
_ORG_ENDS = ("公司", "集团", "大学", "学院", "银行", "医院", "学校", "政府", "协会", "组织", "团队", "部门")
_LOC_ENDS = ("省", "市", "区", "县", "镇", "村", "州", "国", "山", "河", "湖", "海", "岛")
# 口语感叹句句末语气词：「丽江的树真美啊」「今天天气真好呀」。只剥句末，
# 不动句中的语气词；「吗 / 呢 / 吧」仍按疑问 / 存疑句在下面整句跳过。
_TAIL_MODALS = ("啊", "呀", "哇", "啦", "哦", "嘛", "咯", "噢")


def _strip_tail_modals(s: str) -> str:
    """去掉句末语气词（可叠用，如「啦～～」里的「啦」），保留前面的实词。"""
    while s and s[-1] in _TAIL_MODALS and len(s) > 2:
        s = s[:-1]
    return s


def _clauses(text: str):
    """按逗号 / 分号切分句，产出 (分句起始偏移, 去空白与句末标点的分句文本)。"""
    for m in _CLAUSE_RE.finditer(text):
        seg = m.group(0)
        lead = len(seg) - len(seg.lstrip())
        clause = seg.strip().rstrip(_CLAUSE_TRAIL)
        if clause:
            yield m.start() + lead, clause


def _strip_lead(s: str, start: int) -> tuple[str, int]:
    changed = True
    while changed and s:
        changed = False
        for w in _LEAD_WORDS:
            if s.startswith(w) and len(s) > len(w):
                s = s[len(w):]
                start += len(w)
                changed = True
                break
    return s, start


def _strip_time_edges(s: str, start: int) -> tuple[str, int]:
    changed = True
    while changed and s:
        changed = False
        for w in _TIME_WORDS:
            if s.startswith(w) and len(s) > len(w):
                s = s[len(w):]
                start += len(w)
                changed = True
                break
        if changed:
            continue
        for w in _TIME_WORDS:
            if s.endswith(w) and len(s) > len(w):
                s = s[:-len(w)]
                changed = True
                break
    return s, start


def _clean_subject(raw: str) -> tuple[str, int, int] | None:
    """剥掉主语前的连词 / 时间、后的时间、定语「…的」、指示词与量词。"""
    s = raw
    start = len(raw) - len(raw.lstrip())
    s = s.lstrip()
    s, start = _strip_lead(s, start)
    s, start = _strip_time_edges(s, start)
    # 领属 / 定语「妈妈做的饭」「小明的房间」→ 取中心语
    pos = s.rfind("的")
    if 0 <= pos < len(s) - 1:
        start += pos + 1
        s = s[pos + 1:]
    # 「这里风景很美」：先剥地点指示词，再剥指示词 + 量词
    for w in _PLACE_LEADS:
        if s.startswith(w) and len(s) > len(w):
            start += len(w)
            s = s[len(w):]
            break
    m = _DEM_RE.match(s)
    if m and m.end() > 0 and m.end() < len(s):
        start += m.end()
        s = s[m.end():]
    s, start = _strip_time_edges(s, start)
    end = start + len(s)
    if not s or len(s) > 8:
        return None
    if s in _BAD_SUBJECT_EXACT:
        return None
    if any(ch in _BAD_SUBJECT_CHARS for ch in s):
        return None
    if not all(ch.isalnum() or "\u4e00" <= ch <= "\u9fff" for ch in s):
        return None
    return s, start, end


def _valid_adj(adj: str) -> bool:
    if not 1 <= len(adj) <= 4:
        return False
    if adj in _BAD_ADJ_EXACT:
        return False
    if any(ch in _BAD_ADJ_CHARS for ch in adj):
        return False
    return all("\u4e00" <= ch <= "\u9fff" or ch.isalnum() for ch in adj)


_PERSON_ENDS = (
    "博士", "教授", "先生", "女士", "医生", "大夫", "老师", "律师", "校长",
    "院长", "经理", "总监", "总裁", "董事长", "将军", "大师", "冠军", "作家",
    "画家", "歌手", "演员", "导演", "记者", "专家", "院士", "船长", "机长",
    "公主", "王子", "超人", "队长", "大侠", "侠客", "魔王", "侠", "王",
    "狼", "羊", "猫", "兔", "熊", "龙", "狐", "鹰", "仙子",
)
_GIVEN_HINTS = set("明华强军伟芳娜敏静丽磊洋勇艳杰涛斌宇浩凯峰鹏辉刚健超红")
_NON_PERSON_SUBJECTS = {
    "小猫", "小狗", "小鸟", "小鱼", "小鹿", "小兔", "小马", "小牛", "小羊",
    "小猪", "小鸡", "小鸭", "小孩",
}


def _looks_person(span: str) -> bool:
    """属性句主语的人物启发式：只收明显形态，避免把「房间 / 高兴」当人名。"""
    if not 2 <= len(span) <= 4:
        return False
    if span in _PERSON_PRONOUNS:
        return True
    if span in _NON_PERSON_SUBJECTS:
        return False
    if span[:2] in COMPOUND_SURNAMES:
        return True
    if span[0] in "小老阿" and 2 <= len(span) <= 3:
        return True
    if span.endswith(_PERSON_ENDS):
        return True
    if (len(span) == 2 and span[0] in PERSON_SURNAMES
            and span[1] in _GIVEN_HINTS):
        return True
    return len(span) == 2 and span[0] == span[1]


def _guess_subject_type(span: str) -> str:
    if span in _PERSON_PRONOUNS or _looks_person(span):
        return "PERSON"
    if span.endswith(_ORG_ENDS):
        return "ORG"
    if span.endswith(_LOC_ENDS):
        return "LOC"
    return "CONCEPT"


def attr_extract(
    sentences: list[Sentence],
    entities: list[Entity],
    existing: list = (),
) -> tuple[list[Entity], list[Entity], list[dict]]:
    """对没有任何关系的分句做形容词属性兜底。

    返回 (新增实体[绝对偏移], 被整体替换掉的旧实体, 关系字典列表)。
    """
    rule = RELATION_MAP.get(ATTR_REL)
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
            key = (rs, re_)
            if key in by_span:
                return by_span[key]
            if key in created:
                return created[key]
            for (s0, e0), ent in by_span.items():
                if s0 < re_ and rs < e0:
                    if rs <= s0 and e0 <= re_:
                        continue  # 旧实体被新整体包住
                    return None
            ent = Entity(base + rs, base + re_, piece, etype,
                         ATTR_SCORE, ATTR_SOURCE, sent.index)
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
            # 否定 / 疑问 / 把被结构不猜（「特别」「非常」里的别/非不算否定）
            probe = clause.replace("非常", "").replace("特别", "")
            if any(w in probe for w in ("不", "没", "别", "非", "未")):
                continue
            if clause.endswith(("吗", "呢", "吧")) or any(ch in clause for ch in "？?！!"):
                continue
            if any(ch in clause for ch in "把被得"):
                continue
            # 口语感叹句先剥句末语气词：「丽江的树真美啊」→「丽江的树真美」；
            # 只削尾，匹配偏移仍与 clause 对齐。
            core = _strip_tail_modals(clause)

            hit_subj: tuple[str, int, int] | None = None
            adjs: list[tuple[str, int, int]] = []
            trigger = ""
            m = _ATTR_YOU_RE.match(core)
            if m:
                hit_subj = _clean_subject(m.group("subj"))
                for g in ("a1", "a2"):
                    a = m.group(g)
                    if _valid_adj(a):
                        adjs.append((a, m.start(g), m.end(g)))
                trigger = "又…又…"
            if not adjs:
                m = _ATTR_SHIDE_RE.match(core)
                if m:
                    hit_subj = _clean_subject(m.group("subj"))
                    a = m.group("adj")
                    if _valid_adj(a):
                        adjs.append((a, m.start("adj"), m.end("adj")))
                    trigger = "是…的"
            if not adjs:
                m = _ATTR_ADV_RE.match(core)
                if m:
                    hit_subj = _clean_subject(m.group("subj"))
                    a = m.group("adj")
                    if _valid_adj(a):
                        adjs.append((a, m.start("adj"), m.end("adj")))
                    trigger = "程度副词"

            if not hit_subj or not adjs:
                continue
            subj, s_off, e_off = hit_subj
            if subj in _BAD_SUBJECT_EXACT:
                continue
            hs = clause_start + s_off
            he = clause_start + e_off
            if hs >= he:
                continue
            head_ent = place(hs, he, subj, _guess_subject_type(subj))
            if head_ent is None:
                continue
            if head_ent.type not in rule.head_types:
                continue
            for a, a_s, a_e in adjs:
                ts = clause_start + a_s
                te = clause_start + a_e
                if (ts, te) in by_span and by_span[(ts, te)].type != "ATTR":
                    continue
                tail_ent = place(ts, te, a, "ATTR")
                if tail_ent is None or tail_ent is head_ent:
                    continue
                relations.append({
                    "head": head_ent, "tail": tail_ent, "key": ATTR_REL,
                    "relation_label": rule.label,
                    "confidence": ATTR_CONFIDENCE,
                    "trigger": trigger, "rule_base": "attr", "evidence": text,
                    "sentence_index": sent.index,
                    "score_parts": {
                        "base": ATTR_CONFIDENCE, "distance_penalty": 0.0,
                        "adjust": 0.0,
                    },
                    "matched_template": "",
                })

    return added, dropped, relations
