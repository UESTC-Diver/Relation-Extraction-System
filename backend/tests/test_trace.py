# -*- coding: utf-8 -*-
"""分步追踪回归：快照阶段完整、断点定位准确、结果与 analyze 一致。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.nlp.pipeline import analyze
from app.nlp.trace import trace_analyze

TEXT = "猪猪侠钟情于棒棒糖"
TERMS = [
    {"text": "猪猪侠", "type": "PERSON"},
    {"text": "棒棒糖", "type": "PRODUCT"},
]
RELATIONS = [{
    "key": "like", "label": "喜爱",
    "head_types": ["PERSON"], "tail_types": ["PRODUCT"],
    "triggers": ["钟情于"],
}]


@pytest.fixture(autouse=True)
def reset_engine():
    yield
    analyze("重置")


def test_trace_stages_and_breakpoint():
    data = trace_analyze("甲乙丙丁")
    stages = {s["key"]: s for s in data["stages"]}
    assert list(stages) == [
        "sentences", "tokens", "entities", "pronouns", "templates", "triggers",
        "copula", "attr", "dedupe",
    ]
    assert stages["sentences"]["status"] == "ok"
    assert stages["tokens"]["data"][0] == {"text": "甲乙丙丁", "flag": "nz", "start": 0, "end": 4}
    assert stages["entities"]["status"] == "error"
    assert stages["triggers"]["status"] == "error"
    assert data["result"]["relations"] == []


def test_trace_with_custom_config_matches_analyze():
    kwargs = {"custom_terms": TERMS, "custom_relations": RELATIONS}
    data = trace_analyze(TEXT, **kwargs)
    stages = {s["key"]: s for s in data["stages"]}
    assert stages["entities"]["status"] == "ok"
    assert data["stages"][1]["data"][0] == {
        "text": "猪猪侠", "flag": "nr", "start": 0, "end": 3,
    }
    assert stages["dedupe"]["data"]["final"][0]["relation"] == "like"
    expected = analyze(TEXT, **kwargs)
    data["result"]["stats"].pop("elapsed_ms")
    expected["stats"].pop("elapsed_ms")
    assert data["result"] == expected


def test_trace_matches_analyze_on_real_news():
    text = "9月5日，腾讯控股宣布以每股58美元的价格收购搜狗公司全部流通股。"
    data = trace_analyze(text)
    expected = analyze(text)
    data["result"]["stats"].pop("elapsed_ms")
    expected["stats"].pop("elapsed_ms")
    assert data["result"] == expected
    assert ("腾讯控股", "acquire", "搜狗公司") in [
        (r["head"], r["relation"], r["tail"]) for r in data["result"]["relations"]
    ]


def test_trace_api():
    client = TestClient(app)
    # 默认无配置：通用关系 fond 已内置，猪猪侠 / 棒棒糖由触发词回填补齐
    resp = client.post("/api/trace", json={"text": "猪猪侠爱吃棒棒糖", "use_user_config": False})
    assert resp.status_code == 200
    stages = resp.json()["stages"]
    assert len(stages) == 9
    assert stages[2]["status"] == "ok"
    assert resp.json()["result"]["relations"][0]["relation"] == "fond"
    assert client.post("/api/trace", json={"text": "  "}).status_code == 400
