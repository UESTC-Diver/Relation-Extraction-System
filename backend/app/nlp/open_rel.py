# -*- coding: utf-8 -*-
"""开放谓词兜底：没有命中任何已登记关系时，按「主语 + 动词 + 宾语」猜一条关系。

为什么需要它
------------
内置关系是按「语义家族」列举的（收购 / 投资 / 喜欢 / 亲属…），但自然语言里
的动词是开放集合：讨厌、害怕、踢、画、唱、参加……逐个补触发词永远补不完，
这就是「穷举不可能」的根源。

做法
----
只对**现有规则一条关系都没抽出来的句子**启用，避免干扰高置信度结果：
1. 用 jieba 词性找出句中的主要动词（排除 是 / 为 / 系 等系词与能愿动词）；
2. 动词左侧清理副词、助词得到主语片段，右侧清理「了 / 数量短语 / 书名号 /
   双宾间宾」得到宾语片段；
3. 主语必须像实体（已有实体 / 人物形态 / 机构地名后缀 / 这那该此开头），
   否则视为名词短语片段不抽取（防止把「全年营业收入」拆成主语）；
4. 片段若与已有实体重合就复用已有实体，否则按轻量形态启发式猜类型
   （机构后缀 → ORG，地名后缀 → LOC，小X / 姓氏 / 角色后缀 → PERSON，
   其余 → PRODUCT），来源标记为 guess；
5. 关系 key：动词若本来就在触发词表里（如「位于」），直接用对应的内置关系
   （也顺手补回因实体类型不匹配漏掉的句子）；否则 key=`action`，标签直接用
   句中的动词（「讨厌」「踢」「写」…），关系名由句子自己给出，不靠词典登记。

置信度上限刻意压到 0.55，一眼能看出是猜测结果；若以后接入了统计模型，
这一层就是天然的降级兜底。
"""

from __future__ import annotations

import re

from .entity import Entity
from .lexicon import (
    COMPOUND_SURNAMES,
    KIN_TERMS,
    PERSON_SURNAMES,
    RELATION_MAP,
    SOCIAL_ROLES,
    TRIGGER_INDEX,
)
from .tokenizer import Sentence, Token, tokenize

GUESS_SCORE = 55
GUESS_SOURCE = "guess"
OPEN_KEY = "action"
OPEN_CONFIDENCE = 0.55

_PUNCT = set("，。；！？,.!?;：:、（）()《》“”\"'‘’【】[]{}<> \t\r\n—…·")
_CLAUSE_END = set("，。；！？,.!?;：:")
# 不能当谓词的系词 / 能愿动词 / 介词性动词
_BAD_VERBS = {
    "是", "为", "系", "乃", "即", "会", "能", "能够", "可以", "可", "要", "想要",
    "应该", "应当", "必须", "可能", "愿意", "敢", "需要", "值得", "被", "把",
    "让", "使", "令", "给", "向", "对", "跟", "由", "从", "在", "于", "以",
    "将", "已", "已经", "正在", "着", "了", "过", "的", "地", "得",
    "没有", "没", "不", "别", "好", "来", "去",
}
# 能愿 / 助动词：真实谓词在其后（"想买"的「买」才是谓词）
_AUX_VERBS = {"想", "要", "会", "能", "可以", "准备", "打算", "希望", "开始",
              "继续", "喜欢", "爱", "试图", "争取", "决定"}
