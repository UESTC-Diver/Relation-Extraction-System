# 深度学习通道：数据、训练与评测记录（3.12.0）

> 目标：在规则引擎之外验证「开源数据 + 微调小模型」这条路线能不能补规则漏抽的关系。
> 结论先说：**数据管道和模型都跑通了，但第一版模型还不足以超过规则引擎**——因此它以
> **可选通道**形式接入（默认关闭，模型缺失自动跳过），规则链路保持原有指标不变。

## 1. 数据来源与规模

| 来源 | 原始规模 | 用途 | 获取方式 |
| --- | --- | --- | --- |
| **DuIE 2.0**（百度关系抽取，48 类关系） | 可直下部分：sample 10,000 句 + dev 20,652 句，共 43,738 条可映射三元组 | 实体 BIO + 关系分类主训练集 | `gitee.com/open-datasets/DuIE2.0` 的 `duie_sample.json.zip` / `duie_dev.json.zip`（全量 train 17 万句返回 403 未用） |
| **CLUENER2020**（10 类细粒度实体） | train 10,748 / dev 1,343 / test 1,345 句 | 实体 BIO 补充（新闻领域） | `storage.googleapis.com/cluebenchmark/tasks/cluener_public.zip` |
| **DeepSeek 合成**（自建） | 生成 3,000 句 → 去重 2,839 句 → 预标 2,831 条可用（4,529 条关系，覆盖全部 28 个 key） | 覆盖 DuIE 没有的新闻 / 商业关系（收购、投资、竞争、合作、诉讼、发布、供应…） | `training/prelabel.py`（生成 + 预标 + 结构化校验） |

**我们的评测集（`eval/gold.json` 22 篇、`eval/general_cases.json` 131 条）不进入任何训练/验证文件。**

### 标签映射（开源标签 → 本项目 8 类实体 / 28 个关系 key）

- 实体类型：`人物/历史人物/娱乐人物→PERSON`；`机构/企业/学校/企业品牌→ORG`；`行政区/景点/地点/城市/国家→LOC`；`影视作品/歌曲/图书作品/文学作品/电视综艺/音乐专辑/作品→PRODUCT`；`Date→TIME`；`Number→MONEY`；`奖项/语言/气候/学科专业→CONCEPT`。CLUENER：`name→PERSON`、`company/organization/government→ORG`、`address/scene→LOC`、`game/book/movie→PRODUCT`，`position`（职位）不在 8 类里，丢弃。
- 关系映射（只收语义对得上的，方向按 schema 翻转）：`父亲/母亲/妻子/丈夫→kin`；`毕业院校→graduate`；`总部地点→headquarter`；`成立日期→founded_at`；`创始人→found`（翻转 人物→企业）；`董事长/校长→appoint`；`作者/编剧/作曲/作词→author`（翻转 人物→作品）；`导演/主演/歌手/主持人/配音/饰演/主角/嘉宾/制片人→action`（翻转 人物→作品）。

### 转换后的统计（`training/build_dataset.py` 产出）

| 项目 | 数量 |
| --- | --- |
| DuIE 转换后 | 30,652 句可做 NER；24,987 句 / 43,738 条关系（action 19,155、author 9,326、kin 8,625、founded_at 2,551、appoint 1,796、graduate 1,467、headquarter 480、found 338） |
| CLUENER 转换后 | train 10,423 句 / 20,828 个实体；dev 1,293 句（test 无标注） |
| 合成数据 | 2,831 条可用；关系覆盖全部 28 个 key（action 1,568 偏多，control/appoint/subsidiary 等较少） |
| **ner_train / ner_dev** | **39,597 / 4,534** 句 |
| **rel_train / rel_dev** | **61,105 / 8,418** 个实体对（训练集负例 NONE 34,974，其余为正例；单关系正样本上限 6,000 防头部关系一家独大） |

切分：DuIE / CLUENER / 合成各自按 9:1 切 train/dev，固定种子 42；关系任务的负例 = 同句内没有标注关系的实体对（每句最多 3 个）。

## 2. 模型与训练

- 基座：`hfl/rbt3`（3 层中文 RoBERTa，轻量，本机 CPU 也能推理）。
- 两个模型：
  1. **实体 NER**：BIO 17 标签（O + 8 类 × B/I），`AutoModelForTokenClassification`；`max_len 160`。
  2. **关系分类**：输入 `tokenizer(句子, "头实体 [SEP] 尾实体")`，29 类（NONE + 28 key），`AutoModelForSequenceClassification`；`max_len 144`。
- 超参：3 epochs，batch 64，lr 5e-5，线性 warmup 10%，weight_decay 0.01，CPU/GPU 自适应；取 dev 最优 epoch。脚本：`backend/training/train.py`。
- 运行环境：**Kaggle GPU（device=cuda）**，数据打成一个私有数据集 `explorerclien/nlp-ie-training-data`，kernel `explorerclien/chinese-ie-rbt3-train` 推送运行；NER 3 轮约 14.5 分钟，关系 3 轮约 19 分钟，输出（293MB）用 `kaggle kernels output` 拉回。

### 模型自身 dev 指标（`models/ie/metrics.json`）

| 任务 | 指标 |
| --- | --- |
| NER（DuIE + CLUENER + 合成 混合 dev） | P 0.675 / R 0.796 / F1 **0.730**（TP 9650 / FP 4645 / FN 2479） |
| 关系分类（含负例） | acc 0.868；正类 micro P 0.863 / R 0.851 / F1 **0.857**；有/无关系二分类 F1 0.898 |

