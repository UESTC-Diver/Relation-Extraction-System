# -*- coding: utf-8 -*-
"""关系触发的实体回填：让未登录词也能被识别为实体。

问题来源
--------
纯规则抽取强依赖词典与后缀：「喜羊羊喜欢灰太狼」「小明喜欢小红」「猪猪侠爱吃
棒棒糖」里的名字既不在词表、也没有「公司 / 市」这类后缀或职称上下文，五路实体
识别全部落空，后面的关系层自然无从配对（断点在实体层，不在关系层）。

做法
----
关系规则本身已经声明了触发词与头尾实体类型约束（例如 fond 规则：触发词
「喜欢 / 爱吃」，头实体 PERSON，尾实体 PERSON/PRODUCT/…）。当触发词某一侧在
窗口内没有任何实体时，就把紧邻触发词的那段连续词语取出来，按规则允许的类型
回填成实体；类型不唯一时用轻量启发式判定（小X/老X/姓氏/角色后缀 → PERSON，
否则尾侧优先 PRODUCT）。回填出的实体与词典命中实体一样参与后续关系抽取与
去重，只是置信度更低、来源标记为 trigger，便于区分「词典认识」与「上下文推断」。
"""

from __future__ import annotations

import re

from .entity import Entity, STOPWORDS
from .lexicon import (
    COMPOUND_SURNAMES,
    KIN_TERMS,
    PERSON_SURNAMES,
    RELATION_MAP,
    SOCIAL_ROLES,
    TRIGGER_INDEX,
    TRIGGERS_BY_LENGTH,
)
from .tokenizer import Sentence

_BACKFILL_SCORE = 62
_BACKFILL_SOURCE = "trigger"
# 只回填这些"常见名词型"实体；时间、金额有专门正则，不靠上下文猜
_BACKFILL_TYPES = ("PERSON", "ORG", "LOC", "PRODUCT")

_CONTENT_CHAR = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    "一二三四五六七八九十百千万零〇"
    "的了着过地在和与及同并又也还都就才而但却把被给让使向从对为于以之其该本这那各每"
)
# ASCII 字母数字也算内容字符（用于「小米14」这类）；标点与空白是边界
_PUNCT = set("，。；！？,.!?;：:、（）()《》“”\"'‘’【】[]{}<> \t\r\n")

