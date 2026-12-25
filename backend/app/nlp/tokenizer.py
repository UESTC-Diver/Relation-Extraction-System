# -*- coding: utf-8 -*-
"""中文分句与分词基础能力。

* ``split_sentences`` —— 按中文标点切分句子，保留偏移量，供前端高亮定位
* ``tokenize`` —— 基于 jieba 的词性标注，叠加领域自定义词典
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import jieba
import jieba.posseg as pseg

_DICT_LOADED = False

# 句子结束符（保留在句子内部）
_SENT_END = "。！？!?；;\n"
# 过短的句子片段（如引号残留）合并到上一句
_MIN_SENT_LEN = 6


@dataclass
class Sentence:
    index: int
    start: int
    end: int
    text: str


@dataclass
class Token:
    text: str
    flag: str
    start: int
    end: int


_TYPE_TO_TAG = {"ORG": "nt", "PERSON": "nr", "LOC": "ns", "PRODUCT": "nz"}
_TAG_FREQ = {"nt": 20000, "nr": 20000, "ns": 20000, "nz": 12000}
# 当前由本系统注入 jieba 的词 -> 词性；用于增量同步与撤销，避免请求间串味
_INJECTED: dict[str, str] = {}
# jieba 初始默认词典快照：撤销注入时必须恢复原词频，不能用 del_word 直接清零
_DEFAULT_FREQ: dict[str, int] = {}
_DEFAULT_TAG: dict[str, str] = {}


def _restore_default_word(word: str) -> None:
    """把曾被本系统覆盖的词恢复为 jieba 初始状态。"""
    freq = _DEFAULT_FREQ.get(word, 0)
    if freq > 0:
        old = jieba.dt.FREQ.get(word, 0)
        jieba.dt.FREQ[word] = freq
        jieba.dt.total += freq - old
        tag = _DEFAULT_TAG.get(word)
        if tag:
            jieba.dt.user_word_tag_tab[word] = tag
        else:
            jieba.dt.user_word_tag_tab.pop(word, None)
    else:
        jieba.del_word(word)
    jieba.finalseg.Force_Split_Words.discard(word)


def _load_dict() -> None:
    global _DICT_LOADED
    if _DICT_LOADED:
        return
    jieba.initialize()
    global _DEFAULT_FREQ, _DEFAULT_TAG
    _DEFAULT_FREQ = dict(jieba.dt.FREQ)
    _DEFAULT_TAG = dict(jieba.dt.user_word_tag_tab)
    _DICT_LOADED = True
    sync_jieba_dictionary()


def sync_jieba_dictionary(custom_terms: list[dict] | None = None) -> tuple[str, ...]:
    """按当前活动领域包 + 用户自定义词同步 jieba 分词词典。

    既注入新词，也撤销上一轮注入但本轮不再需要的词，保证不同请求的
    自定义词与领域包不会串味。用户词优先级高于领域包；jieba 默认词典
    已有的普通词（如「棒棒糖」）不覆盖词性，实体层靠 custom_terms 命中。
    """
    global _DICT_LOADED, _INJECTED, _DEFAULT_FREQ, _DEFAULT_TAG
    if not _DICT_LOADED:
        jieba.initialize()
        _DEFAULT_FREQ = dict(jieba.dt.FREQ)
        _DEFAULT_TAG = dict(jieba.dt.user_word_tag_tab)
        _DICT_LOADED = True
    from . import lexicon

    words: dict[str, str] = {}
    for etype, tag in _TYPE_TO_TAG.items():
        for word in getattr(lexicon, f"{etype}_GAZETTEER"):
            words[word] = tag
    for item in custom_terms or []:
        word = str(item.get("text", "")).strip()
        tag = _TYPE_TO_TAG.get(str(item.get("type", "")).strip().upper())
        if not (word and tag and len(word) >= 2):
            continue
        if word in _DEFAULT_FREQ and word not in words:
            continue  # 默认词保持原词频与词性，custom_terms 已在实体层直接命中
        words[word] = tag
    if words == _INJECTED:
        return ()
    for word in list(_INJECTED):
        if word not in words:
            _restore_default_word(word)
    added: list[str] = []
    for word, tag in words.items():
        if _INJECTED.get(word) != tag:
            _restore_default_word(word)
            jieba.add_word(word, freq=_TAG_FREQ[tag], tag=tag)
            added.append(word)
    _INJECTED = words
    return tuple(added)


def warmup() -> None:
    """预加载词典，避免首个请求超时。"""
    _load_dict()


def split_sentences(text: str) -> list[Sentence]:
    """按标点切句，返回带原文偏移的句子列表。"""
    sentences: list[Sentence] = []
    buf_start = 0
    buf: list[str] = []
    for i, ch in enumerate(text):
        buf.append(ch)
        if ch in _SENT_END:
            piece = "".join(buf)
            if piece.strip():
                sentences.append(Sentence(len(sentences), buf_start, i + 1, piece))
            buf = []
            buf_start = i + 1
    tail = "".join(buf)
    if tail.strip():
        sentences.append(Sentence(len(sentences), buf_start, len(text), tail))

    # 合并过短片段，避免 "。" 前只有标点导致的碎片
    merged: list[Sentence] = []
    for s in sentences:
        if merged and len(s.text.strip(" \t\r\n")) < _MIN_SENT_LEN:
            prev = merged[-1]
            merged[-1] = Sentence(prev.index, prev.start, s.end, text[prev.start:s.end])
        else:
            merged.append(s)
    for i, s in enumerate(merged):
        merged[i] = Sentence(i, s.start, s.end, text[s.start:s.end])
    return merged


def tokenize(text: str) -> list[Token]:
    """jieba 词性标注，返回带偏移的词序列。"""
    _load_dict()
    tokens: list[Token] = []
    cursor = 0
    for word, flag in pseg.cut(text):
        start = text.find(word, cursor)
        if start < 0:  # 理论上不会发生
            start = cursor
        end = start + len(word)
        tokens.append(Token(word, flag, start, end))
        cursor = end
    return tokens


def normalize_space(text: str) -> str:
    return re.sub(r"[ \t\u3000]+", " ", text).strip()