# 高频单字及物动词：jieba 会把「踢足球」并成一个名词、「看书」并成一个动词，
# 用它们把动词 + 宾语拆开；只收单字及物动作，避免把「游泳 / 工作」拆坏
_SVO_VERBS = set(
    "吃喝看写画唱买读听踢打玩送拿做学教修借还带养种穿开找骑拍弹拉吹剪洗刷搬抬推抱背"
)
# 动词左侧可剥离的副词 / 助词（按长度优先）
_LEFT_TRIM = (
    "非常", "特别", "十分", "总是", "经常", "已经", "曾经", "正在", "一直",
    "一起", "马上", "立刻", "刚刚", "偶然", "突然", "也", "都", "还", "又",
    "就", "才", "很", "太", "最", "更", "不", "没", "别", "曾", "均", "只",
    "常", "再", "先", "总", "挺", "较", "比较", "有点", "有些", "准备",
    "已", "正", "刚", "将", "快要",
    "打算", "希望", "想要", "想", "要",
)
_RIGHT_LEAD_PARTICLES = "了着过得地"
_RIGHT_LEAD_PREP = set("给对向跟和与为替由被把将")
_MEASURE = "个只条张本辆件束封首幅位名台部家间朵棵双对群批套座份支根块把杯碗盘"
_NUM = "零一二三四五六七八九十百千万两几0123456789"
_LEFT_CONJ = set("和与及跟同、")
# 分句开头的连词 / 连接成分，不属于主语
_LEFT_LEAD = (
    "然后", "接着", "于是", "随后", "后来", "此后", "因此", "所以", "但是",
    "不过", "而且", "并且", "另外", "此外", "同时", "最后", "最终", "首先",
    "其次", "然而", "可是", "结果", "接下来", "再然后", "之后",
)
# 高频动词：单字动词后紧跟专名时，这些是真正的动词（「去北京」不能并成名字）
_COMMON_VERBS = set(
    "去来去到吃喝看写说买卖走跑飞开做给拿送打找坐站住问回答叫想要会能可以"
    "让使把被给对向从往进出过还回上下起成变作为有在是"
)
_KIN_SOCIAL = tuple(sorted(KIN_TERMS + SOCIAL_ROLES, key=len, reverse=True))
# 「他的儿子-灭霸 / 她的老师李芳」：领属代词 + 称谓 + 同位语名字
_POSSESSIVE_RE = re.compile(
    r"^(?:他们|她们|它们|他|她|它)的(?P<rel>" + "|".join(_KIN_SOCIAL) + r")"
    r"[-—–:：]?(?P<name>[\u4e00-\u9fff]{2,4})$"
)
_INNER_MEASURE_RE = re.compile(
    r"^([\u4e00-\u9fff]{2,4}?)[" + _NUM + r"]+[" + _MEASURE + r"]"
)

_PERSON_SUFFIX = (
    "公主", "王子", "超人", "队长", "大侠", "侠客", "魔王", "侠", "王",
    "狼", "羊", "猫", "兔", "熊", "龙", "狐", "鹰", "仙子",
    "博士", "教授", "先生", "女士", "医生", "大夫", "老师", "律师", "校长",
    "院长", "经理", "总监", "总裁", "董事长", "将军", "大师", "冠军", "作家",
    "画家", "歌手", "演员", "导演", "记者", "专家", "院士", "船长", "机长",
)
_ORG_SUFFIX = (
    "公司", "集团", "大学", "学院", "银行", "医院", "学校", "法院", "政府",
    "协会", "组织", "团队", "部门", "委员会", "中心", "研究所", "实验室",
    "餐厅", "酒店", "超市", "商店", "工厂", "俱乐部", "基金会", "出版社",
)
_LOC_SUFFIX = (
    "省", "市", "区", "县", "镇", "村", "州", "国", "街", "路", "巷",
    "山", "河", "湖", "海", "岛", "沙漠", "平原", "高原",
)
_PRONOUNS = {
    "我们", "他们", "她们", "它们", "大家", "人们", "自己", "对方", "双方",
    "这", "那", "其", "它", "他", "她", "我", "你", "您", "谁", "什么",
    "这个", "那个", "这些", "那些", "这里", "那里", "这样", "那样",
    "今天", "明天", "昨天", "现在", "目前", "当时", "刚才", "近日",
}


def _looks_person(span: str) -> bool:
    """轻量人名形态启发式；长词更容易是普通名词，长度上限压到 3（复姓 4）。"""
    if not 2 <= len(span) <= 4:
        return False
    if span[0] in "小老阿" and 2 <= len(span) <= 3:
        return True
    if span.endswith(_PERSON_SUFFIX) and len(span) <= 3:
        return True
    if len(span) == 2 and span[0] == span[1]:
        return True
    if len(span) == 2 and span[0] in PERSON_SURNAMES:
        return True
    if len(span) == 3 and (span[:2] in COMPOUND_SURNAMES or span[0] in PERSON_SURNAMES):
        return True
    if len(span) == 4 and span[:2] in COMPOUND_SURNAMES:
        return True
    return False


def _guess_type(span: str, role: str) -> str:
    if span.endswith(_ORG_SUFFIX):
        return "ORG"
    if span.endswith(_LOC_SUFFIX):
        return "LOC"
    if _looks_person(span):
        return "PERSON"
    return "PRODUCT"


