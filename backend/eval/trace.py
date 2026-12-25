# -*- coding: utf-8 -*-
"""分步追踪命令行：逐阶段打印中间结果，定位抽取在哪一步失手。

用法：
    python eval/trace.py "猪猪侠爱吃棒棒糖"
    python eval/trace.py "9月5日，腾讯控股宣布收购搜狗公司。" --json
    python eval/trace.py "猪猪侠爱吃棒棒糖" --config
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.nlp.trace import trace_analyze  # noqa: E402
from app.nlp.user_config import config_to_kwargs, load_user_config  # noqa: E402

_STATUS = {"ok": "OK  ", "warn": "WARN", "error": "FAIL"}


def main() -> None:
    parser = argparse.ArgumentParser(description="中文抽取流水线分步追踪")
    parser.add_argument("text", help="待追踪文本")
    parser.add_argument("--json", action="store_true", help="输出完整 JSON 快照")
    parser.add_argument("--config", action="store_true", help="应用已保存的通用领域配置")
    args = parser.parse_args()

    kwargs = config_to_kwargs(load_user_config()) if args.config else {}
    data = trace_analyze(args.text, **kwargs)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    print(f"文本：{data['text']}")
    print(f"活动领域包：{', '.join(data['active_packs'])}")
    print("-" * 72)
    for stage in data["stages"]:
        print(f"[{_STATUS.get(stage['status'], '?')}] {stage['title']}：{stage['summary']}")
        if stage["note"]:
            print(f"       {stage['note']}")
    print("-" * 72)
    rels = data["result"]["relations"]
    print(f"最终：{len(rels)} 条三元组")
    for r in rels:
        print(f"  {r['head']} —{r['relation_label']}→ {r['tail']}（{r['trigger']}，{r['confidence']}）")


if __name__ == "__main__":
    main()
