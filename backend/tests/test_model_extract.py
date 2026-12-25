# -*- coding: utf-8 -*-
"""marker_v1 实体标记格式的单元测试（训练端与推理端必须逐字符一致）。"""

from app.nlp import model_extract


def test_build_marked_head_before_tail():
    text = "王者荣耀主播顺子在抖王杯赛中表现出色"
    head = {"start": 6, "end": 8, "type": "PERSON"}
    tail = {"start": 9, "end": 13, "type": "CONCEPT"}
    marked = model_extract.build_marked(text, head, tail)
    assert marked == (
        "王者荣耀主播<e1><t:PERSON>顺子</e1>在"
        "<e2><t:CONCEPT>抖王杯赛</e2>中表现出色"
    )


def test_build_marked_tail_before_head_keeps_roles():
    text = "腾讯公司收购了搜狗公司"
    head = {"start": 7, "end": 11, "type": "ORG"}
    tail = {"start": 0, "end": 4, "type": "ORG"}
    marked = model_extract.build_marked(text, head, tail)
    assert marked == (
        "<e2><t:ORG>腾讯公司</e2>收购了<e1><t:ORG>搜狗公司</e1>"
    )


def test_build_marked_rejects_overlap_out_of_range_and_bad_type():
    text = "王者荣耀主播顺子"
    # 重叠
    assert model_extract.build_marked(
        text, {"start": 0, "end": 4, "type": "PRODUCT"},
        {"start": 2, "end": 4, "type": "PERSON"},
    ) is None
    # 越界
    assert model_extract.build_marked(
        text, {"start": 0, "end": 4, "type": "PRODUCT"},
        {"start": 0, "end": 99, "type": "PERSON"},
    ) is None
    # 非法实体类型
    assert model_extract.build_marked(
        text, {"start": 0, "end": 4, "type": "UNKNOWN"},
        {"start": 6, "end": 8, "type": "PERSON"},
    ) is None


def test_marker_tokens_complete():
    toks = set(model_extract.MARKER_TOKENS)
    assert {"<e1>", "</e1>", "<e2>", "</e2>"} <= toks
    for t in model_extract.ENTITY_TYPES:
        assert f"<t:{t}>" in toks


def test_is_interrogative_detects_questions_only():
    for q in ("天气很冷吗", "他很聪明吗？", "他是不是学生", "她有没有孩子", "你去哪儿?"):
        assert model_extract.is_interrogative(q) is True, q
    for s in ("天气很冷", "小明是学生。", "公司总部位于上海", "他很聪明呢"):
        # 「呢」结尾按疑问/语气处理，单独验证不在此列
        if s.endswith("呢"):
            assert model_extract.is_interrogative(s) is True
        else:
            assert model_extract.is_interrogative(s) is False, s


def test_attr_relation_valid_rejects_negation_question_and_degree():
    # 否定性质不成立
    assert model_extract.attr_relation_valid(
        "小明不聪明", {"start": 0, "end": 2}, {"start": 3, "end": 5}
    ) is False
    assert model_extract.attr_relation_valid(
        "这朵花不漂亮", {"start": 0, "end": 3}, {"start": 4, "end": 6}
    ) is False
    # 单独的否定词被当成属性实体也不成立
    assert model_extract.attr_relation_valid(
        "这朵花不漂亮", {"start": 0, "end": 3}, {"start": 3, "end": 4}
    ) is False
    # 「V 得 补语」程度补语不成立
    assert model_extract.attr_relation_valid(
        "小王跑得很快", {"start": 0, "end": 2}, {"start": 4, "end": 6}
    ) is False
    # 肯定属性句成立，含「不」的固定肯定词（不错）不误杀
    assert model_extract.attr_relation_valid(
        "天气很冷", {"start": 0, "end": 2}, {"start": 3, "end": 4}
    ) is True
    assert model_extract.attr_relation_valid(
        "生意不错", {"start": 0, "end": 2}, {"start": 2, "end": 4}
    ) is True
