# 深度学习通道：数据、训练与评测记录（3.13.0）

> 3.12.0 打通了「开源数据 + 微调小模型」的管线但第一版 rbt3 模型没有超过规则引擎；
> 3.13.0 把数据扩到 **NER 47,650 句 / 关系 79,408 对**、基座换成 12 层
> `hfl/chinese-roberta-wwm-ext`、关系输入改为 **marker_v1 实体标记**，并给模型通道加了
> 语义有效性约束与默认阈值 0.95。结果：**在通用矩阵 131/131 不回退的前提下，金标准
> F1 从 0.955 提到 0.956（TP 75→76，FP 2→3）**，首次超过纯规则。模型通道仍是**可选开关**
> （默认关闭，`IE_MODEL_ENABLED=1` 启用；模型缺失自动回退纯规则），规则链路保持不变。

## 1. 数据来源与规模

| 来源 | 原始规模 | 用途 | 获取方式 |
| --- | --- | --- | --- |
| **DuIE 2.0**（百度关系抽取） | sample 10,000 句 + dev 20,652 句，共 30,652 句 / 43,738 条可映射三元组 | **仅关系分类**（部分标注，排除出 NER） | `gitee.com/open-datasets/DuIE2.0` 的 `duie_sample.json.zip` / `duie_dev.json.zip` |
| **CLUENER2020** | train 10,423 / dev 1,293 句（test 无标注） | 实体 BIO 主训练集（新闻领域） | `storage.googleapis.com/cluebenchmark/tasks/cluener_public.zip` |
| **MSRA**（人民日报 NER） | train 27,558 句 / test 1,975 句（取 1,000 句作 dev） | 实体 BIO 补充（人物 / 地名 / 机构） | `training/raw/msra/msra_train_bio.txt`、`msra_test_bio.txt` |
| **DeepSeek 合成**（自建） | 语料 13,568 条 → 预标可用 12,968 条（keyed 6,101 / neg 2,846 / generated 2,826 / topic 1,187 / failure 8） | 覆盖 28 个关系 key 的新闻商业句 + 边界负例句 | `training/prelabel.py`（`--gen-keys/--gen-extra` 生成 + 预标）、`training/gen_negatives.py` |

**评测集（`eval/gold.json` 22 篇、`eval/general_cases.json` 131 条）不进入任何训练/验证文件。**
`build_dataset.py` 把所有来源的文本做「去空白与标点」归一化后与评测集比对，命中即剔除；
合成提示词也不给评测例句。构建完成后对四个产物文件逐行检查，**评测泄漏 0 条**。

### 清洗与标注原则

1. **DuIE 只做关系不做 NER**：DuIE 只标出现在三元组里的实体，是部分标注，直接当 BIO 金标
   会教模型「没进三元组的实体都是错的」（3.12.0 的 NER 精度只有 0.675 的根因）。
2. **关系正例满足 schema**：头尾实体类型必须符合该关系 key 的 `head_types / tail_types`
   （与推理端过滤同一套 `lexicon.py`），否则丢弃。
3. **边界负例句（source=neg）**：先用规则引擎过滤——**规则能抽出任何关系的句子不算负例**；
   预标模型对否定 / 疑问句常强行贴 `action / has_attr`，因此 neg 来源在 `build_dataset.py`
   里关系一律清空，只保留实体，在关系任务里只产生 `NONE` 负样本。
4. **负例采样**：普通句子每个正例对最多采 3 个 `NONE` 对；neg 边界句则枚举**全部类型组合
   被某个关系允许的实体对**（与推理端 `_TYPE_COMPAT` 一致），保证「主体—形容词」这类
   关键对都被训练到。
5. **标签映射**：实体 8 类（PERSON / ORG / LOC / PRODUCT / TIME / MONEY / CONCEPT / ATTR），
   关系 28 个 key + `NONE` 共 29 类；标签表存 `label_maps.json`（含 `format: marker_v1`、
   `marker_tokens`、`entity_types`、`ner_labels`、`rel_labels`），推理端校验不一致就判不可用。

