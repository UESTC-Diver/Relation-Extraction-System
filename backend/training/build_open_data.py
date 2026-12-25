# -*- coding: utf-8 -*-
"""把开源数据集转换成项目统一标注格式（与 prelabel.py 的 labels.jsonl 同构）。

输入（backend/training/raw/）：
    duie_sample.json.zip / duie_dev.json.zip / duie_schema.zip  —— DuIE 2.0 子集
    cluener.zip                                                 —— CLUENER2020

输出（backend/training/open/）：
    open_ner.jsonl  {"id","source","text","entities":[{text,type,start,end}]}
    open_rel.jsonl  {"id","source","text","entities":[...],
                     "relations":[{head,head_idx,tail,tail_idx,key,label}]}

只做「原始标签 -> 我们的 8 类实体 / 28 个关系 key」的映射与偏移回算，
不做去重/切分/负采样（这些在 build_dataset.py 里做）。
"""

from __future__ import annotations

import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]  # backend/
TRAIN_DIR = BASE / "training"
RAW_DIR = TRAIN_DIR / "raw"
OUT_DIR = TRAIN_DIR / "open"

sys.path.insert(0, str(BASE))
from app.nlp.lexicon import RELATION_RULES  # noqa: E402

REL_LABELS = {r.key: r.label for r in RELATION_RULES}

# ---------------------------------------------------------------- DuIE 类型映射

DUIE_TYPE_MAP = {
    # PERSON
    "人物": "PERSON", "历史人物": "PERSON", "娱乐人物": "PERSON",
    # ORG
    "机构": "ORG", "企业": "ORG", "学校": "ORG", "企业/品牌": "ORG", "政府机构": "ORG",
    # LOC
    "行政区": "LOC", "景点": "LOC", "地点": "LOC", "城市": "LOC", "国家": "LOC",
    # PRODUCT
    "影视作品": "PRODUCT", "歌曲": "PRODUCT", "图书作品": "PRODUCT",
    "文学作品": "PRODUCT", "电视综艺": "PRODUCT", "音乐专辑": "PRODUCT", "作品": "PRODUCT",
    # TIME / MONEY
    "Date": "TIME", "Number": "MONEY",
    # CONCEPT
    "奖项": "CONCEPT", "语言": "CONCEPT", "气候": "CONCEPT", "学科专业": "CONCEPT",
}

# predicate -> (我们的关系 key, 是否翻转主客)
# 说明：DuIE 的 direction 是「主语→宾语」；翻转表示句中实际表达的主语要换成宾语。
# 只收语义能对得上的映射；对不上的谓词整条丢弃（宁缺毋滥）。
DUIE_PRED_MAP = {
    # 亲属（对称）
    "父亲": ("kin", False), "母亲": ("kin", False),
    "妻子": ("kin", False), "丈夫": ("kin", False),
    # 毕业 / 任职 / 成立 / 总部
    "毕业院校": ("graduate", False),
    "总部地点": ("headquarter", False),
    "成立日期": ("founded_at", False),
    "创始人": ("found", True),     # DuIE: 企业→人物；我们: 人物→企业
    "董事长": ("appoint", False),   # DuIE: 企业→人物；我们: 组织→人物
    "校长": ("appoint", False),
    # 创作（DuIE 均为 作品→人物，需翻转成 人物→作品）
    "作者": ("author", True),
    "编剧": ("author", True),
    "作曲": ("author", True),
    "作词": ("author", True),
    # 动作类（人→作品/作品→人 统一翻转成 人物→作品）
    "导演": ("action", True),
    "主演": ("action", True),
    "歌手": ("action", True),
    "主持人": ("action", True),
    "配音": ("action", True),
    "饰演": ("action", True),
    "主角": ("action", True),
    "嘉宾": ("action", True),
    "制片人": ("action", True),
}

# CLUENER -> 我们的实体类型；position（职位）不在 8 类里，丢弃
CLUENER_TYPE_MAP = {
    "name": "PERSON",
    "company": "ORG", "organization": "ORG", "government": "ORG",
    "address": "LOC", "scene": "LOC",
    "game": "PRODUCT", "book": "PRODUCT", "movie": "PRODUCT",
}


def _val(x):
    """DuIE 某些字段是 {"@value": ...} 结构，统一取字符串值。"""
    if isinstance(x, dict):
        return str(x.get("@value") or "").strip()
    return str(x or "").strip()