_NOISE_LEAD = set("的了着过地在和与及同并又也还都就才而但却把被给让使向从对为于以之其该本这那各每")
_LEFT_TRAILING = (
    # 程度 / 语气副词：触发词前的「很 / 非常 / 也」不属于人名或尾实体
    "非常", "特别", "十分", "极其", "格外", "相当", "比较", "有点儿", "有些",
    "真的", "确实", "总是", "经常", "一直", "已经", "宣布", "计划", "决定",
    "表示", "正式", "目前", "近日", "日前", "可以", "能够", "愿意", "应该",
    "应当", "必须", "需要", "准备", "打算", "希望", "想要",
    "拟", "将", "已", "曾", "也", "还", "又", "再", "均", "都", "就", "才",
    "很", "太", "挺", "真", "会", "能", "要", "想", "敢",
    "最", "最为", "更", "更加", "较", "较为", "极", "极为", "超级",
)
_RIGHT_LIGHT_VERBS = set("喝吃看玩听读写买做")
_RIGHT_TRAIL = set("的了着过地得")
_CONJ = set("和与及同")
_PRONOUNS = {
    "我们", "他们", "她们", "它们", "大家", "人们", "自己", "对方", "双方",
    "这", "那", "其", "它", "他", "她", "我", "你", "您", "谁", "什么",
    "这个", "那个", "这些", "那些", "这里", "那里", "这样", "那样",
}
_PERSON_PRONOUNS = {
    "我", "你", "您", "他", "她", "它", "我们", "你们", "他们", "她们",
    "它们", "咱们", "大家", "自己",
}
# 虚构角色名的常见结尾（喜羊羊 / 灰太狼 / 猪猪侠 / 熊大 等）
_CHARACTER_SUFFIXES = (
    "公主", "王子", "超人", "队长", "大侠", "侠客", "魔王", "侠", "王",
    "狼", "羊", "猫", "兔", "熊", "龙", "狐", "鹰", "仙子",
)
# 职称 / 身份称谓：封闭小词表，任何「X博士 / X教授 / X先生 / X医生」都按人物算，
# 不必把具体名字收进词典（奇异博士、王教授、李医生…）。
_PERSON_TITLES = (
    "博士", "教授", "先生", "女士", "医生", "大夫", "老师", "律师", "校长",
    "院长", "经理", "总监", "总裁", "董事长", "将军", "大师", "冠军", "作家",
    "画家", "歌手", "演员", "导演", "记者", "专家", "院士", "船长", "机长",
    "警官", "法官", "神父", "牧师", "少校", "上尉", "中尉", "元帅", "首相",
)
_PERSON_FORBIDDEN = set("省市县区镇州国集团部委局行院校的了和与及是在于对为这那")
# 「X 是 Y 的哥哥」这类倒装亲属句：触发词在句尾，触发词扫描拿不到右侧实体，
# 先用句式槽位把两侧未知专名猜成人物，再交给模板层配关系。
_REVERSE_KIN_RE = re.compile(
    r"(?P<head>[\u4e00-\u9fffA-Za-z0-9]{2,4})(?:是|为)"
    r"(?P<tail>[\u4e00-\u9fffA-Za-z0-9]{2,4})的(?:"
    + "|".join(sorted(KIN_TERMS, key=len, reverse=True))
    + r")"
)
_ROLE_ALT = "|".join(sorted(SOCIAL_ROLES, key=len, reverse=True))
# 「小明和小红是朋友」「小明是小红的老师」
_PAIR_SOCIAL_RE = re.compile(
    r"(?P<a>[\u4e00-\u9fff]{2,4}?)(?:和|与|跟|同)"
    r"(?P<b>[\u4e00-\u9fff]{2,4}?)(?:是|为)(?:" + _ROLE_ALT + r")"
)
_REV_SOCIAL_RE = re.compile(
    r"(?P<a>[\u4e00-\u9fff]{2,4}?)(?:是|为)"
    r"(?P<b>[\u4e00-\u9fff]{2,4}?)的(?:" + _ROLE_ALT + r")"
)
_FWD_SOCIAL_RE = re.compile(
    r"(?P<a>[\u4e00-\u9fff]{2,4}?)的(?:" + _ROLE_ALT + r")"
    r"(?:是|为)(?P<b>[\u4e00-\u9fff]{2,4})"
)
# 「小明在清华大学读书」「小明在腾讯工作」
# 「A 是 [who] [最] 喜欢 之 / 的 B」：书面的喜好判断句，语序是「被喜欢的东西
# 在前、喜欢的人在后」，交给 copula 的 _PREFER_RE 处理（who 喜欢 A）。
# 若让回填按触发词两侧就近抓，会把「是」后面的 who 误当被喜欢的人，再把尾侧
# 的类属名词（英雄 / 老师 / 水果）误当尾实体，抽出「我 喜欢 英雄」这类颠倒
# 关系；所以触发词落在这类结构里时跳过回填，整句留给 copula 判句。
_CLEFT_PREFERENCE_RE = re.compile(
    r"(?:是|为)"
    r"(?:我|你|您|他|她|我们|你们|他们|她们|大家|自己|[\u4e00-\u9fff]{2,3})"
    r"(?:生平|一生|平生|平时|向来|一直)?"
    r"(?:最|非常|特别|十分|很|超级|最为|比较|相当|挺|太)?"
    r"(?:喜爱|喜欢|热爱|钟爱|偏爱)"
    r"(?:之|的)"
)


def _in_cleft_preference(text: str, ts: int, te: int) -> bool:
    """触发词是否落在「A 是 [who] 最 喜欢 的 B」这类倒装喜好判断句里。"""
    for m in _CLEFT_PREFERENCE_RE.finditer(text):
        if m.start() <= ts and te <= m.end():
            return True
    return False


_SCHOOL_WORK_RE = re.compile(
    r"(?P<who>[\u4e00-\u9fff]{2,4}?)在"
    r"(?P<place>[\u4e00-\u9fffA-Za-z0-9]{2,12}?)"
    r"(?P<act>读书|就读|学习|上学|深造|工作|上班|任职)"
)


def _is_content(ch: str) -> bool:
    return ch not in _PUNCT and (ch in _CONTENT_CHAR or "\u4e00" <= ch <= "\u9fff"
                                  or ch.isascii() and ch.isalnum())


