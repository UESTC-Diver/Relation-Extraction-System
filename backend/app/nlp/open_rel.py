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
   （机构后缀 → ORG，地名后缀 / ns 词性 → LOC，亲属称谓 / 小X / 姓氏 / 角色后缀
   → PERSON，其余普通名词 → CONCEPT），来源标记为 guess（= 低置信度猜测）。
   词性只用于排除明显不是实体/人物的词（副词、代词、时间词…），单字 / 多字
   普通名词允许当主语（「风掠过窗沿」→ 风 —掠过→ 窗沿，置信度 0.55）；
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
    "没有", "没", "不", "别", "好",
}
# 能愿 / 助动词：真实谓词在其后（"想买"的「买」才是谓词）
_AUX_VERBS = {"想", "要", "会", "能", "可以", "准备", "打算", "希望", "开始",
              "继续", "喜欢", "爱", "试图", "争取", "决定"}
# 高频单字及物动词：jieba 会把「踢足球」并成一个名词、「看书」并成一个动词，
# 用它们把动词 + 宾语拆开；只收单字及物动作，避免把「游泳 / 工作」拆坏
_SVO_VERBS = set(
    "吃喝看写画唱买读听踢打玩送拿做修借还带养种穿开找骑拍弹拉吹剪洗刷搬抬推抱背"
)
# 动词左侧可剥离的副词 / 助词（按长度优先）
_LEFT_TRIM = (
    "非常", "特别", "十分", "总是", "经常", "已经", "曾经", "正在", "一直",
    "一起", "马上", "立刻", "刚刚", "偶然", "突然", "也", "都", "还", "又",
    "就", "才", "很", "太", "最", "更", "不", "没", "别", "曾", "均", "只",
    "常", "再", "先", "总", "挺", "较", "比较", "有点", "有些", "准备",
    "已", "正", "刚", "将", "快要",
    "打算", "希望", "想要", "想", "要",
    "可以", "能够", "愿意", "应该", "应当", "必须", "需要", "敢", "会", "能",
)
# 句首时间状语（「昨天小明去了北京」）不属于主语
_LEFT_TIME_WORDS = (
    "昨天", "今天", "明天", "前天", "后天", "昨晚", "今晚", "明晚",
    "早上", "上午", "中午", "下午", "晚上", "凌晨", "清晨", "傍晚",
    "今年", "去年", "明年", "前年", "每天", "天天", "平时", "刚才",
    "刚刚", "近日", "目前", "现在", "当时", "如今",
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


_POS_CACHE: dict[str, str] = {}
# 叠字副词：jieba 有时把它们标成 nr（「静静」），单靠词性会被误当人名。
_REDUP_ADVERBS = {
    "慢慢", "悄悄", "渐渐", "默默", "静静", "轻轻", "缓缓", "匆匆", "常常", "刚刚",
    "偷偷", "紧紧", "深深", "远远", "高高", "大大", "小小", "好好", "多多",
    "久久", "时时", "处处", "人人", "个个", "天天", "年年", "月月", "日日", "夜夜",
    "次次", "点点", "丝丝", "缕缕", "阵阵", "声声", "步步", "层层", "片片", "朵朵",
    "微微", "稍稍", "略略", "纷纷", "通通", "统统", "仅仅", "偏偏", "恰恰",
    "明明", "暗暗", "徐徐", "沉沉", "暖暖", "冷冷", "淡淡", "浓浓",
}
# 这些词性是明确的虚词 / 非名词类，不可能是人名（v 保留：如「灭霸」被标成 v）
_NON_PERSON_FLAGS = set("dupcrtmqyfbeoaz")


def _pos_flag(span: str) -> str:
    """整词 span 的 jieba 词性（只认整词一个 token；切碎的返回空串）。

    懒加载并缓存：open_rel 每条分句都会问一次，重复调用不能反复跑词典。
    """
    if span in _POS_CACHE:
        return _POS_CACHE[span]
    flag = ""
    if span:
        try:
            import jieba.posseg as pseg

            parts = [(w, f) for w, f in pseg.lcut(span) if w.strip()]
            if len(parts) == 1 and parts[0][0] == span:
                flag = parts[0][1]
        except Exception:  # noqa: BLE001 - 词性不可用时退化为纯形态规则
            flag = ""
    _POS_CACHE[span] = flag
    return flag


def _looks_person(span: str) -> bool:
    """轻量人名形态启发式；长词更容易是普通名词，长度上限压到 3（复姓 4）。"""
    if not 2 <= len(span) <= 4:
        return False
    if span in _REDUP_ADVERBS:
        return False
    flag = _pos_flag(span)
    # 副词 / 代词 / 时间词 / 量词等直接排除（「慢慢」「明明」不再当人名）。
    if flag and flag[0] in _NON_PERSON_FLAGS:
        return False
    if span[0] in "小老阿" and 2 <= len(span) <= 3:
        return True
    if span.endswith(_PERSON_SUFFIX) and len(span) <= 3:
        return True
    if len(span) == 2 and span[0] == span[1]:
        # 叠字只有在词性是名词类时才算人名（「丽丽」nr，「萌萌」被切成两个动词）
        return flag.startswith("n")
    if len(span) == 2 and span[0] in PERSON_SURNAMES:
        return True
    if len(span) == 3 and (span[:2] in COMPOUND_SURNAMES or span[0] in PERSON_SURNAMES):
        return True
    if len(span) == 4 and span[:2] in COMPOUND_SURNAMES:
        return True
    return False


def _is_bare_noun(span: str) -> bool:
    """整词普通名词（jieba 单个名词 token），用于未知名词的宽松猜主语。"""
    flag = _pos_flag(span)
    return flag in ("n", "nz", "ns", "nr", "s")


# 常见抽象 / 自然名词：猜类型时落到「概念」而不是「产品技术」。
# 只影响 open_rel 的未登录词猜测（source=guess），不改词典 / 已识别实体。
_CONCEPT_WORDS = {
    "风", "雨", "雪", "云", "雾", "霜", "雷", "电", "阳光", "月光", "光", "影",
    "声音", "气味", "味道", "温度", "暖意", "寒意", "光景", "风景", "景色",
    "心情", "感觉", "情绪", "感受", "目标", "梦想", "理想", "希望", "答案",
    "问题", "道理", "意义", "价值", "时间", "空间", "速度", "力量", "生命",
    "生活", "世界", "自然", "回忆", "记忆", "故事", "未来", "幸福", "快乐",
    "自由", "勇气", "习惯", "文化", "艺术", "音乐", "文学", "思想", "精神",
    "命运", "路", "道路", "山路", "小路", "大路", "远方", "窗沿", "窗外",
}


def _guess_type(span: str, role: str) -> str:
    flag = _pos_flag(span)
    if span.endswith(_ORG_SUFFIX):
        return "ORG"
    if flag == "ns":
        return "LOC"
    if span.endswith(_LOC_SUFFIX) and flag != "n":
        return "LOC"
    if span in KIN_TERMS:
        return "PERSON"
    if _looks_person(span):
        return "PERSON"
    # 未登录名词：自然 / 抽象名词与处所词猜「概念」，其余保持旧的「产品技术」约定
    if flag == "s" or span in _CONCEPT_WORDS:
        return "CONCEPT"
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
    if _looks_person(span):
        return True
    # 单个整词普通名词：允许它当开放谓词的主语（「风掠过窗沿」→ 风）。
    # 只认整词，不认带介词 / 状语的长片段，所以「小鸟在树上」这类仍会被挡住；
    # 「公司总部」这类泛称机构短语也不当主语（否则新闻句会多出「公司总部 —位于→ 上海」）。
    if span.endswith(("总部", "方面", "情况", "问题", "业务", "行业", "企业", "公司", "集团")):
        return False
    return _is_bare_noun(span)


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
    # 带「的 / 地 / 得」的片段是名词短语不是实体：「脚下的路」「他的爸爸」
    # 旧版会把「脚下的路」当 LOC 猜出来，现在直接拒绝。
    if any(ch in span for ch in "的地得"):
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
        for w in _LEFT_TIME_WORDS:
            if raw.startswith(w) and len(raw) - len(w) >= 1:
                raw = raw[len(w):]
                changed = True
                break
        if changed:
            continue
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
        # 三元组里的实体偏移是句内相对偏移，与分句的句内跨度直接比较。
        # 头或尾任一实体落在本分句内，都说明本分句已经被这条关系覆盖：
        # 只查头实体会让「他住在北京」在触发词已抽到后又被兜底抽成「住」。
        for ent in (getattr(t, "head", None), getattr(t, "tail", None)):
            if ent is None:
                continue
            if ent.start < ce and cs < ent.end:
                return True
    return False


_SUBJECT_PRONOUNS = {
    "我", "你", "您", "他", "她", "它", "我们", "你们", "他们", "她们", "它们",
    "咱们", "大家", "自己",
}
_THIRD_PERSON = {"他", "她", "它", "他们", "她们", "它们"}


def _voice_clause(clause: list[Token], text: str):
    """识别「A 把 B + 动词」「B 被 A + 动词」并返回 (头/尾跨度与动词)。

    返回 (head_span, tail_span, verb_text)，跨度均为相对句子的 (start, end, text)；
    不构成完整把/被结构时返回 None。主语 / 宾语仍走与开放谓词相同的实体猜测。
    """
    prep_idx = -1
    prep = ""
    for i, t in enumerate(clause):
        if t.text in ("把", "被"):
            prep_idx, prep = i, t.text
            break
    if prep_idx < 0:
        return None
    ptok = clause[prep_idx]
    vidx = -1
    for i in range(prep_idx + 1, len(clause)):
        t = clause[i]
        if t.text in _BAD_VERBS or t.text in _AUX_VERBS or not _is_content(t.text):
            continue
        if t.flag != "v":
            continue
        # 「灭霸/v 打败/v」：前一个 v 其实是被切开的专名，跳过取后一个真动词
        if (i + 1 < len(clause) and clause[i + 1].flag == "v"
                and clause[i + 1].start == t.end
                and clause[i + 1].text not in _BAD_VERBS):
            continue
        vidx = i
        break
    if vidx < 0:
        return None
    vtok = clause[vidx]
    clause_start = clause[0].start
    before = text[clause_start:ptok.start]
    between = text[ptok.end:vtok.start]
    raw_head = before if prep == "把" else between
    raw_tail = between if prep == "把" else before
    head_lo = clause_start if prep == "把" else ptok.end
    tail_lo = ptok.end if prep == "把" else clause_start

    def _clean(raw: str, lo: int):
        stripped = raw.strip()
        if not stripped:
            return None
        lead = raw.find(stripped)
        span = _clean_left(stripped)
        if not span or not _valid_span(span, 2):
            return None
        idx = stripped.find(span)
        if idx < 0:
            return None
        return (lo + lead + idx, lo + lead + idx + len(span), span)

    head_span = _clean(raw_head, head_lo)
    tail_span = _clean(raw_tail, tail_lo)
    if head_span is None or tail_span is None:
        return None
    if head_span[0] == tail_span[0] and head_span[1] == tail_span[1]:
        return None
    return head_span, tail_span, vtok.text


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
            # 语义有效性：疑问句 / 否定句不产出开放谓词关系（与 attr / copula /
            # 模型通道同口径）。「丽江的树真美吗」「丽江的树不美啊」这类分句即使
            # 含地名实体，也不该猜出「丽江 —action→ 真美吗」。
            raw_clause = text[c_start:c_end]
            probe = raw_clause.replace("非常", "").replace("特别", "")
            # 「……的时候」是时间状语从句后缀，剥掉后再取动宾（「风掠过窗沿的时候」）
            if raw_clause.endswith("的时候") and len(raw_clause) > 6:
                c_end -= 3
            if (
                raw_clause.endswith(("吗", "呢", "？", "?", "吧"))
                or "？" in raw_clause or "?" in raw_clause
                or any(w in raw_clause for w in ("是否", "是不是", "有没有", "能不能", "会不会"))
                or any(w in probe for w in ("不", "没", "别", "未", "莫"))
            ):
                continue
            # 把字句 / 被字句：先按语态还原「施事 + 动词 + 受事」，再走实体猜测
            voice = _voice_clause(clause, text)
            if voice is not None:
                (hs, he, hspan), (ts, te, tspan), vtext = voice
                head = resolve(hs, he, hspan, "head")
                tail = resolve(ts, te, tspan, "tail")
                if head is not None and tail is not None and head is not tail:
                    last_subject = head
                    rules = TRIGGER_INDEX.get(vtext, [])
                    if rules:
                        vrule = rules[0]
                        for r in rules:
                            if r.accepts(head.type, tail.type):
                                vrule = r
                                break
                        vkey, vlabel = vrule.key, vrule.label
                    else:
                        vkey, vlabel = OPEN_KEY, vtext
                    relations.append({
                        "head": head, "tail": tail, "key": vkey,
                        "relation_label": vlabel, "confidence": OPEN_CONFIDENCE,
                        "trigger": vtext, "rule_base": "open",
                        "evidence": text, "sentence_index": sent.index,
                        "score_parts": {
                            "base": OPEN_CONFIDENCE, "distance_penalty": 0.0,
                            "adjust": 0.0,
                        },
                        "matched_template": "",
                    })
                continue
            verb = _find_verb(clause)
            verb_text = ""
            verb_start = verb_end = 0
            fused_used = False
            measure = False
            if verb is not None:
                verb_text = verb.text
                verb_start, verb_end = verb.start, verb.end
                # 「跑得很快」是动补结构，不是「跑 + 很快」的动宾关系
                if text[verb_end:c_end].lstrip().startswith("得"):
                    continue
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
            # 单字普通名词主语（「风掠过窗沿」的「风」）按 1 字下限放行，其余仍要求 2 字
            min_left = 1 if _is_bare_noun(left) else 2
            if not pronoun_subject and not _valid_span(left, min_left):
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
            lspan = _find_span(text, left, c_start)
            if lspan is None:
                continue
            ls, le = lspan
            if pronoun_subject:
                # 第三人称优先承接上文人物；我 / 你 / 我们等直接以代词本身为实体
                if last_subject is not None and left in _THIRD_PERSON:
                    head = last_subject
                else:
                    head = resolve(ls, le, left, "head", "PERSON")
            else:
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
