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
4. 文艺 / 口语常见变体：程度副词扩到「越来越 / 有点 / 愈发 / 越发 / 无比…」，
   形容词后可带「了 / 的 / 起来 / 了起来 / 极了」；无程度副词时按封闭词表 +
   叠词（AA / ABB / AABB）支持「夜色温柔」「生活明朗，万物可爱」「心里暖暖的」；
   问候 / 祝福片段（「生日快乐」「老师好」）与「很漂亮」这类缺主语片段仍 0 输出；
5. 否定（不 / 没 / 别 / 未）、疑问（吗 / 呢 / ？）不猜；形容词谓语不冒充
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
    "越来越|有点儿|有点|非常|十分|特别|比较|相当|极其|格外|多么|真的|"
    "愈发|越发|尤为|无比|着实|实在|简直|真是|渐渐|略微|稍微|"
    "挺|太|真|很|(?<![恰正只刚])好|超|最|更"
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
    "只要", "只有", "要是", "若是", "还要", "就要", "虽然", "尽管", "如果",
    "假如", "就算", "即使", "哪怕", "不过", "另外", "于是",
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
    "恰好", "刚好", "也许", "或许", "大概", "应该", "必须", "需要", "想要",
}
_PLACE_LEADS = ("这里", "那里", "这儿", "那儿", "这边", "那边")
_BAD_ADJ_CHARS = set("不没吗呢吧啊呀哦啦了吗的了着过是在和与及或把被给让向从对而且但就也又还都")
_BAD_ADJ_EXACT = {"很", "太", "真", "非常", "特别", "比较", "相当", "十分"}
# 主语残片里出现这些词说明切分切进了副词短语（「只要恰好温暖」的「恰好温」），丢弃
_BAD_SUBJECT_FRAGMENTS = (
    "恰好", "刚好", "正好", "有点儿", "有点", "有些", "非常", "特别", "十分",
    "比较", "越来越", "愈发", "越发", "极为", "极其", "格外", "相当", "多么",
    "简直", "真是", "着实", "略微", "稍微", "就好",
)
_BAD_SINGLE_SUBJECT_CHARS = set("恰才刚正只就要能会想有是的好很太真最更也都很又还再却并各每某")
_ORG_ENDS = ("公司", "集团", "大学", "学院", "银行", "医院", "学校", "政府", "协会", "组织", "团队", "部门")
_LOC_ENDS = ("省", "市", "区", "县", "镇", "村", "州", "国", "山", "河", "湖", "海", "岛")
# 口语感叹句句末语气词：「丽江的树真美啊」「今天天气真好呀」。只剥句末，
# 不动句中的语气词；「吗 / 呢 / 吧」仍按疑问 / 存疑句在下面整句跳过。
_TAIL_MODALS = ("啊", "呀", "哇", "啦", "哦", "嘛", "咯", "噢")
# 形容词后的体貌 / 极性后缀（「太美了」「越来越冷了」「温柔了起来」「美极了」）
_ATTR_SUFFIXES = ("了起来", "起来", "极了", "多了", "得很", "就好")
# 主语后的副词性小词（「风也温柔」「他也很开心」），匹配形容词谓语前先剥掉
_SUBJ_TAIL_PARTICLES = set("也都很又却就更最才只真太还")
# 主语尾部可剥离的频度 / 强调状语（「日子大多平淡」「专注本身就很有力量」）
_SUBJ_TAIL_WORDS = ("大多", "大都", "多半", "通常", "往往", "总是", "本身", "一直", "一向")
# 无程度副词的形容词谓语（「夜色温柔」「生活明朗，万物可爱」）：只收封闭词表 +
# 叠词形态，避免把「春天来了」的「来」、名词词尾误判成形容词。
_BARE_ADJ = frozenset("""
温柔 明朗 可爱 静好 正好 美好 安静 宁静 平静 温暖 暖和 明亮 干净 漂亮 美丽
好看 清澈 清新 清爽 清凉 清冷 热烈 浪漫 惬意 舒服 舒适 轻松 自在 悠闲 悠长
漫长 缓慢 热闹 繁华 辽阔 宽广 苍茫 湛蓝 澄澈 蔚蓝 皎洁 朦胧 寂静 静谧 安详
祥和 温馨 动人 迷人 耀眼 灿烂 绚烂 璀璨 晶莹 翠绿 香甜 苦涩 鲜美 浓郁 清淡
醇厚 深邃 深沉 年轻 稚嫩 活泼 开朗 坚强 勇敢 善良 真诚 勤劳 认真 聪明 幽默
有趣 开心 快乐 幸福 难过 失落 孤单 孤独 寂寞 疲惫 紧张 兴奋 满足 充实 平淡
平凡 简单 精彩 丰富 幸运 顺利 顺遂 平安 健康 慵懒 柔软 微凉 温热 清甜 甘甜
淡淡 浓浓 轻轻 悄悄 匆匆 缓缓 悠悠 遥遥 深远 遥远 无垠 壮丽 壮观 雄伟 秀美
秀丽 青翠 苍翠 葱茏 繁茂 荒凉 萧瑟 清幽 幽静 幽深 空灵 飘逸 洒脱 从容 淡定
坦然 安然 释然 愉悦 欢喜 欣喜 甜蜜 治愈 蓬松 晴朗 清爽 刺眼 滚烫 冰凉
愉快 安康 吉祥 如意 顺心 称心 舒心 暖心 贴心
""".split())
_BARE_SINGLE_ADJ = frozenset(
    "美好香甜苦辣酸冷热暖凉轻亮暗静晴红黄蓝白黑绿紫软硬咸鲜脆嫩老新旧"
    "大小高低长短快慢早晚远近深浅浓淡宽容厚薄胖瘦强弱脏乱圆扁直弯干湿滑"
)