def _looks_like_person(span: str) -> bool:
    if span in _PERSON_PRONOUNS:
        return True
    if not 2 <= len(span) <= 4:
        return False
    if any(ch in _PERSON_FORBIDDEN for ch in span):
        return False
    if span[0] in "小老阿" and 2 <= len(span) <= 3:
        return True
    if span[:2] in COMPOUND_SURNAMES or span[0] in PERSON_SURNAMES:
        return True
    if len(span) >= 2 and span.endswith((*_CHARACTER_SUFFIXES, *_PERSON_TITLES)):
        return True
    if len(span) == 2 and span[0] == span[1]:
        return True
    return False


def _valid_span(span: str) -> bool:
    if span in _PERSON_PRONOUNS:
        return True
    if not 2 <= len(span) <= 6:
        return False
    if span in _PRONOUNS or span in STOPWORDS:
        return False
    return all(ch not in "的了着过地得和与及并又也还都就才而但却把被给让使向从对为于以之其该本这那各每是乃系" for ch in span)


def _clean_left(text: str, pos: int, ents: list[Entity], max_len: int = 8) -> tuple[str, int, int] | None:
    limit = max(0, pos - max_len)
    for e in ents:
        if e.end <= pos and e.end > limit:
            limit = e.end
    start = pos
    while start > limit and _is_content(text[start - 1]):
        start -= 1
    raw = text[start:pos]
    if not raw:
        return None
    # 并列结构只取最后一项：「小王和小明喜欢电影」-> 小明
    for i in range(len(raw) - 1, -1, -1):
        if raw[i] in _CONJ and i + 1 < len(raw):
            raw = raw[i + 1:]
            start = pos - len(raw)
            break
    while raw and raw[0] in _NOISE_LEAD:
        raw = raw[1:]
        start += 1
    changed = True
    while changed and raw:
        changed = False
        for w in _LEFT_TRAILING:
            if not raw.endswith(w):
                continue
            rest = raw[:-len(w)]
            if len(rest) >= 2 or rest in _PERSON_PRONOUNS:
                raw = rest
                changed = True
                break
    # 「小明不喜欢小红」：否定词不是人名的一部分，整条否定句不猜
    if raw and raw[-1] in "不没别未非":
        return None
    # 「灭霸的爸爸是灭建国」：左侧属格标记「的 / 之」不属于人名，剥掉
    while raw and raw[-1] in "的之" and len(raw) > 1:
        raw = raw[:-1]
        changed = True
    # 「灭建国经常打他的儿子」：紧邻触发词的是领属代词「他」，不是整段动宾短语。
    # 注意 raw 可能已经剥掉句尾副词（「小明最喜欢…」→ raw 只剩「小明最」再剥「最」），
    # 起点必须按剥完后的 raw 重算，不能再用触发词 pos 倒推（否则跨度错位成「最」）。
    for p in sorted(_PERSON_PRONOUNS, key=len, reverse=True):
        if raw.endswith(p) and len(raw) > len(p):
            start = start + len(raw) - len(p)
            raw = p
            break
    if len(raw) > 6:
        start = start + len(raw) - 6
        raw = raw[-6:]
    if not _valid_span(raw):
        return None
    # 末尾剥掉「的 / 之」或副词后，结束位置要跟着收回，否则实体跨度会多吞一个字
    return raw, start, start + len(raw)


def _clean_right(text: str, pos: int, ents: list[Entity], max_len: int = 10) -> tuple[str, int, int] | None:
    limit = min(len(text), pos + max_len)
    for e in ents:
        if e.start >= pos and e.start < limit and e.end > pos:
            limit = e.start
    end = pos
    while end < limit and _is_content(text[end]):
        end += 1
    raw = text[pos:end]
    if not raw:
        return None
    # 「妈妈很温柔」：右侧程度副词 + 形容词不是亲属称谓的尾实体
    if raw.startswith(("很", "非常", "十分", "特别", "太", "真", "挺", "比较",
                       "相当", "极其", "格外", "有点", "有些", "不", "没")):
        return None
    for i, ch in enumerate(raw):
        if ch in _CONJ and i >= 2:
            raw = raw[:i]
            end = pos + len(raw)
            break
    while raw and raw[0] in _NOISE_LEAD:
        raw = raw[1:]
        pos += 1
    while len(raw) > 2 and raw[0] in _RIGHT_LIGHT_VERBS:
        raw = raw[1:]
        pos += 1
    # 系词 / 称呼动词（是 / 为 / 叫）不是实体的一部分
    while len(raw) > 2 and raw[0] in "是为叫":
        raw = raw[1:]
        pos += 1
    while len(raw) > 2 and raw[-1] in _RIGHT_TRAIL:
        raw = raw[:-1]
        end -= 1
    if not _valid_span(raw):
        return None
    return raw, pos, pos + len(raw)