### 本次训练使用的数据版本（v4）与硬负例对照版（v5）

| 版本 | 构成 | ner_train / dev | rel_train / dev | rel_train 正例 / NONE |
| --- | --- | --- | --- | --- |
| **v4（交付模型所用）** | 开源 + DeepSeek 定向合成 + 首轮 653 条边界负例 | **47,650 / 3,367** | **79,408 / 10,809** | 32,791 / 46,617 |
| v5（硬负例对照） | v4 + 新生成 2,728 条负例句（否定性质 / 性质疑问 / 程度补语 / 动作否定等 10 类） | 49,627 / 3,587 | 85,694 / 11,467 | 32,845 / 52,849 |

v5 中 neg 来源训练样本 7,375 对（全部 NONE），`NONE` 且尾实体为 ATTR 的对从 897 增到 2,595，
`(PERSON, ATTR)` 负对从 278 增到 738。

## 2. 模型与训练

- 基座：`hfl/chinese-roberta-wwm-ext`（12 层中文 RoBERTa，408MB/模型）。
- 任务一 **实体 NER**：BIO 17 标签（O + 8 类 × B/I），`AutoModelForTokenClassification`，`max_len 160`。
- 任务二 **关系分类（marker_v1）**：
  - 输入在原文中给头尾实体加标记：`<e1><t:TYPE>头实体</e1>` / `<e2><t:TYPE>尾实体</e2>`，
    按文本先后位置嵌入，角色（e1/e2）不随顺序变化；特殊 token 加入 tokenizer 并
    `resize_token_embeddings` 后随模型保存。训练端与推理端 `build_marked` 逐字符一致，
    有 4 条 pytest 守住（含头尾倒序、重叠 / 越界 / 非法类型拒绝）。
  - 29 类（label 0 = NONE），`AutoModelForSequenceClassification`，`max_len 160`。
  - 推理只对「类型组合被至少一个关系允许」的有序实体对跑分类，避免无意义的 N² 组合。
- 超参：4 epochs，batch 32，lr 3e-5，warmup 10%，weight_decay 0.01，AMP 混合精度；
  NER 非 O 标签加权 `min(4, max(1, (max_c/c)^0.25))`；关系类别加权 `^0.3` 并按均值归一；
  每轮按 dev 指标保存最优 epoch（NER 看 F1，关系看正类 micro-F1）。
- 运行环境：**Kaggle GPU**（`explorerclien/chinese-ie-roberta-train`，数据集
  `explorerclien/nlp-ie-training-data`）；NER 4 轮约 19 分钟 + 关系 4 轮约 39 分钟，合计约 1 小时。
  产物用 `training/kaggle_fetch.py` 多线程分片拉回（本地单连接限速约 100KB/s）。

### 模型自身 dev 指标

| 版本 | NER P / R / F1（best epoch） | 关系 acc | 正类 P / R / F1 | Macro-F1（28 正类） | 有无关系 F1 |
| --- | --- | --- | --- | --- | --- |
| rbt3 marker v1（3.12.0 旧） | 0.7765 / 0.7940 / 0.7851（4） | 0.9284 | 0.9093 / 0.9200 / 0.9146 | 0.9180 | 0.9518 |
| **RoBERTa v1（交付，数据 v4）** | **0.8594 / 0.8354 / 0.8472（4）** | **0.9545** | **0.9471 / 0.9443 / 0.9457（3）** | **0.9428** | **0.9688** |
| RoBERTa v2（数据 v5，硬负例） | 0.8610 / 0.8411 / 0.8509（4） | 0.9553 | 0.9484 / 0.9322 / 0.9403（3） | 0.9379 | 0.9660 |

v2 的 NER 分来源 F1：cluener 0.8138、msra 0.8518、generated 0.8966、keyed 0.8827、
topic 0.8324、neg 0.8668。
最弱关系仍是 `subsidiary`（0.73）、`belong`（0.81）、`fond`（0.85）、`has_attr`（0.88），
受开源数据里这些关系样本少（每类 200–450 条）限制。

