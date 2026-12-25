# -*- coding: utf-8 -*-
"""控股关系与零主语分句的回归测试（对应 REPORT.md §6.2 / §6.3）。"""

from app.nlp.evaluation import normalize, same_entity
from app.nlp.pipeline import analyze


def _has(text: str, head: str, rel: str, tail: str) -> bool:
    for r in analyze(text)["relations"]:
        if r["relation"] == rel and same_entity(normalize(r["head"]), normalize(head)) \
                and same_entity(normalize(r["tail"]), normalize(tail)):
            return True
    return False


def _rels(text: str, rel: str) -> list[tuple[str, str]]:
    return [(r["head"], r["tail"]) for r in analyze(text)["relations"] if r["relation"] == rel]


# ---- 控股 ----

def test_control_nominal_dui_de():
    text = "10月，珠海格力集团有限公司宣布已完成对珠海银隆新能源有限公司的控股，持股比例达到51%。"
    assert _has(text, "珠海格力集团有限公司", "control", "珠海银隆新能源有限公司")


def test_control_wancheng_dui():
    text = "2022年，中国宝武钢铁集团有限公司完成对重庆钢铁股份有限公司的控股，成为其实际控制人。"
    assert _has(text, "中国宝武钢铁集团有限公司", "control", "重庆钢铁股份有限公司")


def test_control_indirect_verb():
    text = "京东集团通过旗下子公司间接控股达达集团，持股比例超过50%。"
    assert _has(text, "京东集团", "control", "达达集团")
    # 同一对机构不再重复抽出方向易错的「子公司」关系
    assert not _rels(text, "subsidiary")


def test_control_does_not_cross_clause():
    # 控股模板不能跨逗号把前一分句的机构配给后一分句
    text = "腾讯宣布了新的财报，阿里巴巴控股了一家初创公司。"
    assert ("腾讯", "阿里巴巴") not in _rels(text, "control")


def test_tencent_holding_name_not_trigger():
    # 「腾讯控股」是机构名，不是控股动作
    text = "腾讯控股有限公司总部位于深圳。"
    assert not _rels(text, "control")


# ---- 零主语分句 ----

def test_zero_subject_locate():
    text = "故宫博物院隶属于文化和旅游部，位于北京市东城区景山前街4号。"
    assert _has(text, "故宫博物院", "belong", "文化和旅游部")
    assert _has(text, "故宫博物院", "locate", "北京市东城区")
    assert not _has(text, "文化和旅游部", "locate", "北京市东城区")


def test_explicit_subject_not_overridden():
    # 分句自带主语时不走零主语继承
    text = "华为与比亚迪签署合作协议，比亚迪位于深圳。"
    assert not _has(text, "华为", "locate", "深圳")
