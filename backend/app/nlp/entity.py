# -*- coding: utf-8 -*-
"""实体识别：词典 + 词法规则 + 词性标注的多路融合。

识别流程
--------
1. 词典匹配：人名 / 机构 / 地名 / 产品词表，最长优先
2. 词法规则：以 jieba 的分词边界为单位，识别 "XX公司""XX市" 这类
   带后缀的机构名与地名，并向前扩展专名部分（避免把动词吞进实体）
3. 上下文规则：识别 "CEO 张三""张三表示" 这类人名结构
4. 词性兜底：jieba 的 nr / ns / nt 标签
5. 融合消歧：最长优先 + 置信度优先的贪心去重，保证实体互不交叉
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .lexicon import (
    COMPOUND_SURNAMES,
    ENTITY_TYPES,
    LOC_GAZETTEER,
    ORG_GAZETTEER,
    ORG_LEFT_RELATION_PREFIXES,
    PERSON_GAZETTEER,
    PERSON_SURNAMES,
    PRODUCT_GAZETTEER,
    RELATION_RULES,
    ROLE_WORDS,
)
from .tokenizer import Sentence, Token, tokenize

_TYPE_SCORE = {
    # 用户显式指定的类型优先于内置词典（同跨度时覆盖）
    "custom": 105,
    "gazetteer": 100,
    "suffix": 76,
    "context": 72,
    "pos": 55,
}

STOPWORDS = {
    "公司", "集团", "企业", "机构", "部门", "政府", "市场", "行业", "领域",
    "技术", "产品", "服务", "业务", "项目", "计划", "报告", "消息", "新闻",
    "记者", "用户", "客户", "员工", "股东", "投资者", "消费者", "分析人士",
    "分析师", "专家", "人士", "方面", "问题", "情况", "数据", "平台", "系统",
    "战略", "合作", "协议", "会议", "发布会", "研究院", "委员会", "大学",
    "银行", "中心", "基地", "园区", "机场", "车站", "今日", "昨日", "近日",
    "地区", "城区", "社区", "小区", "市区", "郊区", "景区", "辖区", "灾区",
    "园区", "新区", "片区", "山区", "产区", "矿区", "厂区", "城区",
}

# 泛称机构：出现在 "XX的子公司" 等结构里，不是具体实体
GENERIC_ORG = {
    "全资子公司", "控股子公司", "子公司", "母公司", "分公司", "合资公司",
    "全资子公司", "上市公司", "国有企业", "国有控股", "民营企业", "外资企业",
    "互联网公司", "初创公司", "科技公司", "该子公司", "该集团", "该公司",
    "合作伙伴", "供应商", "竞争对手", "董事局", "董事会", "管理层", "高管层",
    # 指代词组合：交给关系抽取层的指代消解处理，不作为实体
    "该工厂", "该基地", "该园区", "该品牌", "该项目", "该平台", "该中心",
    "本工厂", "本公司", "本集团", "此工厂", "此公司",
    "生物医药企业", "高科技企业", "创新型企业", "初创企业",
}

EN_STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "in", "on", "for", "to", "with", "by",
    "ceo", "cto", "cfo", "coo", "ai", "it", "app", "id", "ip", "ok", "vs",
    "us", "uk", "eu", "gdp", "cpi", "ipo", "http", "https", "www", "com",
    "and", "the",
}

# 机构 / 地点后缀（按长度倒序判断，保证 "股份有限公司" 优先于 "公司"）
# 注意：这份词表与 lexicon.ORG_SUFFIX_RE（正则版）是同一套后缀的两份写法，
# 增删后缀时两处都要改，否则「识别得到」和「能向前扩展」会不一致。
ORG_SUFFIX_WORDS = [
    "股份有限公司", "有限责任公司", "有限公司", "集团公司", "集团", "控股",
    "公司", "银行", "证券", "保险", "基金", "信托", "大学", "学院", "研究院",
    "研究所", "科学院", "医院", "管理局", "监督局", "委员会", "协会", "学会",
    "联合会", "基金会", "事务所", "实验室", "电视台", "广播电台", "日报",
    "晚报", "商报", "时报", "通讯社", "出版社", "交易所",
    "博物院", "博物馆", "图书馆", "美术馆", "档案馆", "剧院", "乐团",
]

# 刻意不收「法院 / 检察院」：它们是诉讼发生的地点，不是诉讼主体。
# 收进来会让「腾讯在北京知识产权法院起诉字节」抽成「法院起诉字节」。

LOC_SUFFIX_WORDS = ["特别行政区", "自治区", "自治州", "省", "市", "县", "镇", "州", "区"]

# 允许向前扩展的词性：名词类 + 动名词（"建设银行""投资集团"）
_NAME_FLAGS = {"n", "nr", "ns", "nt", "nz", "nrt", "nrfg", "j", "vn", "an", "eng"}

# 央企 / 国家级机构名前缀。它们在词典里虽被标成地名（中国=ns），但作为机构专名
# 的一部分时必须保留：「中国第一重型机械集团公司」「中国宝武钢铁集团」。
# 只放行"中国 / 中华"，不放行一般地名——"德国默克集团"仍不扩展，维持原约定。
_NATION_PREFIXES = {"中国", "中华"}
# 序数词是央企名称的常见成分（"中国第一重型机械""第一人民医院"），jieba 标成 m。
_ORDINAL_RE = re.compile(r"^第[一二三四五六七八九十百千万零〇0-9]+$")
# 工商登记全称（「珠海银隆新能源有限公司」「重庆钢铁股份有限公司」）里，城市名是名称的一部分。
# 只有后缀是法定组织形式时才允许从国内地名向前扩展；「德国默克集团」这类仍不扩展。
_LEGAL_SUFFIXES = ("有限公司", "有限责任公司")
_FOREIGN_PLACES = {
    "日本", "印度", "俄罗斯", "新加坡", "加拿大", "澳大利亚", "巴西", "意大利", "西班牙",
    "荷兰", "瑞士", "瑞典", "以色列", "沙特", "越南", "印尼", "印度尼西亚", "马来西亚",
    "墨西哥", "南非", "土耳其", "波兰", "欧洲", "亚洲", "北美", "非洲", "中东", "东南亚",
}
# 被 jieba 粘进机构名左侧的控股 / 收购动词：「间接控股达达集团」→「达达集团」
_ORG_LEFT_VERB_PREFIXES = ("间接控股", "直接控股", "全资控股", "控股", "持股", "收购", "并购")
# 既在 STOPWORDS 里、又是机构名合法后缀成分的词：单独出现时不算实体，
# 但在「XX集团」「XX集团有限公司」里不能拦断向左扩展。
_SUFFIX_IN_STOPWORDS = {"集团"}
# 单字专名恢复的触发动作与后缀范围（「间接控股达/达/集团」→「达达集团」）
_CONTROL_ACTION_WORDS = ("控股", "收购", "并购", "兼并")
_SINGLE_CHAR_NAME_SUFFIXES = {"集团"}


def _is_domestic_place(word: str) -> bool:
    return not word.endswith("国") and word not in _FOREIGN_PLACES


def _near_control_action(tokens: list[Token], suffix_idx: int) -> bool:
    """机构名后缀左侧一定窗口内是否出现控股 / 收购动作。"""
    window = "".join(t.text for t in tokens[max(0, suffix_idx - 8):suffix_idx])
    return any(w in window for w in _CONTROL_ACTION_WORDS)


_SURNAME_ALT = "|".join(
    sorted(PERSON_SURNAMES | set(COMPOUND_SURNAMES), key=len, reverse=True)
)
_ROLE_ALT = "|".join(sorted(ROLE_WORDS, key=len, reverse=True))

# 人名之后的常见边界（人名必须紧接这些词或标点）
_PERSON_STOP = (
    "表示|称|指出|认为|透露|介绍|强调|坦言|宣布|回应|说|撰文|发文|同时|也|还|"
    "将|已|曾|即|现|于|在|对|向|与|和|及|的|是|担任|出任|就任|加盟|毕业|出生|"
    "先生|女士|总裁|董事长|总经理|教授|博士|记者|创始人"
)
_PERSON_TAIL = rf"(?=[，。、；：！？\s,.;:!?]|$|{_PERSON_STOP})"
# 人名之前必须出现的左边界：句首 / 标点 / 职衔，避免把普通词当人名
_PERSON_SAY = "表示|称|指出|认为|透露|介绍|强调|坦言|宣布|回应|说|撰文|发文|回忆|预测|预计|接受"
_PERSON_HEAD = rf"(?:^|[，。；：、！？\s“”\"']|{_ROLE_ALT})"

PERSON_CTX_RE = re.compile(
    rf"{_PERSON_HEAD}((?:{_SURNAME_ALT})[\u4e00-\u9fa5]{{1,2}}?)(?={_PERSON_SAY})"
)
PERSON_ROLE_RE = re.compile(
    rf"(?:{_ROLE_ALT})(?:兼[\u4e00-\u9fa5]{{2,6}})?((?:{_SURNAME_ALT})[\u4e00-\u9fa5]{{1,2}}?){_PERSON_TAIL}"
)
PERSON_AFTER_BY = re.compile(
    rf"(?:由|被|与|和|同)((?:{_SURNAME_ALT})[\u4e00-\u9fa5]{{1,2}}?){_PERSON_TAIL}"
)

# 高频 nr 被当作人名时要求的人物上下文词
_PERSON_PREV_WORDS = {"由", "被", "与", "和", "同", "向", "跟", "找", "叫", "让", "把", "对", "给"}
_PERSON_NEXT_WORDS = {
    "表示", "称", "说", "指出", "认为", "透露", "介绍", "强调", "坦言",
    "宣布", "回应", "出生", "逝世", "去世", "创立", "创作", "执导", "主演",
    "任职", "出任", "担任",
}

TIME_RE = re.compile(
    r"\d{4}年(?:\d{1,2}月(?:\d{1,2}日)?)?"
    r"|\d{1,2}月\d{1,2}日"
    r"|\d{4}-\d{2}-\d{2}"
    r"|(?:今年|去年|明年|前年|近日|日前|昨日|今日|本周|上周|本月|上月|年底|年初)"
)
MONEY_RE = re.compile(
    r"\d+(?:\.\d+)?(?:亿美元|万美元|亿欧元|亿元|万元|亿|万|美元|元|欧元)"
    r"(?!名|人|台|辆|家|个|吨|平|次|户|条|件)"
)
# 书名号作品名：《三体》-> 实体文本取书名号内部，类型 PRODUCT
BOOK_TITLE_RE = re.compile(r"《([^《》\n]{1,20})》")
# 产品型号：品牌 + 数字 + 品类词（小米14手机 / 华为Mate60手机）。
# 前缀排除常见动词与虚词，避免把「发布了小米14手机」整段吞进产品名。
PRODUCT_MODEL_RE = re.compile(
    r"[^\s\dA-Za-z，。；！？、的了着过在发推出上市和与及将已曾又再也都就才而但却把被给让使向从对为于以之其该本这那各每有是为从]"
    r"{1,5}\d+[A-Za-z0-9]*"
    r"(?:手机|平板|电脑|芯片|汽车|耳机|手表|电视|相机|眼镜|路由器|笔记本)"
)
EN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[\-\.][A-Za-z0-9]+)*")

# 机构对机构的触发词（收购 / 投资 / 签署 / 竞争 / 控股 …）：英文专名紧挨着它们时，
# 身份是公司而不是产品（「腾讯投资了 Riot Games」里的 Riot / Games 判 ORG，
# 否则 invest 的 ORG → ORG 类型约束会卡住整句）。发布 / 供应这类以产品为宾语
# 的触发词不在此列，避免把「小米发布 Redmi Note」里的 Redmi 误判成机构。
_ORG_ORG_TRIGGERS = tuple(sorted({
    trigger
    for rule in RELATION_RULES
    if "ORG" in rule.head_types and "ORG" in rule.tail_types
    for trigger in rule.triggers
}, key=len, reverse=True))
_ORG_TRIGGER_WINDOW = 12


def _near_org_trigger(text: str, start: int, end: int) -> bool:
    window = text[max(0, start - _ORG_TRIGGER_WINDOW):min(len(text), end + _ORG_TRIGGER_WINDOW)]
    return any(trigger in window for trigger in _ORG_ORG_TRIGGERS)

_ALL_WORDS = sorted(
    set(ORG_GAZETTEER) | set(LOC_GAZETTEER) | set(PERSON_GAZETTEER) | set(PRODUCT_GAZETTEER),
    key=len,
    reverse=True,
)
_DICT_RE = re.compile("|".join(_ALL_WORDS))
_ORG_SET = set(ORG_GAZETTEER)
_LOC_SET = set(LOC_GAZETTEER)
_PERSON_SET = set(PERSON_GAZETTEER)
_PRODUCT_SET = set(PRODUCT_GAZETTEER)


def refresh_gazetteers() -> None:
    """按 lexicon 当前活动领域包重建词典正则与类型集合（原地更新）。"""
    global _ALL_WORDS, _DICT_RE
    _ALL_WORDS = sorted(
        set(ORG_GAZETTEER) | set(LOC_GAZETTEER)
        | set(PERSON_GAZETTEER) | set(PRODUCT_GAZETTEER),
        key=len,
        reverse=True,
    )
    _DICT_RE = re.compile("|".join(_ALL_WORDS)) if _ALL_WORDS else re.compile(r"(?!)")
    _ORG_SET.clear()
    _ORG_SET.update(ORG_GAZETTEER)
    _LOC_SET.clear()
    _LOC_SET.update(LOC_GAZETTEER)
    _PERSON_SET.clear()
    _PERSON_SET.update(PERSON_GAZETTEER)
    _PRODUCT_SET.clear()
    _PRODUCT_SET.update(PRODUCT_GAZETTEER)


@dataclass
class Entity:
    start: int
    end: int
    text: str
    type: str
    score: float
    source: str
    sentence_index: int = -1
    id: str = ""
    # 指代消解元信息：ref_kind 取 "group" / "pair" / "single" / "event"，
    # ref_members 记录 "双方/后者" 指向的实体对，ref_other 记录另一方。
    # 普通实体这三个字段保持默认值，不影响现有逻辑。
    ref_kind: str = ""
    ref_members: tuple["Entity", ...] = ()
    ref_other: "Entity | None" = None

    def as_dict(self) -> dict:
        from .lexicon import ENTITY_TYPES

        return {
            "id": self.id,
            "text": self.text,
            "canonical": canonical_name(self.text, self.type),
            "type": self.type,
            "type_label": ENTITY_TYPES[self.type]["label"],
            "color": ENTITY_TYPES[self.type]["color"],
            "start": self.start,
            "end": self.end,
            "sentence_index": self.sentence_index,
            "source": self.source,
            "confidence": round(min(0.99, self.score / 100), 2),
        }


_CANONICAL_SUFFIXES = (
    "股份有限公司", "有限责任公司", "有限公司", "集团公司", "集团", "控股", "公司",
)


def canonical_name(text: str, etype: str) -> str:
    """机构名归一化：反复剥离 "有限公司 / 集团 / 控股" 等后缀。

    采用循环剥离而非只剥一层，是为了让 "腾讯控股有限公司" 与 "腾讯公司"
    落到同一个规范名 "腾讯" 上，避免同一实体在统计与图谱中分裂成多个节点。
    每次剥离后至少保留 2 个字，防止把 "公司" 之类的泛称剥成空串。
    """
    if etype != "ORG":
        return text
    result = text
    while True:
        for suffix in _CANONICAL_SUFFIXES:
            if result.endswith(suffix) and len(result) - len(suffix) >= 2:
                result = result[: -len(suffix)]
                break
        else:
            return result


def _dict_type(word: str) -> str:
    if word in _ORG_SET:
        return "ORG"
    if word in _PERSON_SET:
        return "PERSON"
    if word in _LOC_SET:
        return "LOC"
    if word in _PRODUCT_SET:
        return "PRODUCT"
    return "ORG"


class EntityRecognizer:
    """中文实体识别器（无外部模型依赖，纯词典 + 规则）。"""

    def recognize(
        self,
        text: str,
        sentences: list[Sentence],
        custom_terms: list[dict] | None = None,
    ) -> list[Entity]:
        tokens = tokenize(text)
        candidates: list[Entity] = []
        candidates.extend(self._custom_entities(text, custom_terms or []))
        candidates.extend(self._dict_entities(text))
        candidates.extend(self._suffix_entities(tokens))
        candidates.extend(self._context_entities(text))
        candidates.extend(self._pattern_entities(text))
        candidates.extend(self._pos_entities(tokens))

        accepted = self._resolve_overlaps(candidates)
        accepted.sort(key=lambda e: e.start)
        self._assign_sentence(accepted, sentences)
        return accepted

    # ------------------------------------------------------------------ #
    # 各路子识别
    # ------------------------------------------------------------------ #
    def _custom_entities(self, text: str, terms: list[dict]) -> list[Entity]:
        """用户自定义词条：最高优先级参与融合，用于补领域实体。"""
        out: list[Entity] = []
        for term in terms:
            word = str(term.get("text") or "").strip()
            etype = str(term.get("type") or "")
            if len(word) < 2 or etype not in ENTITY_TYPES:
                continue
            start = text.find(word)
            while start >= 0:
                out.append(
                    Entity(
                        start,
                        start + len(word),
                        word,
                        etype,
                        _TYPE_SCORE["custom"],
                        "custom",
                    )
                )
                start = text.find(word, start + 1)
        return out

    def _dict_entities(self, text: str) -> list[Entity]:
        out: list[Entity] = []
        for m in _DICT_RE.finditer(text):
            word = m.group(0)
            if word in STOPWORDS or len(word) < 2:
                continue
            out.append(
                Entity(m.start(), m.end(), word, _dict_type(word),
                       _TYPE_SCORE["gazetteer"], "gazetteer")
            )
        return out

    def _suffix_entities(self, tokens: list[Token]) -> list[Entity]:
        out: list[Entity] = []
        for i, tok in enumerate(tokens):
            built = self._build_named(tokens, i, ORG_SUFFIX_WORDS, max_len=16, forbid_loc_prefix=True)
            if built:
                start, end, text = built
                if (
                    len(text) >= 4
                    and text not in STOPWORDS
                    and text not in GENERIC_ORG
                    and not self._is_person(text)
                ):
                    out.append(Entity(start, end, text, "ORG",
                                      _TYPE_SCORE["suffix"], "suffix"))
                continue
            built = self._build_named(tokens, i, LOC_SUFFIX_WORDS, max_len=10)
            if built:
                start, end, text = built
                if len(text) >= 3 and text not in STOPWORDS and not self._is_person(text):
                    out.append(Entity(start, end, text, "LOC",
                                      _TYPE_SCORE["suffix"] - 6, "suffix"))
        return out

    def _build_named(
        self, tokens: list[Token], i: int, suffixes: list[str], max_len: int,
        forbid_loc_prefix: bool = False,
    ) -> tuple[int, int, str] | None:
        tok = tokens[i]
        word = tok.text
        if len(word) < 2 or not word.endswith(tuple(suffixes)):
            return None
        if word in STOPWORDS and word not in _SUFFIX_IN_STOPWORDS:
            return None
        if tok.flag in ("v", "p", "c", "d", "u", "r", "y", "m", "q"):
            return None
        start, text = tok.start, word
        j = i - 1
        while j >= 0 and len(text) < max_len:
            prev = tokens[j]
            # 关系词不能并进机构名：「公司隶属于中国机械工业集团」到「隶属于」即止，
            # 否则会把上一分句的主语一起吞进来（jieba 常把「隶属于」误标成 n）。
            if prev.text in ORG_LEFT_RELATION_PREFIXES:
                break
            # 单字专名恢复：jieba 把「达达」切成两个动词时，允许在控股 / 收购动作
            # 紧邻的「XX集团」左侧并入 2–4 个连续单字，避免整段机构名丢失。
            single_char_name = (
                word in _SINGLE_CHAR_NAME_SUFFIXES
                and len(prev.text) == 1
                and prev.text not in STOPWORDS
                and _near_control_action(tokens, i)
            )
            # 序数词（第一/第二…）虽被 jieba 标成 m，却是央企与医院名称的成分，
            # 允许它作为扩展前缀；其余词性仍按原规则。
            if (
                prev.flag not in _NAME_FLAGS
                and not _ORDINAL_RE.fullmatch(prev.text)
                and not single_char_name
            ):
                break
            if forbid_loc_prefix and prev.text in _LOC_SET and prev.text not in _NATION_PREFIXES:
                # 机构名不从一般地名上扩展（"德国" + "默克集团" ≠ "德国默克集团"）；
                # "中国 / 中华"是国家级机构专名的组成部分，不在此列。
                # 例外：法定全称里的国内城市名（「珠海」+「银隆新能源有限公司」）。
                if not (word.endswith(_LEGAL_SUFFIXES) and _is_domestic_place(prev.text)):
                    break
            if tokens[j + 1].start != prev.end:
                break
            merged = prev.text + text
            if len(merged) > max_len or (
                prev.text in STOPWORDS and prev.text not in _SUFFIX_IN_STOPWORDS
            ):
                break
            text, start = merged, prev.start
            j -= 1
        # 关系词被吞进机构名时剥掉：「隶属于中国科学院」→「中国科学院」。
        # 只处理左侧，且只剥这些成句语义的前缀，名字中间的「控股」不动。
        for prefix in ORG_LEFT_RELATION_PREFIXES:
            if text.startswith(prefix) and len(text) > len(prefix) + 3:
                start += len(prefix)
                text = text[len(prefix):]
                break
        # 控股 / 收购动词被并进名字时同样剥掉，剩余部分至少 4 字才剥，避免误伤短名
        for prefix in _ORG_LEFT_VERB_PREFIXES:
            if text.startswith(prefix) and len(text) - len(prefix) >= 4:
                start += len(prefix)
                text = text[len(prefix):]
                break
        return start, tok.end, text

    def _context_entities(self, text: str) -> list[Entity]:
        out: list[Entity] = []
        for regex, score in (
            (PERSON_ROLE_RE, _TYPE_SCORE["context"]),
            (PERSON_CTX_RE, _TYPE_SCORE["context"] - 2),
            (PERSON_AFTER_BY, _TYPE_SCORE["context"] - 4),
        ):
            for m in regex.finditer(text):
                piece = m.group(1)
                if self._is_person(piece):
                    out.append(Entity(m.start(1), m.end(1), piece, "PERSON", score, "context"))
        return out

    def _pattern_entities(self, text: str) -> list[Entity]:
        out: list[Entity] = []
        for m in TIME_RE.finditer(text):
            out.append(Entity(m.start(), m.end(), m.group(0), "TIME",
                              _TYPE_SCORE["suffix"] - 8, "regex"))
        for m in MONEY_RE.finditer(text):
            out.append(Entity(m.start(), m.end(), m.group(0), "MONEY",
                              _TYPE_SCORE["suffix"] - 8, "regex"))
        for m in BOOK_TITLE_RE.finditer(text):
            title = m.group(1).strip()
            if len(title) >= 1:
                out.append(Entity(m.start(1), m.end(1), title, "PRODUCT",
                                  _TYPE_SCORE["suffix"] - 4, "regex"))
        for m in PRODUCT_MODEL_RE.finditer(text):
            piece = m.group(0)
            if len(piece) >= 3:
                out.append(Entity(m.start(), m.end(), piece, "PRODUCT",
                                  _TYPE_SCORE["suffix"] - 5, "regex"))
        for m in EN_TOKEN_RE.finditer(text):
            piece = m.group(0)
            low = piece.lower()
            if len(piece) < 2 or low in EN_STOPWORDS:
                continue
            if piece.isupper() and len(piece) <= 4:
                continue
            if not (any(c.isupper() for c in piece) or any(c.isdigit() for c in piece)):
                continue
            etype = "ORG" if piece.endswith(("Inc", "Corp", "Group", "Ltd")) else "PRODUCT"
            if etype == "PRODUCT" and _near_org_trigger(text, m.start(), m.end()):
                etype = "ORG"
            out.append(Entity(m.start(), m.end(), piece, etype,
                              _TYPE_SCORE["suffix"] - 10, "regex"))
        return out

    def _pos_entities(self, tokens: list[Token]) -> list[Entity]:
        out: list[Entity] = []
        for t in tokens:
            piece = t.text.strip()
            if len(piece) < 2 or piece in STOPWORDS:
                continue
            if t.flag in ("nr", "nrfg", "nrt"):
                if self._is_person(piece) and self._nr_trusted(t, tokens):
                    out.append(Entity(t.start, t.end, piece, "PERSON",
                                      _TYPE_SCORE["pos"], "pos"))
            elif t.flag == "ns":
                if piece in _LOC_SET or piece.endswith(tuple(LOC_SUFFIX_WORDS)):
                    out.append(Entity(t.start, t.end, piece, "LOC",
                                      _TYPE_SCORE["pos"] - 4, "pos"))
            elif t.flag == "nt":
                if 2 <= len(piece) <= 16 and piece not in GENERIC_ORG and not piece.endswith("企业"):
                    out.append(Entity(t.start, t.end, piece, "ORG",
                                      _TYPE_SCORE["pos"] - 2, "pos"))
            elif t.flag == "nz" and piece in _PRODUCT_SET:
                out.append(Entity(t.start, t.end, piece, "PRODUCT",
                                  _TYPE_SCORE["pos"], "pos"))
        return out

    # ------------------------------------------------------------------ #
    # 工具
    # ------------------------------------------------------------------ #
    def _nr_trusted(self, t: Token, tokens: list[Token]) -> bool:
        """jieba 的 nr 标签噪声大（「荣耀」「明白」「王朝」都被标成 nr）。

        低频 nr 与词典/复姓人名直接信任；高频 nr（>=100）必须有人物上下文佐证：
        前一个词是职衔/介词，或后一个词是动词/言语动作，否则不当作人名。
        """
        piece = t.text.strip()
        if piece in _PERSON_SET or piece[:2] in COMPOUND_SURNAMES:
            return True
        try:
            import jieba

            freq = jieba.dt.FREQ.get(piece)
        except Exception:  # noqa: BLE001
            freq = None
        if freq is None or freq < 100:
            return True
        idx = next(
            (i for i, x in enumerate(tokens) if x.start == t.start and x.end == t.end),
            None,
        )
        if idx is None:
            return False
        if idx > 0:
            prev = tokens[idx - 1].text
            if prev in ROLE_WORDS or prev in _PERSON_PREV_WORDS:
                return True
        if idx + 1 < len(tokens):
            nxt = tokens[idx + 1]
            if nxt.flag == "v" or nxt.text in _PERSON_NEXT_WORDS:
                return True
        return False

    def _is_person(self, piece: str) -> bool:
        if not (2 <= len(piece) <= 4):
            return False
        if piece in STOPWORDS or piece in _ORG_SET or piece in _LOC_SET:
            return False
        if any(ch in "省市县区镇州国集团部委局行院校" for ch in piece):
            return False
        if piece[:2] in COMPOUND_SURNAMES:
            return True
        if piece[0] not in PERSON_SURNAMES:
            return False
        if any(ch in "的了和与及是在于对为该公司企业集团" for ch in piece[1:]):
            return False
        return True

    def _resolve_overlaps(self, candidates: list[Entity]) -> list[Entity]:
        """最长优先 + 分数优先的重叠消解。"""
        best: dict[tuple[int, int], Entity] = {}
        for c in candidates:
            key = (c.start, c.end)
            if key not in best or c.score > best[key].score:
                best[key] = c
        ordered = sorted(best.values(), key=lambda e: (-(e.end - e.start), -e.score, e.start))
        selected: list[Entity] = []
        for cand in ordered:
            if any(not (cand.end <= s.start or cand.start >= s.end) for s in selected):
                continue
            selected.append(cand)
        return selected

    def _assign_sentence(self, entities: list[Entity], sentences: list[Sentence]) -> None:
        for e in entities:
            for s in sentences:
                if s.start <= e.start < s.end:
                    e.sentence_index = s.index
                    break