def _infer_type(span: str, allowed: tuple[str, ...], role: str) -> str | None:
    allowed = tuple(t for t in allowed if t in _BACKFILL_TYPES)
    if not allowed:
        return None
    if span in _PERSON_PRONOUNS and "PERSON" in allowed:
        return "PERSON"
    if len(allowed) == 1:
        # 单类型规则（如 fond 头只允许 PERSON）：允许形态启发式认不出但干净的短中文名
        # （灭霸 / 灭建国这类虚构角色），但不能把跨系词 / 副词片段硬造为人名
        # （「吃饭是我最」既超长又含「是」）。
        if allowed[0] == "PERSON" and not _looks_like_person(span):
            clean_short = (
                2 <= len(span) <= 4
                and not any(
                    ch in "的了着过地得和与及并又也还都就才而但却把被给让使向从对为于以之其该本这那各每是不没最更我你您他她它们"
                    for ch in span
                )
            )
            if not clean_short:
                return None
        return allowed[0]
    if "PERSON" in allowed and _looks_like_person(span):
        return "PERSON"
    if role == "tail" and "PRODUCT" in allowed:
        return "PRODUCT"
    for t in ("PERSON", "ORG", "LOC", "PRODUCT"):
        if t in allowed:
            return t
    return None


_CLAUSE_BREAKS = set("，,；;。！？!?；;\n")


def _same_clause(text: str, a: int, b: int) -> bool:
    lo, hi = (a, b) if a <= b else (b, a)
    return not any(ch in _CLAUSE_BREAKS for ch in text[lo:hi])


def _has_entity(
    ents: list[Entity], side: str, pos: int, window: int, text: str = ""
) -> bool:
    if side == "left":
        return any(
            e.end <= pos and pos - e.end <= window
            and _same_clause(text, e.end, pos)
            for e in ents
        )
    return any(
        e.start >= pos and e.start - pos <= window
        and _same_clause(text, pos, e.start)
        for e in ents
    )


def _sentence_index(start: int, sentences: list[Sentence]) -> int:
    for s in sentences:
        if s.start <= start < s.end:
            return s.index
    return sentences[-1].index if sentences else 0