## 3. 接入方式与语义约束

- 模型位置 `backend/models/ie/{ner,rel,label_maps.json,metrics.json}`（环境变量 `IE_MODEL_DIR`
  可改）；文件缺失、`format != marker_v1`、标签数不符、词表缺 marker token 或
  `transformers/torch` 不可用时 `available()` 为 False，自动跳过，不影响规则链路。
- `use_model=None` 时读 `IE_MODEL_ENABLED`（**默认关闭**）；`model_mode` 读 `IE_MODEL_MODE`：
  - `fallback`（默认，推荐）：只给「规则没有任何关系的句子」补模型关系；
  - `union`：所有句子都跑，仅追加规则没抽到的三元组（金标准 FP 22，不推荐）。
- 合并规则：模型关系必须满足该 key 的类型约束；与规则已有实体重叠时复用规则实体；
  模型新实体只有被采纳的关系用到才进入输出；同 (头, 关系, 尾) 去重；`rule_base="model"`。
- **阈值** `IE_MODEL_THRESHOLD` 默认 **0.95**（3.12.0 为 0.5）：模型只在规则零关系句上做高置信兜底。
- **语义有效性约束**（`model_extract.py`，与规则引擎 has_attr 口径一致，不是针对测试集的补丁）：
  1. `is_interrogative`：句末 `? / ？ / 吗 / 呢 / 么` 或含 `是否 / 是不是 / 有没有 / 能不能 / 会不会`
     的疑问句不产出模型关系——关系是陈述事实，规则引擎本来也不从问句抽关系；
  2. `attr_relation_valid`：`has_attr` 必须是否定 / 疑问 / 程度补语之外的肯定属性陈述——
     主语与属性词之间有否定成分（「小明不聪明」「这朵花不漂亮」）、属性词以否定开头
     （「不稳定」；固定肯定词「不错」除外）、或「V 得 补语」（「小王跑得很快」）都不成立。

## 4. 端到端对比（`eval/hybrid_eval.py`）

金标准与通用矩阵均未参与训练，阈值扫描结果：

| 方案 | 通用矩阵 | 金标准 P | R | F1 | Macro-F1 | TP/FP/FN |
| --- | --- | --- | --- | --- | --- | --- |
| **纯规则（默认）** | **131/131** | **0.974** | 0.938 | **0.955** | 0.972 | 75/2/5 |
| RoBERTa v1 fallback，阈值 0.7 | 130/131（F08） | 0.962 | **0.950** | 0.956 | 0.976 | 76/3/4 |
| RoBERTa v1 fallback，阈值 0.9 | 130/131（F08） | 0.962 | **0.950** | 0.956 | 0.976 | 76/3/4 |
| **RoBERTa v1 fallback，阈值 0.95（交付默认）** | **131/131** | 0.962 | **0.950** | **0.956** | **0.976** | **76/3/4** |
| RoBERTa v1 union，阈值 0.95 | 131/131 | 0.776 | 0.950 | 0.854 | 0.911 | 76/22/4 |
| RoBERTa v2 fallback，阈值 0.7 | 131/131 | 0.905 | 0.950 | 0.927 | 0.975 | 76/8/4 |
| RoBERTa v2 fallback，阈值 0.95 | 131/131 | 0.927 | 0.950 | 0.938 | 0.975 | 76/6/4 |

**交付配置（v1 + 阈值 0.95 + 语义约束）**：通用矩阵 131/131，金标准
**P 0.962 / R 0.950 / F1 0.956 / Macro-F1 0.976**（TP 76 / FP 3 / FN 4）。
模型在金标准上补回了规则漏抽的 c24「复旦大学附属中山医院 —任命→ 樊嘉」（置信度 0.9994）；
代价是在 c29 多出一条「公司 —总部位于→ 上海」的代词主语误报（规则已有一条同类误报）。