## 3. 接入方式（`app/nlp/model_extract.py` + `pipeline.analyze(use_model=...)`）

- 模型放在 `backend/models/ie/{ner,rel,label_maps.json}`（可用环境变量 `IE_MODEL_DIR` 改路径）；文件缺失或 `transformers/torch` 不可用时 `available()` 为 False，自动跳过，不影响规则链路。
- `use_model=None` 时读环境变量 `IE_MODEL_ENABLED`（默认关闭）；`model_mode` 读 `IE_MODEL_MODE`：
  - `fallback`（默认）：只给「规则没有任何关系的句子」补模型关系；
  - `union`：所有句子都跑，仅补充规则没抽到的 (头, 关系, 尾)。
- 过滤与去重：模型关系必须满足该 key 的头尾实体类型约束；与规则已有实体重叠时复用规则实体；模型新实体只有被采纳的关系用到才进入输出；同 (头, 关系, 尾) 去重。模型关系的 `rule_base="model"`、`source="model"`，解释模块补了对应策略说明。
- 阈值：环境变量 `IE_MODEL_THRESHOLD`（默认 0.5）。

## 4. 与规则引擎的对比（`eval/hybrid_eval.py`）

| 方案 | 通用矩阵（131 条） | 金标准 P | 金标准 R | 金标准 F1 | TP/FP/FN |
| --- | --- | --- | --- | --- | --- |
| **纯规则（现状，默认）** | **131/131** | **0.974** | 0.938 | **0.955** | 75/2/5 |
| fallback，阈值 0.5 | 129/131（D16、F11 新增失败） | 0.927 | 0.950 | 0.938 | 76/6/4 |
| fallback，阈值 0.7 | 131/131 | 0.938 | 0.950 | 0.944 | 76/5/4 |
| fallback，阈值 ≥0.85 | 131/131 | 0.974 | 0.938 | 0.955 | 75/2/5（模型不再补任何关系） |
| union，阈值 0.85 | 131/131 | 0.904 | 0.938 | 0.920 | 75/8/5 |
| union，阈值 0.92 | 131/131 | 0.949 | 0.938 | 0.943 | 75/4/5 |
| union，阈值 0.97 | 131/131 | 0.962 | 0.938 | 0.949 | 75/3/5 |

**解读**：阈值 0.7 的 fallback 多找回 1 条金标准关系（R 0.938→0.950），但同时多出 3 条误抽，F1 反而降了 0.011；阈值放低到 0.5 还会在负例 / 片段句上多吐实体。模型目前**不能**替代规则做主引擎，因此默认关闭。

## 5. 为什么第一版模型不够强（错误分析）

1. **NER 精度只有 0.675**：DuIE 的实体是「出现在关系三元组里的」部分标注，未出现在三元组中的实体缺失；模型因此在部分句子上过预测（`哈`、`业`、`团` 这类碎片实体），导致关系头尾错位。
2. **领域分布差异**：DuIE 偏娱乐百科（主演 / 歌手 / 导演 占大头），新闻商业句式里的「收购 / 投资 / 合作 / 在…中表现出色」样本主要靠 2,831 条合成数据，量级差一个数量级。
3. **典型失败句仍然没解决**：`王者荣耀主播顺子在抖王杯赛中表现出色`——规则 0 输出；模型识别出 `王者荣耀/顺子/抖王`，但把 `抖王杯` 拆碎，关系也退化成一串 `action`，不可用。这类「机构/赛事专名 + 介词结构」既不在词表也不在 DuIE 分布里。
4. **合成数据分布不均**：`action` 1,568 条，而 `control`/`appoint`/`subsidiary` 只有个位数到二十几条，长尾关系学不到。

## 6. 复现步骤

```bash
cd backend
# 1) 下载并解压开源数据到 training/raw/（duie_sample.json.zip、duie_dev.json.zip、duie_schema.zip、cluener.zip）
python training/build_open_data.py           # -> training/open/*.jsonl
# 2) DeepSeek 生成 + 预标（需 backend/.env 的 DEEPSEEK_API_KEY）
python training/build_open_data.py && python training/prelabel.py --generate 3000 --prelabel --workers 8
# 3) 汇总切分 -> training/kaggle_data/
python training/build_dataset.py
# 4) 本机冒烟（CPU 可跑）
python training/train.py --data-dir training/kaggle_data --out-dir training/smoke_out --limit-ner 200 --limit-rel 300 --epochs 1
# 5) Kaggle GPU（需 ~/.kaggle/access_token 或 kaggle.json、可访问 Google Storage 的网络）
python -m kaggle datasets create -p training/kaggle_data
python -m kaggle kernels push -p training/kaggle_kernel
python -m kaggle kernels output explorerclien/chinese-ie-rbt3-train -p training/kaggle_out
# 6) 把 training/kaggle_out/out/{ner,rel,label_maps.json} 复制到 models/ie/ 后对比评测
IE_MODEL_ENABLED=1 IE_MODEL_THRESHOLD=0.7 python eval/hybrid_eval.py --modes rules fallback union
```

## 7. 下一步改进方向（未做）

1. 换更强基座（`hfl/chinese-roberta-wwm-ext`，12 层）或增加 epoch；NER 预计 +5~8 个点 F1。
2. 用规则引擎对无标注新闻语料做远监督预标，补新闻商业句式的分布（尤其是「在…中 / 参加 / 举办」类句式）。
3. 关系模型改成带实体标记的 span 输入（`<e1>…</e1>`），减少实体文本重复拼接带来的边界误差。
4. 只把模型用于「规则零输出句」的兜底且要求高阈值，并在输出上做更严格的类型/词形过滤。