def backfill_entities(
    text: str, sentences: list[Sentence], entities: list[Entity]
) -> tuple[list[Entity], list[Entity]]:
    """按触发词两侧缺失的实体类型回填未登录实体。

    返回 (新增实体, 被替换的旧实体)。旧实体若与回填结果重叠，说明它是分词
    把触发词首个字吃进名字的产物（如「熊二爱吃蜂蜜」切成「熊二爱/nr」再回填
    出「熊二」），应以回填结果为准把它丢弃，避免同一人物出现两个跨度。
    """
    occupied: list[Entity] = list(entities)
    added: list[Entity] = []
    dropped: list[Entity] = []

    def _accept(ent: Entity) -> None:
        for old in list(occupied):
            if old is ent:
                continue
            if old.start < ent.end and ent.start < old.end:
                occupied.remove(old)
                dropped.append(old)
        occupied.append(ent)
        added.append(ent)

    def _ensure(s0: int, s1: int, span: str, etype: str) -> Entity | None:
        """已有实体覆盖该片段就复用，不制造交叠；否则新建并登记。"""
        for old in list(occupied):
            if old.start < s1 and s0 < old.end:
                # jieba 把并列连词并进人名（「和小红」），丢掉这个错误跨度后重猜
                if (old.text and old.text[0] in "和与跟同"
                        and old.start == s0 - 1 and old.end == s1
                        and old.text != span):
                    occupied.remove(old)
                    dropped.append(old)
                    continue
                if (s0 <= old.start and old.end <= s1) or (old.start <= s0 and s1 <= old.end):
                    return old
                return None
        ent = Entity(s0, s1, span, etype, _BACKFILL_SCORE,
                     _BACKFILL_SOURCE, _sentence_index(s0, sentences))
        _accept(ent)
        return ent

    kin_rule = RELATION_MAP.get("kin")
    if kin_rule is not None:
        for m in _REVERSE_KIN_RE.finditer(text):
            for group, types in (("head", kin_rule.head_types),
                                 ("tail", kin_rule.tail_types)):
                s0, s1 = m.span(group)
                span = m.group(group)
                ent = _ensure(s0, s1, span, _infer_type(span, tuple(types), "head") or "")
                if ent is None:
                    continue
                if not ent.type or ent.type not in _BACKFILL_TYPES:
                    _accept(ent)

    # 社交称谓句式槽位：两侧未知人名猜成 PERSON
    social_rule = RELATION_MAP.get("social")
    if social_rule is not None:
        for regex in (_PAIR_SOCIAL_RE, _REV_SOCIAL_RE, _FWD_SOCIAL_RE):
            for m in regex.finditer(text):
                # 「小明是我最喜欢的老师」里的「我最喜欢」不是称谓对象，跳过整段，
                # 交给 copula 的喜好判断句处理
                if _CLEFT_PREFERENCE_RE.search(m.group(0)):
                    continue
                for group in ("a", "b"):
                    s0, s1 = m.span(group)
                    span = m.group(group)
                    _ensure(s0, s1, span, "PERSON")

    # 就读 / 工作：人物猜 PERSON，地点机构优先复用已有实体，否则按 ORG 猜
    if "study" in RELATION_MAP and "employ" in RELATION_MAP:
        for m in _SCHOOL_WORK_RE.finditer(text):
            ws, we = m.span("who")
            _ensure(ws, we, m.group("who"), "PERSON")
            ps, pe = m.span("place")
            place = m.group("place")
            act = m.group("act")
            etype = "ORG" if act in ("读书", "就读", "学习", "上学", "深造") else "ORG"
            _ensure(ps, pe, place, etype)

    occurrences: list[tuple[int, int, list]] = []
    for trig in TRIGGERS_BY_LENGTH:
        start = 0
        while True:
            idx = text.find(trig, start)
            if idx < 0:
                break
            occurrences.append((idx, idx + len(trig), TRIGGER_INDEX.get(trig, [])))
            start = idx + 1
    occurrences.sort(key=lambda x: (x[0], -(x[1] - x[0])))

    for ts, te, rules in occurrences:
        # 触发词落在已有实体内部（如「腾讯控股」里的「控股」）时跳过
        if any(e.start <= ts and te <= e.end for e in occupied):
            continue
        # 「猪猪侠是我最喜欢的英雄」：语序倒装，整句交给 copula 的喜好判断句，
        # 不按触发词左右回填（否则会把「我」当喜欢的人、「英雄」当被喜欢的物）
        if _in_cleft_preference(text, ts, te):
            continue
        for rule in rules:
            if not getattr(rule, "backfill", False):
                continue
            produced = False

            if _backfillable(rule.head_types) and not _has_entity(
                occupied, "left", ts, rule.window, text
            ):
                cand = _clean_left(text, ts, occupied)
                if cand:
                    span, s, e = cand
                    etype = _infer_type(span, tuple(rule.head_types), "head")
                    # 句子里前面已经有人物实体时，代词留给指代消解（「猪猪侠…他喜欢…」
                    # 要落到猪猪侠，而不是生成一个"他"的人名实体抢走头实体）
                    prior_person = any(
                        old.type == "PERSON" and old.end <= s for old in occupied
                    )
                    if etype and not (span in _PERSON_PRONOUNS and prior_person):
                        ent = Entity(s, e, span, etype, _BACKFILL_SCORE,
                                     _BACKFILL_SOURCE, _sentence_index(s, sentences))
                        _accept(ent)
                        produced = True
            if _backfillable(rule.tail_types) and not _has_entity(
                occupied, "right", te, rule.window, text
            ):
                cand = _clean_right(text, te, occupied)
                if cand:
                    span, s, e = cand
                    etype = _infer_type(span, tuple(rule.tail_types), "tail")
                    if etype:
                        ent = Entity(s, e, span, etype, _BACKFILL_SCORE,
                                     _BACKFILL_SOURCE, _sentence_index(s, sentences))
                        _accept(ent)
                        produced = True
            if produced:
                break
    return added, dropped


def _backfillable(types) -> bool:
    return any(t in _BACKFILL_TYPES for t in types)