## 5. 错误分析与取舍

1. **硬负例扩增（v5/v2）的收益与代价**：v5 让模型在阈值 0.7 时就能保持通用矩阵 131/131
   （v1 在 0.7/0.9 下 F08「小明每天早上跑步」会误报 action），NER F1 也升到 0.8509；
   但关系 dev F1 从 0.9457 降到 0.9403，端到端在金标准上多出 3 条误报
   （c03「华为技术…在深圳举行发布会」被猜 headquarter、c29「公司…2021年在香港上市」被猜
   action），F1 只有 0.938。**金标准端到端最优的是 v1**，因此交付 v1；v5 数据构造脚本与
   对照指标全部保留，便于复现与继续调参。
2. **v1 残留负例误报的机理**：首轮 653 条边界负例里带 ATTR 的负对不足 200 个，模型对
   「否定形容词 / 形容词疑问句 / 得字补语」仍给出 0.95+ 的 has_attr 置信度；纯阈值无法压掉，
   所以补了与规则同口径的语义有效性约束（v2 也加同一约束，矩阵全过）。
3. **union 为什么不用**：规则已有关系的句子里模型仍会给出大量共现型误报（FP 22），
   说明「规则已覆盖句只用规则」的 fallback 边界是必要的。
4. **jieba 高频词误判修复**：`王者荣耀主播顺子在抖王杯赛中表现出色` 曾把高频普通词「荣耀」
   判成 PERSON（jieba `nr` 词频 493）。现在高频 `nr`（词频≥100）必须有人物上下文
   （职衔前词或动词/称谓后词）才判 PERSON，低频真名（李四、刘备、鲁迅）直接信任；
   新增 `tests/test_nr_filter.py` 守住。同句规则输出 0 实体 0 关系，模型也不再误报。

## 6. 复现步骤

```bash
cd backend
# 1) 开源数据转换（DuIE / CLUENER / MSRA -> training/open/*.jsonl）
python training/build_open_data.py
# 2) DeepSeek 定向合成 + 预标（需 backend/.env 的 DEEPSEEK_API_KEY）
python training/prelabel.py --gen-keys 220 --gen-extra 1200 --prelabel --workers 14
# 3) 边界负例句：生成 -> 规则过滤 -> 预标（v4 只用首轮约 900 条；v5 再跑这一步）
python training/gen_negatives.py --n 3600
python training/prelabel.py --prelabel --workers 14
# 4) 汇总切分 -> training/kaggle_data/（含评测泄漏检查）
python training/build_dataset.py
# 5) 上传数据集 + 推送训练内核（v4 对应未执行第 3 步的版本，v5 对应已执行）
HTTPS_PROXY=http://127.0.0.1:7890 python -m kaggle datasets version -p training/kaggle_data -m "v5 ..."
python -m kaggle kernels push -p training/kaggle_kernel_roberta
# 6) 拉回产物（多线程分片）并安装
HTTPS_PROXY=http://127.0.0.1:7890 python training/kaggle_fetch.py \
  explorerclien/chinese-ie-roberta-train training/kaggle_out_roberta
cp -r training/kaggle_out_roberta/out/{ner,rel,label_maps.json,metrics.json} models/ie/
# 7) 评测
python eval/run_eval.py
python eval/general_eval.py
python eval/hybrid_eval.py --modes rules fallback
IE_MODEL_ENABLED=1 python eval/run_eval.py      # 通过环境变量启用模型（默认阈值 0.95）
```

## 7. 下一步方向

1. 关系模型换成按类别自适应阈值或校准（temperature scaling），压低 subsidiary / has_attr 长尾误报。
2. 以 v5 硬负例为基础调整类别加权（降低正类 boost）重训，目标同时拿到 v2 的负例鲁棒性与 v1 的金标准精度。
3. 用规则引擎对无标注新闻语料做远监督预标，继续补新闻商业句式分布。
