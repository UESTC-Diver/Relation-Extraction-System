# -*- coding: utf-8 -*-
"""数据层回归：FTS5 中文检索、增量统计一致性、健康检查字段、快照校正。

v3.0 精简后批量抽取、自定义触发词与规则实验室已下线，本文件只保留
仍在主干上的数据一致性断言。
"""

from __future__ import annotations

from app import db

TEXT_A = "腾讯控股宣布收购搜狗公司，搜狗将成为腾讯控股的全资子公司。"
TEXT_B = "阿里巴巴集团投资饿了么公司，双方签署战略合作协议。"


# ---------- 全文检索 ----------

def test_fts5_chinese_substring_search(client):
    client.post("/api/extract", json={"text": TEXT_A, "title": "腾讯收购搜狗"})
    client.post("/api/extract", json={"text": TEXT_B, "title": "阿里投资饿了么"})
    # 4 字关键词走 trigram MATCH；2 字关键词回退 LIKE，两条路径结果一致
    for keyword, expected in [("搜狗公司", 1), ("战略合作协议", 1), ("搜狗", 1)]:
        hit = client.get("/api/records", params={"keyword": keyword}).json()
        assert hit["total"] == expected, keyword
    assert client.get("/api/records", params={"keyword": "完全不存在的词"}).json()["total"] == 0


def test_search_with_fts_metacharacters_still_works(client):
    client.post("/api/extract", json={"text": TEXT_A, "title": "腾讯收购搜狗"})
    # 含 FTS 语法字符时不能让整次搜索抛 500
    r = client.get("/api/records", params={"keyword": '" OR * '})
    assert r.status_code == 200


# ---------- 增量统计 ----------

def _truth():
    with db.connect() as conn:
        row = conn.execute(
            """SELECT COUNT(*) AS records,
                      COALESCE(SUM(char_count), 0) AS chars,
                      COALESCE(SUM(entity_count), 0) AS entities,
                      COALESCE(SUM(relation_count), 0) AS relations
               FROM records"""
        ).fetchone()
    return dict(row)


def test_counters_stay_in_sync_through_writes(client):
    r1 = client.post("/api/extract", json={"text": TEXT_A}).json()["record_id"]
    client.post("/api/extract", json={"text": TEXT_B})
    stats = client.get("/api/stats").json()
    truth = _truth()
    assert (stats["records"], stats["relations"], stats["chars"]) == (
        truth["records"], truth["relations"], truth["chars"]
    )

    # 人工校正把关系清空：计数要跟着减，而不是等 5 秒缓存过期才对
    client.put(f"/api/records/{r1}/relations", json={"relations": []})
    assert client.get("/api/stats").json()["relations"] == _truth()["relations"]

    client.delete(f"/api/records/{r1}")
    stats = client.get("/api/stats").json()
    assert stats["records"] == _truth()["records"] == 1
    assert stats["relations"] == _truth()["relations"]

    client.delete("/api/records")
    assert client.get("/api/stats").json()["records"] == 0
    assert _truth()["records"] == 0


# ---------- 健康信息 / 快照校正 ----------

def test_health_reports_runtime_details(client):
    data = client.get("/api/health").json()
    assert data["status"] == "ok"
    assert data["relation_types"] == 19
    assert data["version"]
    assert data["full_text_search"] is True
    assert data["max_concurrent_extract"] >= 1
    assert "db_size_bytes" in data


def test_save_snapshot_with_manual_relations(client):
    result = client.post("/api/extract", json={"text": TEXT_A, "save": False}).json()["result"]
    result["relations"] = [{
        "head": "腾讯控股", "head_type": "ORG", "relation": "acquire",
        "tail": "搜狗公司", "tail_type": "ORG", "confidence": 1.0,
        "evidence": TEXT_A, "trigger": "人工校正", "rule_base": "manual",
    }]
    r = client.post("/api/records", json={"title": "校正副本", "result": result})
    assert r.status_code == 200
    detail = client.get(f"/api/records/{r.json()['record_id']}").json()
    assert detail["relation_count"] == 1
    assert detail["relations"][0]["rule_base"] == "manual"