def _json_lines(raw: bytes):
    for line in raw.decode("utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def _assign_spans(text: str, mentions: list[tuple[str, str]]) -> list[dict]:
    """mentions: [(片段, 我们的类型)]；长片段优先占位，返回不重叠的实体列表。"""
    occupied = [False] * len(text)
    ents: list[dict] = []
    seen_span: set[tuple[int, int, str]] = set()
    # 去重 + 长优先
    uniq = sorted({(m, t) for m, t in mentions if m}, key=lambda x: (-len(x[0]), x[0]))
    for frag, typ in uniq:
        start = 0
        while True:
            i = text.find(frag, start)
            if i < 0:
                break
            j = i + len(frag)
            start = i + 1
            if any(occupied[i:j]):
                continue
            for k in range(i, j):
                occupied[k] = True
            sig = (i, j, typ)
            if sig in seen_span:
                continue
            seen_span.add(sig)
            ents.append({"text": frag, "type": typ, "start": i, "end": j})
    ents.sort(key=lambda e: e["start"])
    return ents


def load_duie() -> tuple[list[dict], list[dict]]:
    """返回 (ner_rows, rel_rows)。"""
    ner_rows: list[dict] = []
    rel_rows: list[dict] = []
    splits = [
        ("duie_sample.json.zip", "duie_sample.json/duie_sample.json"),
        ("duie_dev.json.zip", "duie_dev.json/duie_dev.json"),
    ]
    for zn, inner in splits:
        zf = zipfile.ZipFile(RAW_DIR / zn)
        for idx, row in enumerate(_json_lines(zf.read(inner))):
            text = str(row.get("text") or "").strip()
            if len(text) < 4:
                continue
            mentions: list[tuple[str, str]] = []
            triples: list[tuple[str, str, str]] = []  # (S, P, O) 原始
            for spo in row.get("spo_list") or []:
                p = _val(spo.get("predicate"))
                s = _val(spo.get("subject"))
                o = _val(spo.get("object"))
                st = _val(spo.get("subject_type"))
                ot = _val(spo.get("object_type"))
                if not (s and o and p):
                    continue
                ms, mo = DUIE_TYPE_MAP.get(st), DUIE_TYPE_MAP.get(ot)
                if ms:
                    mentions.append((s, ms))
                if mo:
                    mentions.append((o, mo))
                triples.append((s, p, o))
            if not mentions:
                continue
            ents = _assign_spans(text, mentions)
            if not ents:
                continue
            # 文本片段 -> 实体下标（同片段取第一个）
            by_text: dict[str, int] = {}
            for i, e in enumerate(ents):
                by_text.setdefault(e["text"], i)

            rels: list[dict] = []
            seen_sig: set[tuple[int, int, str]] = set()
            for s, p, o in triples:
                spec = DUIE_PRED_MAP.get(p)
                if not spec:
                    continue
                key, flip = spec
                head_txt, tail_txt = (o, s) if flip else (s, o)
                if head_txt == tail_txt:
                    continue
                hi, ti = by_text.get(head_txt), by_text.get(tail_txt)
                if hi is None or ti is None or hi == ti:
                    continue
                sig = (hi, ti, key)
                if sig in seen_sig:
                    continue
                seen_sig.add(sig)
                rels.append({
                    "head": head_txt, "head_idx": hi,
                    "tail": tail_txt, "tail_idx": ti,
                    "key": key, "label": REL_LABELS[key],
                })

            base = {"id": f"duie-{idx}", "source": "duie", "text": text}
            ner_rows.append({**base, "entities": ents})
            if rels:
                rel_rows.append({**base, "entities": ents, "relations": rels})
    return ner_rows, rel_rows


def load_cluener() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    zf = zipfile.ZipFile(RAW_DIR / "cluener.zip")
    for split in ("train", "dev", "test"):
        rows: list[dict] = []
        for idx, row in enumerate(_json_lines(zf.read(f"{split}.json"))):
            text = str(row.get("text") or "").strip()
            if not text:
                continue
            ents: list[dict] = []
            for typ, by_frag in (row.get("label") or {}).items():
                our = CLUENER_TYPE_MAP.get(typ)
                if not our:
                    continue
                for frag, spans in (by_frag or {}).items():
                    for span in spans or []:
                        if not isinstance(span, (list, tuple)) or len(span) != 2:
                            continue
                        s, e = int(span[0]), int(span[1])
                        # CLUENER 的 end 是闭区间，转成半开区间
                        if not (0 <= s <= e < len(text)):
                            continue
                        if text[s:e + 1] != frag:
                            # 以偏移为准，文本对不上时跳过（防脏数据）
                            continue
                        ents.append({"text": frag, "type": our, "start": s, "end": e + 1})
            # 重叠去重：长优先
            ents.sort(key=lambda x: (-(x["end"] - x["start"]), x["start"]))
            keep: list[dict] = []
            for e in ents:
                if all(e["end"] <= k["start"] or k["end"] <= e["start"] for k in keep):
                    keep.append(e)
            keep.sort(key=lambda e: e["start"])
            if not keep:
                continue
            rows.append({
                "id": f"cluener-{split}-{idx}", "source": "cluener", "text": text,
                "entities": keep,
            })
        out[split] = rows
    return out


def load_msra() -> dict[str, list[dict]]:
    """MSRA NER（字符级 BIO，PER/ORG/LOC）-> train/test 句列表。"""
    tag_map = {"PER": "PERSON", "ORG": "ORG", "LOC": "LOC"}
    out: dict[str, list[dict]] = {}
    for split in ("train", "test"):
        path = RAW_DIR / "msra" / f"msra_{split}_bio.txt"
        rows: list[dict] = []
        if not path.exists():
            out[split] = rows
            continue
        text_parts: list[str] = []
        ents: list[dict] = []
        cur: dict | None = None
        offset = 0

        def flush_sent() -> None:
            nonlocal text_parts, ents, cur, offset
            if cur is not None:
                ents.append(cur)
                cur = None
            text = "".join(text_parts)
            if text and ents:
                keep = [
                    e for e in ents
                    if 0 <= e["start"] < e["end"] <= len(text)
                    and text[e["start"]:e["end"]] == e["text"]
                ]
                # 不重叠：长优先（正常 BIO 不会重叠）
                keep.sort(key=lambda x: (-(x["end"] - x["start"]), x["start"]))
                picked: list[dict] = []
                for e in keep:
                    if all(e["end"] <= k["start"] or k["end"] <= e["start"] for k in picked):
                        picked.append(e)
                picked.sort(key=lambda e: e["start"])
                if picked:
                    rows.append({
                        "id": f"msra-{split}-{len(rows)}", "source": "msra",
                        "text": text, "entities": picked,
                    })
            text_parts = []
            ents = []
            offset = 0

        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                flush_sent()
                continue
            parts = line.split("\t")
            tok = parts[0]
            tag = parts[1] if len(parts) > 1 else "O"
            if not tok:
                continue
            start, end = offset, offset + len(tok)
            if tag.startswith("B-"):
                if cur is not None:
                    ents.append(cur)
                typ = tag_map.get(tag[2:], "ORG")
                cur = {"text": tok, "type": typ, "start": start, "end": end}
            elif tag.startswith("I-"):
                typ = tag_map.get(tag[2:], "ORG")
                if cur is not None and cur["type"] == typ:
                    cur["text"] += tok
                    cur["end"] = end
                else:
                    if cur is not None:
                        ents.append(cur)
                    cur = {"text": tok, "type": typ, "start": start, "end": end}
            else:
                if cur is not None:
                    ents.append(cur)
                    cur = None
            text_parts.append(tok)
            offset = end
        flush_sent()  # 文件末尾最后一句
        out[split] = rows
    return out


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    duie_ner, duie_rel = load_duie()
    clu = load_cluener()
    msra = load_msra()

    def dump(path: Path, rows: list[dict]):
        with path.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    dump(OUT_DIR / "duie_ner.jsonl", duie_ner)
    dump(OUT_DIR / "duie_rel.jsonl", duie_rel)
    for split, rows in clu.items():
        dump(OUT_DIR / f"cluener_{split}.jsonl", rows)
    for split, rows in msra.items():
        dump(OUT_DIR / f"msra_{split}.jsonl", rows)

    ent_c = Counter(e["type"] for r in duie_ner for e in r["entities"])
    rel_c = Counter(x["key"] for r in duie_rel for x in r["relations"])
    print(f"[duie] ner {len(duie_ner)} 句 / rel {len(duie_rel)} 句 / 关系 {sum(rel_c.values())} 条")
    print("  实体类型:", ent_c.most_common())
    print("  关系分布:", rel_c.most_common())
    for split, rows in clu.items():
        c = Counter(e["type"] for r in rows for e in r["entities"])
        print(f"[cluener:{split}] {len(rows)} 句 实体 {sum(c.values())} 类型 {c.most_common()}")
    for split, rows in msra.items():
        c = Counter(e["type"] for r in rows for e in r["entities"])
        print(f"[msra:{split}] {len(rows)} 句 实体 {sum(c.values())} 类型 {c.most_common()}")


if __name__ == "__main__":
    main()