def _plausible_subject(span: str) -> bool:
    """猜测主语是否像完整实体；挡住「全年营业」这类分词碎片与零主语片段。"""
    # 时间 / 处所状语不是主语（「目前在全国拥有…」「昨天在公司开会」）
    if span.startswith(("目前", "现在", "当前", "如今", "近日", "日前", "今年", "去年",
                        "明年", "当时", "同时", "近日", "过往")):
        return False
    if span[0] in "在于从向对为把被给和与及跟同除自沿":
        return False
    if span in ("全国", "我国", "该国", "各国", "全球", "全世界", "当地", "各地"):
        return False
    if span.startswith(("这", "那")) and len(span) >= 2:
        return True
    if span.endswith(_ORG_SUFFIX) or span.endswith(_LOC_SUFFIX):
        return True
    return _looks_person(span)


def _is_content(ch: str) -> bool:
    return ch not in _PUNCT and (ch.isalnum() or "\u4e00" <= ch <= "\u9fff")


def _valid_span(span: str, min_len: int = 2) -> bool:
    if not min_len <= len(span) <= 8:
        return False
    if span in _PRONOUNS or span in _BAD_VERBS:
        return False
    if any(ch in _PUNCT for ch in span):
        return False
    if any(ch in _LEFT_CONJ for ch in span):
        return False
    return all(_is_content(ch) for ch in span)


def _clean_left(raw: str) -> str:
    raw = raw.strip()
    changed = True
    while changed and raw:
        changed = False
        for w in _LEFT_TRIM:
            # 允许剥到只剩一个代词（「他经常」→「他」），交给主语链处理
            if raw.endswith(w) and len(raw) - len(w) >= 1:
                raw = raw[:-len(w)]
                changed = True
                break
    while raw and raw[-1] in "的了着过地得":
        raw = raw[:-1]
    changed = True
    while changed:
        changed = False
        for w in _LEFT_LEAD:
            if raw.startswith(w) and len(raw) - len(w) >= 2:
                raw = raw[len(w):]
                changed = True
                break
    for ch in _LEFT_CONJ:
        if raw.startswith(ch) and len(raw) > 2:
            raw = raw[1:]
            break
    return raw


def _clean_right(raw: str) -> tuple[str, bool]:
    """返回 (清理后的宾语片段, 是否剥过数量短语)。"""
    raw = raw.strip()
    while raw and raw[0] in _RIGHT_LEAD_PARTICLES:
        raw = raw[1:]
    if raw and raw[0] in _RIGHT_LEAD_PREP:
        return "", False
    measure = False
    # 数量短语：一辆汽车 / 一幅画 / 一束花 / 三个苹果
    if raw and raw[0] in _NUM:
        i = 0
        while i < len(raw) and raw[i] in _NUM:
            i += 1
        if i < len(raw) and raw[i] in _MEASURE:
            raw = raw[i + 1:]
            measure = True
    else:
        # 双宾句剥掉间宾：「送给小红一束花」→ 小红（先取接受者）
        m = _INNER_MEASURE_RE.match(raw)
        if m:
            raw = m.group(1)
            measure = True
    raw = raw.lstrip("《〈“\"'‘「『")
    raw = raw.rstrip("》〉”\"'’」』")
    while raw and raw[-1] in "的了着过":
        raw = raw[:-1]
    return raw, measure


def _clauses(tokens: list[Token]) -> list[list[Token]]:
    """只按分句标点断句；书名号 / 引号留在分句里，削边时再剥掉。"""
    out: list[list[Token]] = []
    cur: list[Token] = []
    for t in tokens:
        if t.text in _CLAUSE_END or any(ch in _CLAUSE_END for ch in t.text):
            if cur:
                out.append(cur)
                cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    return out


def _is_name_glued(clause: list[Token], idx: int) -> bool:
    """单字动词 + 紧邻专名（「灭/v 建国/ns」）其实是人名被切开，不是动词。"""
    t = clause[idx]
    if len(t.text) != 1 or t.text in _COMMON_VERBS:
        return False
    if idx + 1 >= len(clause):
        return False
    nxt = clause[idx + 1]
    if nxt.start != t.end or len(t.text + nxt.text) > 4:
        return False
    return nxt.flag == "ns" or nxt.flag.startswith("nr") or nxt.flag in ("nz", "nt")


def _find_verb(clause: list[Token]) -> Token | None:
    """取分句里第一个实义动词（跳过系词 / 能愿动词 / 被切开的专名前缀）。"""
    for idx, t in enumerate(clause):
        if t.text in _BAD_VERBS or not _is_content(t.text):
            continue
        if t.text in _AUX_VERBS:
            continue
        if t.flag != "v":
            continue
        if _is_name_glued(clause, idx):
            continue
        return t
    return None


