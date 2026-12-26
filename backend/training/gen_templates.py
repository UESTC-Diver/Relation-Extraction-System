# -*- coding: utf-8 -*-
"""句型模板合成训练数据：用 28 类关系规则的类型约束 + 实体词表，批量造带标注句。

动机
----
规则引擎在 gold 上 P 0.974 / R 0.938 / F1 0.955，但关系正样本按类别极度不均
（subsidiary 180 / graduate 230，而 action 6000），且句子都来自同一批触发词。
这里把「关系规则」反过来当**数据生成器**：

* 每条关系写 7–12 个句型框架（主动、被动、把字句、定中、判断/属性句、口语变体）；
* 框架槽位（头实体 {H} / 尾实体 {T} / 职务 {R} / 时间 {Y} / 金额 {M} /
  形容词 {A} / 亲属称谓 {K} / 社交角色 {S}）从实体词表随机取；
* 头尾类型严格服从 ``RELATION_RULES`` 的 schema，所以标签天然自洽；
* 额外放两类「规则覆盖不到」的说法（同义动词变体，如收购→拿下/收入囊中），
  让模型学到规则触发词之外的自然表达；
* 再生成一批实体丰富但零关系的句子（source=template_neg），在关系任务里
  产生 NONE 负样本，同时补 TIME / MONEY / PRODUCT / CONCEPT / ATTR 的 NER。

输出 ``training/template_rows.jsonl``，行格式与 ``training/labels.jsonl`` 一致，
由 ``build_dataset.py`` 读入并做评测集去重/泄漏校验。
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
TRAIN_DIR = BASE / "training"
OUT_PATH = TRAIN_DIR / "template_rows.jsonl"
CORPUS_PATH = TRAIN_DIR / "corpus.jsonl"

sys.path.insert(0, str(BASE))
from app.nlp.lexicon import (  # noqa: E402
    EMPLOY_ROLE_WORDS,
    KIN_TERMS,
    LOC_GAZETTEER,
    ORG_GAZETTEER,
    PERSON_GAZETTEER,
    PRODUCT_GAZETTEER,
    RELATION_RULES,
    SOCIAL_ROLES,
)
from app.nlp.pipeline import analyze  # noqa: E402

SEED = 20261226
REL_LABELS = {r.key: r.label for r in RELATION_RULES}

# --------------------------------------------------------------------------- #
# 槽位词表（优先复用 lexicon 已有词表，再补一批同风格的新名字，扩大组合空间）
# --------------------------------------------------------------------------- #

_PERSON_EXTRA = [
    "张伟", "王芳", "李娜", "刘洋", "陈晨", "杨帆", "赵磊", "黄敏", "周杰",
    "吴涛", "徐静", "孙浩", "马超", "朱琳", "胡军", "郭峰", "何勇", "林峰",
    "罗翔", "郑爽", "梁静", "许晴", "冯刚", "邓超", "曹颖", "彭博", "曾毅",
    "田甜", "董洁", "袁泉", "潘玮", "蒋欣", "蔡明", "余华", "韩梅", "谢楠",
    "唐嫣", "白宇", "宋佳", "贺明", "严华", "蒋文", "沈静", "金鹏", "魏东",
    "陶然", "姜涛", "范伟", "方敏", "石磊", "姚明", "谭松", "廖凡", "邹市",
    "熊伟", "孟非", "秦岚", "邱晨", "侯亮", "江疏", "尹正", "薛之", "段誉",
    "贺涵", "雷佳", "黎姿", "郝云", "孔明", "崔健", "岳飞", "柳岩", "顾佳",
]
_ORG_EXTRA = [
    "星辰科技", "蓝鲸传媒", "云帆网络", "海通物流", "恒泰医药", "瑞丰电子",
    "远航汽车", "汇达银行", "新程教育", "天成资本", "华宇地产", "极光能源",
    "鑫源钢铁", "中科智能", "东升纺织", "天成食品", "蓝海渔业", "联创软件",
    "鼎盛金融", "旭日航空", "鸿运餐饮", "安泰保险", "科达通信", "亿达零售",
    "东海航运", "高科材料", "长风重工", "汇智咨询", "远洋地产", "嘉禾农业",
    "青禾茶业", "星河影业", "明德书院", "博雅医院", "启晨生物", "云岭酒业",
    "星火教育", "磐石建工", "青云航空", "沐阳环保", "万象传媒", "天工制造",
]
_LOC_EXTRA = [
    "成都", "杭州", "南京", "武汉", "西安", "重庆", "天津", "苏州", "宁波",
    "青岛", "厦门", "长沙", "郑州", "合肥", "济南", "福州", "昆明", "贵阳",
    "南宁", "海口", "兰州", "太原", "石家庄", "沈阳", "长春", "哈尔滨",
    "乌鲁木齐", "拉萨", "银川", "西宁", "珠海", "佛山", "东莞", "无锡",
    "常州", "温州", "绍兴", "嘉兴", "扬州", "烟台", "潍坊", "洛阳", "桂林",
    "三亚", "浦东新区", "海淀区", "南山区", "朝阳区", "西湖区", "天河区",
    "滨江区", "高新区", "经济开发区", "长江三角洲", "粤港澳大湾区",
]
_PRODUCT_EXTRA = [
    "星海手机", "云图笔记本", "极光耳机", "灵犀眼镜", "天穹无人机",
    "星云汽车", "蓝湖App", "雪豹芯片", "量子平板", "飞鱼音箱", "智联手表",
    "轻舟电纸书", "青柠饮料", "山茶花护肤水", "云杉路由器", "曙光服务器",
    "风铃相机", "赤兔电动车", "玄武电池", "白鸽扫地机", "云雀翻译笔",
    "明月茶饮", "银河游戏机", "碧海净水器", "晨光打印机",
]

_SLOT_POOLS: dict[str, list[str]] = {
    "PERSON": list(dict.fromkeys(list(PERSON_GAZETTEER) + _PERSON_EXTRA)),
    "ORG": list(dict.fromkeys(list(ORG_GAZETTEER) + _ORG_EXTRA)),
    "LOC": list(dict.fromkeys(list(LOC_GAZETTEER) + _LOC_EXTRA)),
    "PRODUCT": list(dict.fromkeys(list(PRODUCT_GAZETTEER) + _PRODUCT_EXTRA)),
    "TIME": [
        "1998年", "2004年", "2010年3月", "2012年", "2015年9月", "2018年",
        "2019年6月", "2020年", "2021年3月", "2022年", "2023年", "2024年",
        "2025年", "1995年", "2000年", "2008年8月", "2016年11月", "2017年",
        "2026年1月",
    ],
    "MONEY": [
        "100万元", "500万元", "1200万元", "3000万元", "1亿元", "3亿元",
        "10亿元", "20亿元", "50亿元", "100亿元", "1亿美元", "5亿美元",
        "8亿美元", "20亿美元", "30亿美元", "2000万元", "8000万元",
    ],
    "CONCEPT": [
        "老师", "学生", "工程师", "医生", "律师", "作家", "演员", "导演",
        "记者", "科学家", "教授", "艺术家", "运动员", "城市", "国家", "公司",
        "企业", "机构", "组织", "团队", "部门", "技术", "软件", "硬件", "平台",
        "产品", "设备", "材料", "能源", "行业", "领域", "学科", "专业", "运动",
        "动物", "植物", "水果", "食物", "饮品", "乐器", "歌曲", "电影", "小说",
        "游戏", "编程语言", "操作系统", "数据库", "算法", "芯片", "药物", "疾病",
        "交通工具", "哺乳动物", "鸟类", "鱼类", "昆虫", "工具", "方法", "理论",
        "制度", "政策", "文化", "艺术", "语言", "系统", "服务", "商业模式",
        "基础设施", "职业", "角色", "应用", "物种", "省份", "地区", "地标建筑",
        "旅游景点", "高校", "医院", "银行", "博物馆", "岛屿", "湖泊", "山脉",
    ],
    "ATTR": [
        "优秀", "聪明", "勤奋", "漂亮", "干净", "新鲜", "好吃", "好用", "有趣",
        "有意思", "精彩", "震撼", "昂贵", "便宜", "方便", "稳定", "强大", "先进",
        "出色", "美丽", "壮观", "热闹", "安静", "温暖", "寒冷", "晴朗", "潮湿",
        "干燥", "健康", "快乐", "开心", "幸福", "紧张", "危险", "复杂", "简单",
        "清晰", "流畅", "轻便", "耐用", "宽敞", "明亮", "整洁", "典雅", "时尚",
        "可爱", "温柔", "认真", "严谨", "专业", "高效", "灵活", "丰富", "深刻",
        "独特", "受欢迎", "实用", "可靠", "环保", "智能", "便捷", "舒适",
    ],
    # 判断句「是一名/一位 + 角色」只搭配人物类概念
    "CONCEPT_ROLE": [
        "老师", "学生", "医生", "工程师", "律师", "作家", "演员", "导演",
        "记者", "科学家", "教授", "艺术家", "运动员", "厨师", "护士", "警察",
        "会计", "设计师", "研究员", "编辑", "经理", "员工", "研究生", "博士生",
        "志愿者",
    ],
    # 「是一种 + 抽象概念」/「是一个 + 具体事物」分池，减少「是一名公司」这类怪句
    "CONCEPT_ABSTRACT": [
        "技术", "软件", "硬件", "平台", "设备", "材料", "能源", "行业", "领域",
        "学科", "专业", "运动", "动物", "植物", "水果", "食物", "饮品", "乐器",
        "歌曲", "电影", "小说", "游戏", "编程语言", "操作系统", "数据库", "算法",
        "芯片", "药物", "疾病", "交通工具", "哺乳动物", "鸟类", "鱼类", "昆虫",
        "工具", "方法", "理论", "制度", "政策", "文化", "艺术", "语言", "系统",
        "服务", "商业模式", "基础设施", "职业", "角色", "应用", "物种",
    ],
    "CONCEPT_ENTITY": [
        "城市", "国家", "公司", "企业", "机构", "组织", "团队", "部门", "省份",
        "地区", "地标建筑", "旅游景点", "高校", "医院", "银行", "博物馆",
        "岛屿", "湖泊", "山脉", "平台", "产品", "设备", "品牌", "项目",
    ],
}
_SLOT_POOLS["SOCIAL_ROLE"] = list(SOCIAL_ROLES)
_SLOT_POOLS["SOCIAL_SYM"] = [
    "好朋友", "朋友", "同学", "同事", "队友", "搭档", "伙伴", "邻居", "室友",
    "同桌", "网友", "恋人", "情侣", "夫妻", "对手", "敌人",
]

_POOL_TYPE = {
    "CONCEPT_ROLE": "CONCEPT",
    "CONCEPT_ABSTRACT": "CONCEPT",
    "CONCEPT_ENTITY": "CONCEPT",
}


def _pool(pool: str) -> list[str]:
    return _SLOT_POOLS[pool]


def _type_of_pool(pool: str) -> str:
    return _POOL_TYPE.get(pool, pool)


# --------------------------------------------------------------------------- #
# 句型框架：每条关系 7–12 个说法；"tail_pool"/"head_pool" 可换用更贴切的词池
# --------------------------------------------------------------------------- #


def F(t: str, **kw) -> dict:
    return {"t": t, **kw}


FRAMES: dict[str, list[dict]] = {
    "acquire": [
        F("{H}收购了{T}。"),
        F("{H}宣布收购{T}。"),
        F("{H}已完成对{T}的收购。"),
        F("{T}被{H}收购了。"),
        F("{H}全资收购{T}。"),
        F("{H}并购{T}。"),
        F("{H}将{T}收入囊中。"),
        F("{H}正式拿下{T}。"),
        F("{H}把{T}纳入麾下。"),
        F("{H}买下了{T}。"),
        F("据悉，{H}已吞并{T}。"),
    ],
    "invest": [
        F("{H}投资了{T}。"),
        F("{H}向{T}注资{M}。"),
        F("{H}战略投资{T}。"),
        F("{H}领投{T}。"),
        F("{H}参投{T}。"),
        F("{H}入股{T}。"),
        F("{H}向{T}投资了{M}。"),
        F("{H}对{T}追加投资。"),
        F("{T}获得{H}投资。"),
        F("{H}重金投资{T}。"),
        F("{H}向{T}投了{M}。"),
    ],
    "control": [
        F("{H}控股{T}。"),
        F("{H}持有{T}多数股权。"),
        F("{H}实际控制{T}。"),
        F("{H}全资控股{T}。"),
        F("{H}绝对控股{T}。"),
        F("{H}完成对{T}的控股。"),
        F("{H}拿下{T}的控股权。"),
    ],
    "subsidiary": [
        F("{H}旗下拥有{T}。"),
        F("{H}的全资子公司{T}已正式运营。"),
        F("{H}宣布{T}成为其全资子公司。"),
        F("{T}是{H}旗下的控股子公司。"),
        F("{H}将{T}纳入旗下，作为全资子公司。"),
        F("{H}旗下再添{T}。"),
        F("{H}把{T}收为全资子公司。"),
    ],
    "employ": [
        F("{H}任职于{T}。"),
        F("{H}在{T}担任{R}。"),
        F("{H}出任{T}{R}。"),
        F("{H}加盟{T}。"),
        F("{H}就职于{T}。"),
        F("{H}入职{T}。"),
        F("{H}是{T}的{R}。"),
        F("{H}在{T}工作。"),
        F("{H}效力于{T}。"),
        F("{H}供职于{T}。"),
    ],
    "appoint": [
        F("{H}任命{T}为{R}。"),
        F("{H}聘任{T}担任{R}。"),
        F("{H}宣布任命{T}为{R}。"),
        F("{T}被{H}任命为{R}。"),
        F("{H}聘请{T}出任{R}。"),
        F("{H}提名{T}为{R}。"),
        F("{H}把{T}提拔为{R}。"),
    ],
    "headquarter": [
        F("{H}总部位于{T}。"),
        F("{H}的总部设在{T}。"),
        F("{H}将总部迁至{T}。"),
        F("{T}是{H}的总部所在地。"),
        F("{H}全球总部位于{T}。"),
        F("{H}把总部搬到了{T}。"),
        F("{H}的大本营在{T}。"),
    ],
    "locate": [
        F("{H}位于{T}。"),
        F("{H}坐落于{T}。"),
        F("{H}地处{T}。"),
        F("{H}的分部设在{T}。", head_types=("ORG",)),
        F("{H}落户{T}。"),
        F("{H}迁至{T}。"),
        F("{H}坐落在{T}。"),
    ],
    "found": [
        F("{H}创立了{T}。"),
        F("{H}创办了{T}。"),
        F("{H}创建了{T}。"),
        F("{H}组建了{T}。"),
        F("{H}是{T}的创始人。"),
        F("{H}是{T}的联合创始人。"),
        F("{H}发起成立了{T}。"),
        F("{H}联合创立{T}。"),
    ],
    "founded_at": [
        F("{H}成立于{Y}。"),
        F("{H}创办于{Y}。"),
        F("{H}始建于{Y}。"),
        F("{H}创立于{Y}。"),
        F("据悉，{H}成立于{Y}。"),
        F("{H}于{Y}成立。"),
        F("{H}创建于{Y}。"),
    ],
    "graduate": [
        F("{H}毕业于{T}。"),
        F("{H}曾就读于{T}。"),
        F("{H}考入{T}。"),
        F("{H}求学于{T}。"),
        F("{H}从{T}毕业。"),
        F("{H}是{T}的毕业生。"),
        F("{H}深造于{T}。"),
    ],
    "born": [
        F("{H}出生于{T}。"),
        F("{H}生于{T}。"),
        F("{H}的籍贯是{T}。"),
        F("{H}祖籍{T}。"),
        F("{H}出生在{T}。"),
    ],
    "cooperate": [
        F("{H}与{T}达成合作。"),
        F("{H}和{T}宣布战略合作。"),
        F("{H}联手{T}。"),
        F("{H}携手{T}。"),
        F("{H}与{T}展开深度合作。"),
        F("{H}与{T}达成战略协作。"),
        F("{H}与{T}结成战略联盟。"),
        F("{H}和{T}合作开发新产品。"),
    ],
    "compete": [
        F("{H}与{T}竞争。"),
        F("{H}和{T}是竞争对手。"),
        F("{H}与{T}争夺市场份额。"),
        F("{H}与{T}在市场展开角逐。"),
        F("{H}正面抗衡{T}。"),
        F("{H}与{T}对垒。"),
        F("{H}与{T}正面交锋。"),
        F("{H}和{T}抢市场。"),
    ],
    "supply": [
        F("{H}是{T}的核心供应商。", tail_types=("ORG",)),
        F("{H}为{T}供应核心零部件。", tail_types=("ORG",)),
        F("{H}向{T}供货。", tail_types=("ORG",)),
        F("{H}给{T}供货。", tail_types=("ORG",)),
        F("{H}为{T}提供零部件。", tail_types=("ORG",)),
        F("{H}是{T}的独家供应商。", tail_types=("ORG",)),
        F("{H}供应{T}。", tail_types=("PRODUCT",)),
        F("{H}批量供应{T}。", tail_types=("PRODUCT",)),
        F("{H}独家供应{T}。", tail_types=("PRODUCT",)),
    ],
    "sign": [
        F("{H}与{T}签署协议。"),
        F("{H}与{T}签订战略合作协议。"),
        F("{H}和{T}签约。"),
        F("{H}与{T}达成协议。"),
        F("{H}与{T}订立合同。"),
        F("{H}同{T}签了合同。"),
    ],
    "sue": [
        F("{H}起诉{T}。"),
        F("{H}控告{T}。"),
        F("{H}将{T}告上法庭。"),
        F("{H}对{T}提起诉讼。"),
        F("{H}向{T}索赔。"),
        F("{H}状告{T}。"),
        F("{H}把{T}告了。"),
    ],
    "launch": [
        F("{H}发布了{T}。"),
        F("{H}正式推出{T}。"),
        F("{H}上线了{T}。"),
        F("{H}首发{T}。"),
        F("{T}由{H}发布。"),
        F("{H}推出新款{T}。"),
        F("{H}正式发布{T}。"),
        F("{H}向市场投放{T}。"),
    ],
    "belong": [
        F("{H}隶属于{T}。"),
        F("{H}隶属{T}。"),
        F("{H}是{T}的下属单位。"),
        F("{H}归属于{T}。"),
        F("{H}是{T}的分支机构。"),
    ],
    "fond": [
        F("{H}喜欢{T}。"),
        F("{H}非常喜欢{T}。"),
        F("{H}喜爱{T}。"),
        F("{H}偏爱{T}。"),
        F("{H}钟爱{T}。"),
        F("{H}迷上了{T}。"),
        F("{H}热爱{T}。"),
        F("{H}对{T}情有独钟。"),
    ],
    "reside": [
        F("{H}居住在{T}。"),
        F("{H}住在{T}。"),
        F("{H}定居于{T}。"),
        F("{H}定居在{T}。"),
        F("{H}家住{T}。"),
        F("{H}生活在{T}。"),
        F("{H}长住在{T}。"),
        F("{H}把家安在{T}。"),
    ],
    "author": [
        F("{H}创作了{T}。"),
        F("{H}著有{T}。"),
        F("{H}是{T}的作者。"),
        F("{H}编写了{T}。"),
        F("{H}撰写了{T}。"),
        F("{H}是{T}的创作者。"),
        F("{H}是{T}的原作者。"),
    ],
    "kin": [
        F("{H}的{K}是{T}。"),
        F("{H}是{T}的{K}。"),
        F("{T}是{H}的{K}。"),
        F("{H}的{K}叫{T}。"),
        F("{H}有位{K}叫{T}。"),
    ],
    "action": [
        # 人物 → 地点
        F("{H}参观了{T}。", head_types=("PERSON",), tail_types=("LOC",)),
        F("{H}访问了{T}。", head_types=("PERSON",), tail_types=("LOC",)),
        F("{H}抵达{T}。", head_types=("PERSON",), tail_types=("LOC",)),
        F("{H}前往{T}考察。", head_types=("PERSON",), tail_types=("LOC",)),
        F("{H}在{T}调研。", head_types=("PERSON", "ORG"), tail_types=("LOC",)),
        F("{H}游览了{T}。", head_types=("PERSON",), tail_types=("LOC",)),
        # 人物 → 人物
        F("{H}会见了{T}。", head_types=("PERSON",), tail_types=("PERSON",)),
        F("{H}拜访了{T}。", head_types=("PERSON",), tail_types=("PERSON",)),
        F("{H}采访了{T}。", head_types=("PERSON",), tail_types=("PERSON",)),
        F("{H}邀请了{T}。", head_types=("PERSON",), tail_types=("PERSON",)),
        F("{H}感谢了{T}。", head_types=("PERSON",), tail_types=("PERSON",)),
        # 人物 → 机构 / 产品
        F("{H}参观了{T}。", head_types=("PERSON",), tail_types=("ORG",)),
        F("{H}调研了{T}。", head_types=("PERSON",), tail_types=("ORG",)),
        F("{H}走访了{T}。", head_types=("PERSON",), tail_types=("ORG",)),
        F("{H}购买了{T}。", head_types=("PERSON",), tail_types=("PRODUCT",)),
        F("{H}试用了{T}。", head_types=("PERSON",), tail_types=("PRODUCT",)),
        # 机构 → 地点 / 机构 / 人物 / 产品
        F("{H}进驻{T}。", head_types=("ORG",), tail_types=("LOC",)),
        F("{H}在{T}开设新门店。", head_types=("ORG",), tail_types=("LOC",)),
        F("{H}在{T}设厂。", head_types=("ORG",), tail_types=("LOC",)),
        F("{H}考察了{T}。", head_types=("ORG",), tail_types=("LOC",)),
        F("{H}接洽{T}。", head_types=("ORG",), tail_types=("ORG",)),
        F("{H}走访{T}。", head_types=("ORG",), tail_types=("ORG",)),
        F("{H}对标{T}。", head_types=("ORG",), tail_types=("ORG",)),
        F("{H}会见了{T}。", head_types=("ORG",), tail_types=("PERSON",)),
        F("{H}邀请了{T}。", head_types=("ORG",), tail_types=("PERSON",)),
        F("{H}展示了{T}。", head_types=("PERSON", "ORG"), tail_types=("PRODUCT",)),
        F("{H}测试了{T}。", head_types=("ORG",), tail_types=("PRODUCT",)),
        F("{H}评测了{T}。", head_types=("ORG", "PRODUCT"), tail_types=("PRODUCT",)),
    ],
    "social": [
        F("{H}和{T}是{S}。", social_pool="SOCIAL_SYM"),
        F("{H}是{T}的{S}。", social_pool="SOCIAL_ROLE"),
        F("{H}与{T}是{S}。", social_pool="SOCIAL_SYM"),
        F("{H}和{T}成了{S}。", social_pool="SOCIAL_SYM"),
        F("{H}与{T}成为{S}。", social_pool="SOCIAL_SYM"),
    ],
    "study": [
        F("{H}在{T}读书。"),
        F("{H}就读于{T}。"),
        F("{H}在{T}学习。"),
        F("{H}是{T}的学生。"),
        F("{H}在{T}上学。"),
        F("{H}在{T}念书。"),
        F("{H}是{T}的在校生。"),
    ],
    "is_a": [
        F("{H}是{T}。", tail_pool="CONCEPT_ABSTRACT"),
        F("{H}是{T}。", tail_pool="CONCEPT_ENTITY"),
        F("{H}属于{T}。", tail_pool="CONCEPT_ABSTRACT"),
        F("{H}是一种{T}。", tail_pool="CONCEPT_ABSTRACT"),
        F("{H}属于{T}这一类。", tail_pool="CONCEPT_ABSTRACT"),
        F("{H}是一个{T}。", tail_pool="CONCEPT_ENTITY"),
        F("{H}是一家{T}。", head_types=("ORG",), tail_pool="CONCEPT_ENTITY"),
        F("{H}是一名{T}。", head_types=("PERSON",), tail_pool="CONCEPT_ROLE"),
        F("{H}是一位{T}。", head_types=("PERSON",), tail_pool="CONCEPT_ROLE"),
        F("{H}算是一种{T}。", tail_pool="CONCEPT_ABSTRACT"),
    ],
    "has_attr": [
        F("{H}很{A}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}非常{A}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}真{A}啊。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}特别{A}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}比较{A}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}挺{A}的。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}看上去很{A}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}显得非常{A}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}又{A}又{A2}。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
        F("{H}是{A}的。", head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT")),
    ],
}

# 每条关系的「两实体」默认取值（默认 key 的 head/tail）
_TWO_ARG_SLOTS = {"H", "T", "R", "Y", "M", "A", "A2", "K", "S"}
_LABELED_SLOT_TYPES = {"Y": "TIME", "M": "MONEY", "A": "ATTR", "A2": "ATTR"}

_PH = re.compile(r"\{([A-Z][A-Z0-9]*)\}")

# --------------------------------------------------------------------------- #
# 负例（有实体、无关系）：给关系任务补 NONE，也给 NER 补 TIME/MONEY/PRODUCT 等
# --------------------------------------------------------------------------- #

_NER_NEG_FRAMES: list[tuple[str, dict[str, str]]] = [
    ("{Y}，{P}、{O}、{L}和{M}都出现在了报告里。",
     {"Y": "TIME", "P": "PERSON", "O": "ORG", "L": "LOC", "M": "MONEY"}),
    ("{O}的简介里有{P}和{L}的名字。",
     {"O": "ORG", "P": "PERSON", "L": "LOC"}),
    ("关于{O}和{PR}的资料在{Y}被整理好了。",
     {"O": "ORG", "PR": "PRODUCT", "Y": "TIME"}),
    ("{P}的桌子上放着一本关于{C}的书。",
     {"P": "PERSON", "C": "CONCEPT"}),
    ("{Y}，{L}的天气很好，{P}和{O}都觉得很舒服。",
     {"Y": "TIME", "L": "LOC", "P": "PERSON", "O": "ORG"}),
    ("{PR}和{PR2}是{Y}展会上的焦点产品。",
     {"PR": "PRODUCT", "PR2": "PRODUCT", "Y": "TIME"}),
    ("这份关于{L}和{C}的材料一共花了{M}。",
     {"L": "LOC", "C": "CONCEPT", "M": "MONEY"}),
    ("{P}和{P2}聊起了{L}、{PR}和{C}。",
     {"P": "PERSON", "P2": "PERSON", "L": "LOC", "PR": "PRODUCT", "C": "CONCEPT"}),
    ("在{Y}的统计表里，{M}只占了很小一栏。",
     {"Y": "TIME", "M": "MONEY"}),
    ("{O}的展厅里摆着{PR}、{PR2}和{C}的模型。",
     {"O": "ORG", "PR": "PRODUCT", "PR2": "PRODUCT", "C": "CONCEPT"}),
    ("{P}、{O}和{L}的名字都写在了{Y}的名册上。",
     {"P": "PERSON", "O": "ORG", "L": "LOC", "Y": "TIME"}),
    ("{L}、{L2}和{L3}的风景照片被贴在{Y}的墙上。",
     {"L": "LOC", "L2": "LOC", "L3": "LOC", "Y": "TIME"}),
    ("{C}和{C2}是这把钥匙对应的两个概念。",
     {"C": "CONCEPT", "C2": "CONCEPT"}),
    ("{PR}的说明书里提到了{M}和{Y}。",
     {"PR": "PRODUCT", "M": "MONEY", "Y": "TIME"}),
]


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #


def norm_text(s: str) -> str:
    return re.sub(r"[\s，。？！,.?!；;：:、“”\"'（）()《》]", "", s or "")


def _eval_norms() -> set[str]:
    out: set[str] = set()
    for path in (BASE / "eval" / "gold.json", BASE / "eval" / "general_cases.json"):
        if path.exists():
            for c in json.loads(path.read_text(encoding="utf-8")).get("cases", []):
                out.add(norm_text(c.get("text", "")))
    return out


def _corpus_norms() -> set[str]:
    if not CORPUS_PATH.exists():
        return set()
    out = set()
    for line in CORPUS_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.add(norm_text(json.loads(line).get("text", "")))
            except json.JSONDecodeError:
                continue
    return out


_TAIL_SLOT = {"founded_at": "Y", "has_attr": "A"}


def _fill_slots(frame: dict, rule) -> tuple[dict[str, str], dict[str, str]] | None:
    """为一条框架填槽。返回 (槽位文本, H/T 实际实体类型)；头尾同名则作废重抽。"""
    tpl = frame["t"]
    slots = _PH.findall(tpl)
    tail_slot = _TAIL_SLOT.get(rule.key, "T")
    head_types = frame.get("head_types") or rule.head_types
    tail_types = frame.get("tail_types") or rule.tail_types
    head_types = tuple(x for x in head_types if x in rule.head_types)
    tail_types = tuple(x for x in tail_types if x in rule.tail_types)
    if not head_types or not tail_types:
        return None
    fills: dict[str, str] = {}
    pool_type: dict[str, str] = {}
    for slot in slots:
        if slot == "H":
            pool = frame.get("head_pool") or rng.choice(head_types)
            fills[slot] = rng.choice(_pool(pool))
            pool_type["H"] = _type_of_pool(pool)
        elif slot == "T":
            pool = frame.get("tail_pool") or rng.choice(tail_types)
            fills[slot] = rng.choice(_pool(pool))
            pool_type["T"] = _type_of_pool(pool)
        elif slot == "R":
            fills[slot] = rng.choice(EMPLOY_ROLE_WORDS)
        elif slot == "K":
            fills[slot] = rng.choice(KIN_TERMS)
        elif slot == "S":
            pool = frame.get("social_pool") or "SOCIAL_ROLE"
            fills[slot] = rng.choice(_pool(pool))
        elif slot in ("A", "A2"):
            fills[slot] = rng.choice(_pool("ATTR"))
        elif slot == "Y":
            fills[slot] = rng.choice(_pool("TIME"))
        elif slot == "M":
            fills[slot] = rng.choice(_pool("MONEY"))
        else:
            return None
    if "H" not in fills:
        return None
    # 尾实体：多数关系是 {T}；成立于用 {Y}（TIME）、属性句用 {A}（ATTR）
    if tail_slot == "T":
        if "T" not in fills:
            return None
        tail_text = fills["T"]
        tail_type = pool_type.get("T")
    elif tail_slot == "Y":
        if "Y" not in fills:
            return None
        tail_text = fills["Y"]
        tail_type = "TIME"
    elif tail_slot == "A":
        if "A" not in fills:
            return None
        tail_text = fills["A"]
        tail_type = "ATTR"
    else:
        return None
    if not tail_type:
        return None
    fills["__TAIL__"] = tail_text
    pool_type["__TAIL_TYPE__"] = tail_type
    if norm_text(fills["H"]) == norm_text(tail_text):
        return None
    if fills.get("A2") and fills["A2"] == fills.get("A"):
        return None
    return fills, pool_type


def _render(tpl: str, fills: dict[str, str], rule, key: str,
            pool_type: dict[str, str]) -> dict | None:
    """按框架拼出句子，计算实体 span 与关系下标（支持被动/把字句的逆序）。"""
    tail_slot = _TAIL_SLOT.get(key, "T")
    parts = _PH.split(tpl)
    text = ""
    ents: list[dict] = []
    for i, part in enumerate(parts):
        if i % 2 == 0:
            text += part
            continue
        slot = part
        val = fills.get(slot)
        if val is None:
            return None
        st = len(text)
        text += val
        en = len(text)
        etype = None
        if slot == "H":
            etype = pool_type.get("H")
        elif slot == tail_slot:
            etype = pool_type.get("__TAIL_TYPE__")
        if slot == "A" and tail_slot == "A":
            etype = "ATTR"
        if slot == "A2":
            etype = "ATTR"
        if slot in _LABELED_SLOT_TYPES and slot not in ("A", "A2"):
            etype = _LABELED_SLOT_TYPES[slot]
        if etype:
            ents.append({"text": val, "type": etype, "start": st, "end": en})
    ents.sort(key=lambda e: e["start"])
    hi = next((p for p, e in enumerate(ents)
               if e["text"] == fills["H"] and e["type"] == pool_type.get("H")), None)
    if hi is None:
        return None
    tail_text = fills["__TAIL__"]
    tail_type = pool_type.get("__TAIL_TYPE__")
    ti = next((p for p, e in enumerate(ents)
               if e["text"] == tail_text and e["type"] == tail_type), None)
    if ti is None or ti == hi:
        return None
    rels = [{
        "head": fills["H"], "head_idx": hi,
        "tail": tail_text, "tail_idx": ti,
        "key": key, "label": REL_LABELS[key],
    }]
    if key == "has_attr" and fills.get("A2"):
        a2 = fills["A2"]
        for p, e in enumerate(ents):
            if (e["type"] == "ATTR" and e["text"] == a2 and e["text"] != tail_text):
                rels.append({
                    "head": fills["H"], "head_idx": hi,
                    "tail": a2, "tail_idx": p,
                    "key": key, "label": REL_LABELS[key],
                })
                break
    return {"text": text, "entities": ents, "relations": rels}


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #

rng = random.Random(SEED)


def generate_rel_rows(per_key: int, used: set[str], blocked: set[str],
                      max_tries_factor: int = 80) -> list[dict]:
    rows: list[dict] = []
    counter = 0
    for rule in RELATION_RULES:
        key = rule.key
        frames = FRAMES.get(key)
        if not frames:
            continue
        got = 0
        tries = 0
        limit = max(per_key * max_tries_factor, 5000)
        while got < per_key and tries < limit:
            tries += 1
            frame = rng.choice(frames)
            picked = _fill_slots(frame, rule)
            if not picked:
                continue
            fills, pool_type = picked
            if (pool_type.get("H") not in rule.head_types
                    or pool_type.get("__TAIL_TYPE__") not in rule.tail_types):
                continue
            rendered = _render(frame["t"], fills, rule, key, pool_type)
            if not rendered:
                continue
            ntext = norm_text(rendered["text"])
            if not ntext or ntext in used or ntext in blocked:
                continue
            used.add(ntext)
            counter += 1
            rows.append({
                "id": f"tmpl-rel-{counter:06d}",
                "text": rendered["text"],
                "source": "template",
                "ok": True,
                "entities": rendered["entities"],
                "relations": rendered["relations"],
            })
            got += 1
    return rows


def generate_ner_neg_rows(n: int, used: set[str], blocked: set[str],
                          max_tries: int = 200000) -> list[dict]:
    rows: list[dict] = []
    got = 0
    tries = 0
    counter = 0
    while got < n and tries < max_tries:
        tries += 1
        tpl, slot_types = rng.choice(_NER_NEG_FRAMES)
        parts = _PH.split(tpl)
        text = ""
        ents: list[dict] = []
        seen_vals: set[str] = set()
        ok = True
        for i, part in enumerate(parts):
            if i % 2 == 0:
                text += part
                continue
            slot = part
            etype = slot_types.get(slot)
            if not etype:
                ok = False
                break
            pool = _pool(etype)
            val = rng.choice(pool)
            if val in seen_vals:
                ok = False
                break
            seen_vals.add(val)
            st = len(text)
            text += val
            ents.append({"text": val, "type": etype, "start": st, "end": len(text)})
        if not ok:
            continue
        # 负例必须真的是规则引擎的零关系句，否则训练标签会和推理矛盾
        if analyze(text).get("relations"):
            continue
        ntext = norm_text(text)
        if not ntext or ntext in used or ntext in blocked:
            continue
        used.add(ntext)
        counter += 1
        rows.append({
            "id": f"tmpl-neg-{counter:06d}",
            "text": text,
            "source": "template_neg",
            "ok": True,
            "entities": ents,
            "relations": [],
        })
        got += 1
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-key", type=int, default=1500,
                    help="每个关系 key 生成多少条模板句（默认 1500 × 28 = 42,000）")
    ap.add_argument("--ner-neg", type=int, default=3500,
                    help="实体丰富但零关系的模板负例句数")
    ap.add_argument("--out", default=str(OUT_PATH))
    args = ap.parse_args()

    blocked = _eval_norms()
    # 与现有语料（DeepSeek 合成 + 开源）按归一化文本查重，避免重复句
    blocked |= _corpus_norms()
    used: set[str] = set()

    rel_rows = generate_rel_rows(args.per_key, used, blocked)
    neg_rows = generate_ner_neg_rows(args.ner_neg, used, blocked)

    out = Path(args.out)
    with out.open("w", encoding="utf-8") as fh:
        for r in rel_rows + neg_rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    c = Counter(r["relations"][0]["key"] for r in rel_rows if r["relations"])
    print(f"[gen_templates] relation rows: {len(rel_rows)} (per-key min={min(c.values())}, max={max(c.values())})")
    print(f"[gen_templates] negative rows: {len(neg_rows)}")
    print(f"[gen_templates] entity types: {dict(Counter(e['type'] for r in rel_rows + neg_rows for e in r['entities']))}")
    print(f"[gen_templates] saved -> {out}")


if __name__ == "__main__":
    main()
