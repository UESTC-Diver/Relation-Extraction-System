# -*- coding: utf-8 -*-
"""jieba nr 标签过滤：常见词被误标人名时不再当成 PERSON，真实人名保留。"""

from app.nlp.pipeline import analyze


def test_common_word_tagged_nr_not_person():
    r = analyze("王者荣耀主播顺子在抖王杯赛中表现出色")
    bad = [e for e in r["entities"] if e["text"] == "荣耀" and e["type"] == "PERSON"]
    assert bad == []


def test_real_person_name_still_recognized():
    r = analyze("李四任职于腾讯公司")
    persons = [e["text"] for e in r["entities"] if e["type"] == "PERSON"]
    assert "李四" in persons
    assert any(x["head"] == "李四" and x["relation"] == "employ" for x in r["relations"])