def _fused_verb(clause: list[Token]) -> tuple[Token, str, str] | None:
    """识别「踢足球」「看书」这类被 jieba 并成一个词的 动词+宾语。"""
    for t in clause:
        if len(t.text) < 2 or t.flag in ("w", "x", "m", "q", "ul", "uj", "p", "c", "d", "r"):
            continue
        if t.text[0] in _SVO_VERBS and t.text[1:] and t.text[1:] not in _BAD_VERBS:
            return t, t.text[0], t.text[1:]
    return None


def _clause_covered(triples: list, cs: int, ce: int) -> bool:
    """分句内是否已有关系：按已有三元组头 / 尾实体的绝对跨度判断。

    之前按 `sentence_index` 整句判断，而中文逗号不切句，导致「前半句已有关系、
    后半句就永远跳过兜底」。现在以分句为单位，每个没有关系的分句各自兜底。
    """
    for t in triples:
        head = getattr(t, "head", None)
        if head is None:
            continue
        st, en = head.start, head.end
        # 三元组里的实体偏移是句内相对偏移，与分句的句内跨度直接比较。
        # 只看头实体：否则上一分句主语、本分句宾语拼出的跨分句关系会误判本分句已覆盖。
        if st < ce and cs < en:
            return True
    return False


_SUBJECT_PRONOUNS = {"他", "她", "它", "他们", "她们", "它们"}


def _shift_entity(ent: Entity, base: int, sent_index: int) -> Entity:
    """把三元组里的句内相对实体转成绝对偏移，供兜底关系复用。"""
    return Entity(
        base + ent.start, base + ent.end, ent.text, ent.type,
        getattr(ent, "score", 70), getattr(ent, "source", "coref"),
        sent_index, getattr(ent, "id", ""),
    )