def _is_reduplicated_adj(adj: str) -> bool:
    """叠词形容词：AA（暖暖）/ ABB（亮晶晶）/ AABB（干干净净）。"""
    if len(adj) == 2:
        return adj[0] == adj[1]
    if len(adj) == 3:
        return adj[1] == adj[2]
    if len(adj) == 4:
        return adj[0] == adj[1] and adj[2] == adj[3]
    return False


def _valid_bare_adj(adj: str, had_le: bool) -> bool:
    """无程度副词时的形容词校验：封闭词表或叠词；单字只在没有「了」时收。"""
    if not 1 <= len(adj) <= 4:
        return False
    if any(ch in _BAD_ADJ_CHARS for ch in adj):
        return False
    if adj in _BARE_ADJ:
        return True
    if len(adj) >= 2 and _is_reduplicated_adj(adj):
        return True
    return len(adj) == 1 and adj in _BARE_SINGLE_ADJ and not had_le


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
    while len(s) > 1 and s[-1] in _SUBJ_TAIL_PARTICLES:
        s = s[:-1]
    changed = True
    while changed:
        changed = False
        for w in _SUBJ_TAIL_WORDS:
            if s.endswith(w) and len(s) > len(w):
                s = s[:-len(w)]
                changed = True
                break
    end = start + len(s)
    if not s or len(s) > 8:
        return None
    if s in _BAD_SUBJECT_EXACT:
        return None
    if len(s) == 1 and s in _BAD_SINGLE_SUBJECT_CHARS:
        return None
    if any(frag in s for frag in _BAD_SUBJECT_FRAGMENTS):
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
    "小猪", "小鸡", "小鸭", "小孩", "星星", "云朵", "月亮", "太阳",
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


# 问候 / 祝福片段（「生日快乐」「老师好」「新年快乐」）没有主语，不当属性句
_GREETING_PREFIXES = (
    "生日", "新年", "节日", "周末", "老师", "同学", "大家", "各位", "早上",
    "晚上", "上午", "下午", "中午", "你好", "您好", "早安", "晚安", "恭喜",
    "祝你", "愿你", "元旦", "春节", "元宵", "中秋", "端午", "国庆", "圣诞",
)
_GREETING_TAILS = ("好", "快乐", "愉快", "开心", "平安", "如意", "安康", "吉祥")


def _is_greeting(clause: str) -> bool:
    if clause in {"你好", "您好", "早安", "晚安"}:
        return True
    if len(clause) <= 6 and clause.endswith(_GREETING_TAILS):
        return clause.startswith(_GREETING_PREFIXES)
    return False


def _match_bare_attr(
    s: str, had_le: bool, has_de: bool
) -> tuple[tuple[str, int, int], str, int, int] | None:
    """匹配「主语 + 形容词」（无程度副词），返回 (主语信息, 形容词, 起, 止)。"""
    n = len(s)
    if n < 2:
        return None
    for k in range(min(4, n - 1), 0, -1):
        adj = s[-k:]
        raw_subj = s[:-k]
        if not raw_subj or not _valid_bare_adj(adj, had_le):
            continue
        hit_subj = _clean_subject(raw_subj)
        if not hit_subj:
            # 已切到词表 / 叠词形容词却主语不成立（「很漂亮」「周末愉→快」）时
            # 不再往更短切，避免把形容词拆成「很漂 + 亮」
            if len(adj) >= 2 and (adj in _BARE_ADJ or _is_reduplicated_adj(adj)):
                return None
            continue
        subj, _, _ = hit_subj
        # 单字主语只在无定语、无「了」时收（「风也温柔」可，避免「他的脸红了」）
        if len(subj) < 2 and (has_de or "的" in raw_subj or had_le):
            continue
        return hit_subj, adj, n - k, n
    return None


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
            if _is_greeting(core):
                continue
            trimmed = core
            for suf in _ATTR_SUFFIXES:
                if trimmed.endswith(suf) and len(trimmed) > len(suf):
                    trimmed = trimmed[:-len(suf)]
                    break
            has_de = trimmed.endswith("的") and len(trimmed) > 1
            if has_de:
                trimmed = trimmed[:-1]
            had_le = trimmed.endswith("了") and len(trimmed) > 1
            if had_le:
                trimmed = trimmed[:-1]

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
                m = _ATTR_ADV_RE.match(trimmed)
                if m:
                    hit_subj = _clean_subject(m.group("subj"))
                    a = m.group("adj")
                    if _valid_adj(a):
                        adjs.append((a, m.start("adj"), m.end("adj")))
                    trigger = "程度副词"
            if not adjs:
                bare = _match_bare_attr(trimmed, had_le, has_de)
                if bare:
                    hit_subj, a, a_s, a_e = bare
                    adjs.append((a, a_s, a_e))
                    trigger = "叠词形容词" if _is_reduplicated_adj(a) or has_de else "形容词谓语"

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