def open_extract(
    sentences: list[Sentence],
    entities: list[Entity],
    existing: list = (),
) -> tuple[list[Entity], list[dict]]:
    """对没有命中任何关系的**分句**做开放谓词猜测。

    返回 (新增实体[绝对偏移], 关系字典列表)。关系字典里的 head / tail 是
    绝对偏移的 Entity 对象（已有实体或新增实体），key / relation_label /
    confidence 等字段由流水线转成 Triple。
    """
    existing_triples = list(existing)
    new_entities: list[Entity] = []
    relations: list[dict] = []

    for sent in sentences:
        text = sent.text
        if not text.strip():
            continue
        base = sent.start
        tokens = tokenize(text)
        sent_triples = [
            t for t in existing_triples
            if getattr(t, "sentence_index", sent.index) == sent.index
        ]
        existing = [
            e for e in entities
            if sent.start <= e.start < sent.end
        ]
        by_span: dict[tuple[int, int], Entity] = {
            (e.start - base, e.end - base): e for e in existing
        }
        guessed: dict[tuple[int, int], Entity] = {}
        last_subject: Entity | None = None

        def resolve(
            s: int, e: int, span: str, role: str, hint: str | None = None
        ) -> Entity | None:
            key = (s, e)
            if key in by_span:
                return by_span[key]
            if key in guessed:
                return guessed[key]
            # 候选片段包含已有实体（或反之）时复用已有实体（如「腾讯公司」里的「腾讯」）；
            # 只有部分交叉的重叠才放弃，避免制造交叠跨度。
            for ent in existing:
                es, ee = ent.start - base, ent.end - base
                if es < e and s < ee:
                    if (s <= es and ee <= e) or (es <= s and e <= ee):
                        return ent
                    return None
            for ent in guessed.values():
                es, ee = ent.start - base, ent.end - base
                if es < e and s < ee:
                    if (s <= es and ee <= e) or (es <= s and e <= ee):
                        return ent
                    return None
            etype = hint or _guess_type(span, role)
            ent = Entity(base + s, base + e, span, etype, GUESS_SCORE,
                         GUESS_SOURCE, sent.index)
            guessed[key] = ent
            new_entities.append(ent)
            return ent

        for clause in _clauses(tokens):
            c_start = clause[0].start
            c_end = clause[-1].end
            # 前面分句出现过的人物里取最近提到的一个，作为后面「他 / 她」的先行词
            # （「灭霸的爸爸是猪猪侠，他喜欢…」取猪猪侠；「张三的儿子是张小明，他…」取张小明）
            before = [
                e for e in [*existing, *new_entities]
                if e.type == "PERSON" and e.end <= base + c_start
            ]
            if before:
                last_subject = max(before, key=lambda e: e.start)
            if _clause_covered(sent_triples, c_start, c_end):
                continue
            verb = _find_verb(clause)
            verb_text = ""
            verb_start = verb_end = 0
            fused_used = False
            measure = False
            if verb is not None:
                verb_text = verb.text
                verb_start, verb_end = verb.start, verb.end
                left = _clean_left(text[c_start:verb_start])
                right, measure = _clean_right(text[verb_end:c_end])
                if not right:
                    fused = _fused_verb(clause)
                    if fused is not None and fused[0] is verb:
                        _, vtext, _ = fused
                        fused_used = True
                        verb_text = vtext
                        verb_start, verb_end = verb.start, verb.start + 1
                        left = _clean_left(text[c_start:verb_start])
                        right, measure = _clean_right(text[verb_end:c_end])
            else:
                fused = _fused_verb(clause)
                if fused is None:
                    continue
                tok, vtext, _ = fused
                fused_used = True
                verb_text, verb_start, verb_end = vtext, tok.start, tok.start + 1
                left = _clean_left(text[c_start:verb_start])
                right, measure = _clean_right(text[verb_end:c_end])

            pronoun_subject = left in _SUBJECT_PRONOUNS
            if pronoun_subject:
                if last_subject is None:
                    continue
            elif not _valid_span(left, 2):
                continue

            # 「他的儿子-灭霸」：领属称谓短语 + 同位语名字
            poss = _POSSESSIVE_RE.match(right) if right else None
            possess_rel = poss.group("rel") if poss else ""
            possess_name = poss.group("name") if poss else ""
            check_right = possess_name or right
            # 宾语至少 2 字；1 字宾语只在「数量短语剥离 / 融合词拆分 / 名词单字」时接受
            noun_single = len(check_right) == 1 and any(
                t.text == check_right and t.flag.startswith("n") for t in clause
            )
            if not _valid_span(check_right, 1 if (measure or fused_used or noun_single) else 2):
                continue
            if possess_name:
                ridx = text.rfind(possess_name, verb_end, c_end)
                rspan = (ridx, ridx + len(possess_name)) if ridx >= 0 else None
            else:
                rspan = _find_span(text, right, verb_end)
            if rspan is None:
                continue
            rs, re_ = rspan
            tail_hint = "PERSON" if possess_name else None
            tail = resolve(rs, re_, check_right, "tail", tail_hint)
            if tail is None:
                continue
            if pronoun_subject:
                head = last_subject
            else:
                lspan = _find_span(text, left, c_start)
                if lspan is None:
                    continue
                ls, le = lspan
                if ls == rs and le == re_:
                    continue
                head_hint = (
                    "PERSON" if possess_rel and poss and poss.group(0)[0] in "他她" else None
                )
                # 主语像实体（已有实体、人物形态、机构地名后缀、这那开头）；
                # 「他的<称谓>」已暗示主语是人，可放宽形态启发式。
                if ((ls, le) not in by_span and head_hint is None
                        and not _plausible_subject(left)):
                    continue
                head = resolve(ls, le, left, "head", head_hint)
            if head is None or tail is None or head is tail:
                continue
            last_subject = head

            rules = TRIGGER_INDEX.get(verb_text, [])
            if rules:
                rule = rules[0]
                for r in rules:
                    if r.accepts(head.type, tail.type):
                        rule = r
                        break
                key, label = rule.key, rule.label
            else:
                key, label = OPEN_KEY, verb_text

            relations.append({
                "head": head, "tail": tail, "key": key,
                "relation_label": label, "confidence": OPEN_CONFIDENCE,
                "trigger": verb_text, "rule_base": "open",
                "evidence": text, "sentence_index": sent.index,
                "score_parts": {
                    "base": OPEN_CONFIDENCE, "distance_penalty": 0.0, "adjust": 0.0,
                },
                "matched_template": "",
            })
            # 「打他的儿子-灭霸」同时给出 他 -> 灭霸 的亲属 / 社交关系
            if possess_rel and possess_name:
                rel_key = "kin" if possess_rel in KIN_TERMS else "social"
                rel_rule = RELATION_MAP.get(rel_key)
                if rel_rule is not None and head.text != tail.text:
                    relations.append({
                        "head": head, "tail": tail, "key": rel_key,
                        "relation_label": rel_rule.label,
                        "confidence": OPEN_CONFIDENCE,
                        "trigger": possess_rel, "rule_base": "open",
                        "evidence": text, "sentence_index": sent.index,
                        "score_parts": {
                            "base": OPEN_CONFIDENCE, "distance_penalty": 0.0,
                            "adjust": 0.0,
                        },
                        "matched_template": "",
                    })
    return new_entities, relations


def _find_span(text: str, sub: str, start: int) -> tuple[int, int] | None:
    idx = text.find(sub, start)
    if idx < 0:
        return None
    return idx, idx + len(sub)
