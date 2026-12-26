# 深度学习通道：数据、训练与评测记录（3.14.0 模型 / 3.15–3.16 规则与 AI 兜底补充）

> 3.12.0 打通了「开源数据 + 微调小模型」的管线但第一版 rbt3 模型没有超过规则引擎；
> 3.13.0 把数据扩到 **NER 47,650 句 / 关系 79,408 对**、基座换成 12 层
> `hfl/chinese-roberta-wwm-ext`、关系输入改为 **marker_v1 实体标记**，并给模型通道加了
> 语义有效性约束与默认阈值 0.95，首次在通用矩阵不回退的前提下把金标准 F1 提到 0.956。
>
> 3.14.0 把**句型规则**与**训练集**真正结合起来：新增 `training/gen_templates.py`，用 28 类
> 关系的类型约束 + 实体词表反推句型模板，CPU 分钟级合成 **42,000 条关系句（每 key 1,500）
> + 3,500 条有实体无关系的负例句**，把数据集推到 **NER 90,577 句 / 关系 177,565 对**
> （v6），稀有类从 180 条补到 1,500 条以上；同时给规则引擎修了口语句语气词属性句
> （`丽江的树真美啊`），通用矩阵从 131 条扩到 **145 条**。交付模型换成 **rbt3 v6**（阈值 0.95：金标准 F1 0.956 /
> Macro 0.971、通用矩阵 145/145，模型目录 293MB）；12 层 RoBERTa v6 的 dev 更高（NER 0.9216 /
> 关系 Macro 0.9827）但端到端多 3 条误报（F1 0.938），留作对照。
> 模型通道仍是**可选开关**（默认关闭，`IE_MODEL_ENABLED=1` 启用；模型缺失自动回退纯规则），
> 规则链路本身在 gold 上保持 **P 0.974 / R 0.938 / F1 0.955**、通用矩阵 **145/145**。

## 1. 数据来源与规模

| 来源 | 原始规模 | 用途 | 获取方式 |
| --- | --- | --- | --- |
| **DuIE 2.0**（百度关系抽取） | sample 10,000 句 + dev 20,652 句，共 30,652 句 / 43,738 条可映射三元组 | **仅关系分类**（部分标注，排除出 NER） | `gitee.com/open-datasets/DuIE2.0` 的 `duie_sample.json.zip` / `duie_dev.json.zip` |
| **CLUENER2020** | train 10,423 / dev 1,293 句（test 无标注） | 实体 BIO 主训练集（新闻领域） | `storage.googleapis.com/cluebenchmark/tasks/cluener_public.zip` |
| **MSRA**（人民日报 NER） | train 27,558 句 / test 1,975 句（取 1,000 句作 dev） | 实体 BIO 补充（人物 / 地名 / 机构） | `training/raw/msra/msra_train_bio.txt`、`msra_test_bio.txt` |
| **DeepSeek 合成**（自建） | 语料 13,568 条 → 预标可用 12,968 条（keyed 6,101 / neg 2,846 / generated 2,826 / topic 1,187 / failure 8） | 覆盖 28 个关系 key 的新闻商业句 + 边界负例句 | `training/prelabel.py`（`--gen-keys/--gen-extra` 生成 + 预标）、`training/gen_negatives.py` |
| **句型模板合成**（3.14.0） | 关系句 **42,000 条**（28 key × 1,500，每条 7–12 种框架）+ 零关系负例 **3,500 条** | 补齐稀有类、扩展触发词之外的说法与实体类型组合 | `training/gen_templates.py`（`--per-key 1500 --ner-neg 3500`，固定 seed 20261226） |

**评测集（`eval/gold.json` 22 篇、`eval/general_cases.json` 145 条）不进入任何训练/验证文件。**
`build_dataset.py` 把所有来源的文本做「去空白与标点」归一化后与评测集比对，命中即剔除；
`gen_templates.py` 生成时也会跳过评测集与已有语料（按归一化文本）；合成提示词不提供评测例句。
构建完成后对四个产物文件逐行检查，**评测泄漏 0 条**。

### 清洗与标注原则

1. **DuIE 只做关系不做 NER**：DuIE 只标出现在三元组里的实体，是部分标注，直接当 BIO 金标
   会教模型「没进三元组的实体都是错的」（3.12.0 的 NER 精度只有 0.675 的根因）。
2. **关系正例满足 schema**：头尾实体类型必须符合该关系 key 的 `head_types / tail_types`
   （与推理端过滤同一套 `lexicon.py`），否则丢弃。
3. **边界负例句（source=neg / template_neg）**：先用规则引擎过滤——**规则能抽出任何关系的
   句子不算负例**；预标模型对否定 / 疑问句常强行贴 `action / has_attr`，因此两类负例来源在
   `build_dataset.py` 里关系一律清空，只保留实体，在关系任务里只产生 `NONE` 负样本。
4. **负例采样**：普通句子每个正例对最多采 3 个 `NONE` 对；负例边界句则枚举**全部类型组合
   被某个关系允许的实体对**（与推理端 `_TYPE_COMPAT` 一致），保证「主体—形容词」这类
   关键对都被训练到。
5. **模板句防回声**：模板全部基于 `RELATION_RULES` 的头尾类型约束，但**不只复刻触发词**——
   每条关系都放了少量规则词典里没有的日常说法（`拿下 / 收入囊中 / 纳入麾下`、
   `在…工作 / 效力于 / 供职于`、`把总部搬到了`、`从…毕业 / 是…的毕业生`、
   `向市场投放`、`情有独钟` 等），随机抽样 2,000 条模板正例实测：规则引擎能抽中同一三元组的
   占 **59.05%**、能抽出任意关系的占 **69.05%**，即约三到四成句子超出规则覆盖，不是规则复读机。
6. **标签映射**：实体 8 类（PERSON / ORG / LOC / PRODUCT / TIME / MONEY / CONCEPT / ATTR），
   关系 28 个 key + `NONE` 共 29 类；标签表存 `label_maps.json`（含 `format: marker_v1`、
   `marker_tokens`、`entity_types`、`ner_labels`、`rel_labels`），推理端校验不一致就判不可用。

### 数据版本对比（v4 → v6）

| 版本 | 构成 | ner_train / dev | rel_train / dev | rel_train 正例 / NONE |
| --- | --- | --- | --- | --- |
| v4（3.13.0 交付） | 开源 + DeepSeek 定向合成 + 首轮 653 条边界负例 | 47,650 / 3,367 | 79,408 / 10,809 | 32,791 / 46,617 |
| v5（硬负例对照） | v4 + 新生成 2,728 条负例句 | 49,627 / 3,587 | 85,694 / 11,467 | 32,845 / 52,849 |
| **v6（3.14.0）** | **v5 + 42,000 条句型模板关系句 + 3,500 条零关系负例** | **90,577 / 8,137** | **177,565 / 17,910** | **66,693 / 110,872** |

v6 的 NER 训练来源：模板 37,797、MSRA 27,558、CLUENER 10,423、DeepSeek keyed 5,482、
template_neg 3,147、generated 2,549、neg 2,547、topic 1,074（真实语料占 42%，模板占 45%）。
关系正例按 key 从「subsidiary 180 / born 249」的极度失衡补齐到「subsidiary 1,532 /
born 1,587 / control 1,587 … action / author / kin 各封顶 6,000」，全部 28 key 都有 1,500+
模板句支撑。

## 2. 模型与训练

- 基座：`hfl/chinese-roberta-wwm-ext`（12 层中文 RoBERTa，408MB/模型）。**3.14.0 交付模型用 `hfl/rbt3`
  （3 层，目录 293MB）**：同一份 v6 数据上 rbt3 的端到端 held-out 指标更好（第 4 节），12 层 RoBERTa v6 作对照。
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
- 运行环境：**Kaggle GPU**（`explorerclien/chinese-ie-rbt3-marker-train` 与
  `explorerclien/chinese-ie-roberta-train`，数据集 `explorerclien/nlp-ie-training-data` v6）。
  rbt3 v6 全流程含约 20 分钟排队共 54 分钟；RoBERTa v6（12 层、v6 数据）排队约 30 分钟后运行
  1 小时 57 分（合计约 2 小时 30 分）。产物用 `training/kaggle_fetch.py` 多线程分片拉回 780MB 约 11 分钟
  （本地单连接限速约 100KB/s，多线程约 2MB/s）。

### 模型自身 dev 指标

| 版本 | NER P / R / F1（best epoch） | 关系 acc | 正类 P / R / F1 | Macro-F1（28 正类） | 有无关系 F1 |
| --- | --- | --- | --- | --- | --- |
| rbt3 marker v1（3.12.0 旧） | 0.7765 / 0.7940 / 0.7851（4） | 0.9284 | 0.9093 / 0.9200 / 0.9146 | 0.9180 | 0.9518 |
| **RoBERTa v1（3.13.0 交付，数据 v4）** | **0.8594 / 0.8354 / 0.8472（4）** | **0.9545** | **0.9471 / 0.9443 / 0.9457（3）** | **0.9428** | **0.9688** |
| RoBERTa v2（数据 v5，硬负例） | 0.8610 / 0.8411 / 0.8509（4） | 0.9553 | 0.9484 / 0.9322 / 0.9403（3） | 0.9379 | 0.9660 |
| **rbt3 v6（数据 v6，模板扩训）** | 0.8874 / 0.8957 / 0.8915（4） | 0.9552 | 0.9559 / 0.9407 / 0.9482（4） | **0.9753** | 0.9701 |
| RoBERTa v6（数据 v6，模板扩训） | 0.9273 / 0.9160 / 0.9216（4） | 0.9701 | 0.9703 / 0.9600 / 0.9652（4） | 0.9827 | 0.9805 |

> v6 的 dev 集里混入了 10% 模板句（模板 NER F1 0.9988、template_neg 1.0），整体 NER 数字不能
> 与 v4/v5 直接横比；应看**真实来源分项**：rbt3 v6 的 cluener 0.746 / msra 0.798 / keyed 0.822 /
> generated 0.845 / topic 0.756，与 rbt3 旧版整体 0.785 同一水平。关系 Macro-F1 与稀有类
> 才是模板扩训的直接收益：rbt3 的 `subsidiary` 0.723→0.9668、`has_attr` 0.797→0.9677、
> `employ` 0.871→0.9591、`kin` 0.89、`action` 0.9077、`author` 0.9139；端到端结果见第 4 节。
> RoBERTa v6 的同组分项为 cluener 0.8094 / msra 0.8471 / keyed 0.8722 / generated 0.8941 /
> topic 0.8208，比 rbt3 v6 高约 5 个点——12 层的收益体现在真实语料 NER 与全部 28 类关系上
> （关系正类 F1 0.9652、Macro 0.9827，最低类 `kin` 0.9299 / `author` 0.9388 / `action` 0.94），
> 但端到端被金标准多出的 3 条误报抵消（第 4、5 节）。

## 3. 规则层修复与接入方式

### 3.14.0 规则修复：口语句末语气词属性句

`丽江的树真美啊` 在 3.13.x 输出 0 实体 0 关系：句末语气词 `啊` 在 `attr.py` 的
`_BAD_ADJ_CHARS` 里，属性形容词被切成 `美啊` 判无效；且「的」字定语剥掉后中心语 `树`
不在实体词典。修复只做两件小事（`app/nlp/attr.py`）：

1. 新增 `_strip_tail_modals`，匹配属性句前先剥句末语气词（`啊 / 呀 / 哇 / 啦 / 哦 / 嘛 / 咯 / 噢`），
   只削尾不影响字符偏移；
2. 普通名词中心语沿用原有 `_guess_subject_type` 归为 CONCEPT，自然产出
   `树 —属性→ 美`。

疑问（`…吗`）与否定（`…不美啊`）仍在匹配前跳过；`tests/test_attr_modals.py` 2 条守住。
通用矩阵同步新增 14 条（E14–E25 口语语气词属性句、F15–F16 疑问 / 否定负例），扩到 **145 条**。

### 3.14.1 地名补录与开放兜底语义守卫

`丽江` 原先不在 `LOC_GAZETTEER`（表中只有昆明 / 贵阳 / 三亚 / 桂林等），所以「丽江的树真美啊」
只出「树 / 美」。3.14.1 补录 **丽江 / 大理 / 张家界 / 西双版纳**，同型句输出
`丽江(LOC) + 树(CONCEPT) + 美(ATTR)`，关系仍是 `树 —属性→ 美`——定语「丽江的」按 3.11.0 的既有
口径不并进中心语头实体（「小明的房间→房间」「昆明的花→花」），但地点本身作为独立实体保留。
补录后暴露 `open_rel.py` 开放谓词兜底缺语义守卫：当地名实体可以当锚点时，「丽江的树真美吗 /
不美啊」会被猜成 `丽江 —action→ 真美吗`（尾实体还把「真美吗 / 不美啊」当 PRODUCT）。现在开放
兜底与 attr / copula / 模型通道同口径：**疑问句**（句末 吗 / 呢 / ？/ ? / 吧、含 是否 / 是不是 /
有没有 / 能不能 / 会不会）与**否定句**（含 不 / 没 / 别 / 未 / 莫，先把「非常 / 特别」剔除）的分句
不产出开放关系。通用矩阵 E14 期望补上 `丽江 LOC`，F15 / F16 改成无地名同型负例
「这棵树真美吗 / 这棵树不美啊」保持真正 0 输出，仍 **145/145**；金标准 F1 0.955 不变。
`tests/test_attr_modals.py` 3 条守住。

### 3.15.0 猜测层修正与多候选解读（规则侧，不改模型）

3.15.0 没有改数据集与模型，三处都在规则 / 猜测层：

1. **文艺句不再瞎猜**：`open_rel.py` 的 `_looks_person` 之前只看「叠字像小名」，把「慢慢」猜成 PERSON；
   `_valid_span` 不拒绝「的」字短语，把「脚下的路」猜成 LOC，于是整句变成
   `慢慢(PERSON) —action→ 脚下的路(LOC)`。现在：叠字副词黑名单 + jieba 词性排除（`d/u/p/c/r/t/m/q/a/z`
   等词性直接不当人名）、片段含 `的 / 地 / 得` 一律不收、泛称主语（`公司总部` 等）拒绝。
2. **未登录名词允许猜，但标明来源与概率**：单个整词普通名词（jieba n / s，含单字「风」）可作为开放谓词主语，
   动词后的「……的时候」先剥掉；猜类型按词性 + 自然 / 抽象名词表：自然现象、抽象名词、处所词 → `CONCEPT`，
   其余维持旧的 `PRODUCT` 约定（`足球 / 书 / 汽车 / 英语 / 新款手机` 的 6 条通用用例保持原类型）。
   所有猜测实体 `source="guess"`、置信度 0.55，前端实体清单显示「猜测 55%」。
   实测 `风掠过窗沿的时候，总带着一点松弛的暖意。` → `风(CONCEPT, guess 0.55) —掠过→ 窗沿(CONCEPT, guess 0.55)`；
   `不必急着追赶所有目标，慢慢把脚下的路走扎实……` → 0 实体 0 关系（不再有假人假地）。
3. **多候选解读（代词歧义）**：新增 `app/nlp/ambiguity.py`。先识别并列人物句「A 和 B + 动词」
   （`小明和小王打架了` → `小明(PERSON, guess) —打架→ 小王(PERSON, guess)`），再对
   「他的 / 她的 + 亲属称谓 + 动词 + 他 / 她」按同一句前文人物逐个候选生成解读：
   `小明和小王打架了，他的爸爸打了他` → `alternatives` 2 条：
   - 候选 1（**主结果**，置信度 0.58，先说到的候选优先）：`爸爸 —打→ 小明` + `小明 —亲属→ 爸爸`
   - 候选 2（置信度 0.42）：`爸爸 —打→ 小王` + `小王 —亲属→ 爸爸`
   候选置信度是**启发式先验**（按出现顺序，0.58 / 0.42 归一），不是统计概率；每条候选关系带
   `explanation`（策略「代词指代候选解读」），主结果取置信度最高的一份，其余写入 `result.alternatives`，
   前端结果区顶部并列展示候选卡片与百分比。没有同句先行词（如单句 `他的爸爸打了他`）不生成候选。

关于「训练集」的边界（诚实说明）：`training/gen_templates.py` 合成的 42,000 条模板句只进**可选的模型通道**
（`IE_MODEL_ENABLED=1` 才启用，默认关闭），截图里的结果全部来自规则 + 猜测层，与训练集无关；即使打开模型通道，
它也只在规则零关系句上补关系，且在真实来源上的 NER dev F1 是 cluener 0.809 / msra 0.847 / keyed 0.872 /
generated 0.894 / topic 0.821（rbt3 v6），**并不是**通用词性标注器。常见普通名词（风、暖意、目标）是否
成实体、算什么类型，属于规则层的猜测策略，不是模板数据能解决的问题。本次通用矩阵 145/145 与金标准
F1 0.955 保持不变（`pytest` 137 passed，新增 6 条回归在 `tests/test_guess_and_alternatives.py`）。

### 3.16.0 文言系词、喜好判断句与 AI 兜底（规则侧 + 可选 LLM，不改模型）

3.16.0 同样没有改数据集与模型，两类改动都作用在规则 / 兜底层，评测口径不变：

1. **文言系词与喜好判断句**：`copula.py` 的 `_COPULA_WORD` 原本只认「是 / 叫做 / 算是 / 属于」，
   文言判断句「吃饭为我生平最喜爱之事」整句零命中。现在补「为 / 乃 / 系」（带上下文排除
   `因为 / 认为 / 作为 / 称为 / 名为 / 为主 / 为例 / 为期 / 关系 / 联系 / 系列…`），并新增
   `_PREFER_RE` 模板「A（是|为）[我/他/…][生平/向来][最/很/非常]喜爱|喜欢|热爱的|之 B」：
   - 输出实体 `吃饭(CONCEPT)` + `我(PERSON)`，关系 **我 —喜欢→ 吃饭**（`fond`，触发词取句中「喜爱 / 喜欢 / 热爱」，copula 0.62）；
   - 宾语 B 以亲属称谓结尾或像人名时判 PERSON，否则判 CONCEPT（`他的爸爸是我最喜欢的人` → `我 —喜欢→ 他的爸爸`）；
   - 否定（obj 与 verb 间含 不 / 没 / 非 / 未 / 别）与疑问（整句以 吗 / 呢 / ？ / ? 结尾）跳过；
   - 「为」做普通判断句时只在宾语以「一种 / 一类 / 一个 / 一项 / 一位 / 某种 / 什么」开头才收
     （`吃饭为一种享受` → `吃饭 —is_a→ 享受`；`我们为学校争光`、`创始人为汤晓鸥`、`总额约为35亿美元` 均不产出）。
2. **回填假人名与跨度错位**：之前的 `backfill.py` 会把「吃饭是我最」「小明最」「我最」当成 PERSON 回填。
   现在 `_LEFT_TRAILING` 追加「最 / 最为 / 更 / 更加 / 较 / 较为 / 极 / 极为 / 超级」，
   `_valid_span` 禁「是 / 乃 / 系」，单类型 PERSON 回填只接受 2–4 字、不含功能字的干净短名，
   否则放弃回填（「灭霸 / 灭建国」仍可回填，「小明最喜欢吃饭」「我最喜欢吃饭」只留干净实体）；
   同时修「代词截断 / 超 6 字截断后只改了 raw 没重算 start」导致实体跨度偏到「最」的旧 bug。
3. **可选 AI 兜底**（`app/nlp/llm_fallback.py`，3.18.0 起默认开启、可关闭）：仅当规则 / 模型 / 候选解读全都没有产出任何关系时，
   调 DeepSeek `POST {DEEPSEEK_BASE_URL}/chat/completions`（`json_object`、temperature 0、超时 12s）按同一套
   8 类实体 / 28 类关系 schema 抽三元组。约束与边界：
   - 开关优先级：请求字段 `use_llm` > 环境 `IE_LLM_FALLBACK=1`；密钥只从 `DEEPSEEK_API_KEY` 读（环境或 `backend/.env`），
     缺密钥 / 网络失败 / 解析失败全部静默返回空，不影响规则结果；
   - 校验：实体类型必须在 8 类内且为原文逐字子串、不重叠；关系 key 必须在 28 类内且满足该 key 的
     `head_types / tail_types`，未知 key 但给出中文谓词时降级为 `action`（`relation_label` 为原谓词），
     实体自环、label 等于头 / 尾文本（模型瞎补「你 —想要→ 你」）、疑问句整句跳过；
   - 置信度固定压到 **0.55–0.74**（默认 0.64），`rule_base="llm"`、实体 `source="llm"`、解释策略名「LLM 兜底」；
   - 按文本做 LRU 缓存 128 条；样本记忆与实测：散文
     `偶尔停下来喘口气也没关系，不用一直紧绷。好好吃饭，稳住节奏，保持清醒和耐心，你想要的稳定与光亮，都在慢慢赶来。`
     关闭时仍是 0 实体 0 关系（规则层无主谓宾锚点，属预期），开启后输出 `你 / 稳定 / 光亮 …` 与
     `你 —action(想要)→ 稳定 / 光亮`（0.6，实体与关系均标 `llm` 低置信），需人工核对；
   - 前端工作台语言行下加「AI 兜底 开 / 关」开关（默认关，仅随请求传 `use_llm`），实体清单对 `llm` 实体显示「AI xx%」。
4. 评测回归：金标准 **P 0.974 / R 0.938 / F1 0.955 / Macro 0.972**、通用矩阵 **145/145** 均不变
   （兜底只作用于零关系句且默认关闭）；`pytest` **152 passed**（新增 `tests/test_copula_wei_and_backfill.py` 5 条、
   `tests/test_llm_fallback.py` 10 条，后者全部用 fake `_post_chat`，默认关闭路径断言不联网）。

### 3.17.0 文艺 / 口语形容词属性扩展（规则侧，不改模型）

3.17.0 继续不碰数据集与模型，只扩 `app/nlp/attr.py` 的属性句兜底（仍只在分句没有任何已登记关系时生效，
ATTR 实体 / has_attr 关系 / 置信度 0.60 / 来源 attr 不变）：

1. **程度副词与体貌后缀**：副词表补 `越来越 / 有点 / 愈发 / 越发 / 无比 / 简直 / 真是 / 着实 / 略微 / 稍微 / 最 / 更`，
   形容词后的 `了 / 的 / 起来 / 了起来 / 极了 / 就好` 先剥掉再校验（偏移只削尾、仍与原文对齐），
   所以 `这朵花太美了`、`天气越来越冷了`、`风也温柔了起来`、`这朵花美极了` 都能抽出 `主体 —属性→ 形容词`。
2. **无程度副词形容词谓语**：新增封闭形容词词表（约 130 个常用 / 文艺形容词）+ 叠词形态
   （AA `暖暖`、ABB `亮晶晶`、AABB `干干净净`）；单字形容词只在没有「了」时收。匹配按后缀从长到短尝试，
   一旦切到词表 / 叠词形容词而主语不成立就停止，避免把「漂亮」拆成「很漂 + 亮」。
   实测 `夜色温柔` → `夜色 —属性→ 温柔`；`岁月静好`、`阳光正好，微风不燥`（否定分句跳过）、
   `生活明朗，万物可爱`、`心里暖暖的`（形容词跨度不含「的」）、`云朵软软的`、`星星亮晶晶的`、`日子甜甜的` 同理。
3. **主语清理与防误抽**：主语尾部可带 `也 / 都 / 还 / 就 / 才 / 只` 等副词小词（`他也很开心` → `他 —属性→ 开心`）；
   新增「主语残片」守卫（切进 `恰好 / 正好 / 有点 / 越来越…` 或单字虚词 `恰 / 要 / 就` 直接丢弃）、
   问候 / 祝福短句守卫（`生日快乐`、`老师好`、`早上好`、`大家好` 不产出）、以及叠词称谓（`星星` 判 CONCEPT 而非 PERSON）。
   刻意保留的负例：`小王跑得很快` / `日子过得很慢`（V 得补语，沿用 3.11.0 口径保持 0）、`他的脸红了`、`春天来了`、`天亮了`、
   比喻句 `生活像一杯温水，不必滚烫，只要恰好温暖就好。` 与无形容词的散文句（仍可开可选 AI 兜底）。
4. 解释文案同步：关系 `explanation.strategy` 仍为「属性句兜底」，`trigger` 区分「形容词谓语 / 叠词形容词 / 程度副词」；
   金标准 **P 0.974 / R 0.938 / F1 0.955 / Macro 0.972**、通用矩阵 **145/145** 不变，`pytest` **161 passed**
   （新增 `tests/test_attr_literary.py` 9 条）。

### 3.18.0 零关系句自动启用 AI 兜底（默认开启，可关闭）

按约定把 AI 兜底从「手动开关」改为**默认自动**：

- 后端 `llm_fallback.enabled()`：`use_llm` 显式给出时优先；未传时读 `IE_LLM_FALLBACK`，**缺省视为开启**，
  只有显式 `0 / false / no / off` 才关闭；仍要求存在 `DEEPSEEK_API_KEY`（环境或 `backend/.env`），无密钥静默跳过。
- 前端工作台「AI 兜底」按钮默认 **开**（`useLlm = ref(true)`），不手动操作时每次抽取都允许零关系句自动调用；
  想离线 / 可复现可一键关，或调用接口时传 `use_llm: false`；`.env.example` 默认值改为 `IE_LLM_FALLBACK=1`。
- 评测口径固定不走兜底：`evaluation.evaluate` / `eval/general_eval.py` / `hybrid_eval.py` / `compare_models.py`
  全部显式 `use_llm=False`；pytest 的 `conftest.py` 新增 autouse 夹具默认设 `IE_LLM_FALLBACK=0`，
  避免其他零关系用例真实联网，兜底用例再自行 `delenv` 或 `use_llm=True` 验证。
- 实测：散文句不传任何开关 → `你 —action(想要)→ 稳定 / 光亮`（source=llm，0.6）；`use_llm:false` → 0 输出；
  规则已出关系的句子不调用；金标准 **F1 0.955 / Macro 0.972**、通用矩阵 **145/145** 不变，`pytest` **162 passed**。

### 3.19.0 界面精简与异常输入自动分步追踪（仅前端，不改规则与评测）

- **隐藏 AI 兜底开关**：`TextWorkbench.vue` 移除「AI 兜底 开 / 关」按钮与提示行；`App.vue` 仍以 `useLlm = ref(true)` 随请求发送，零关系句默认继续自动调用 DeepSeek（低置信 0.55–0.74），可关闭方式保留在接口 `use_llm:false` / 服务端 `IE_LLM_FALLBACK=0`。
- **移除领域配置**：删除「领域配置」按钮、`UserConfigDrawer.vue` 与前端 `getUserConfig / saveUserConfig / getDomainPacks` 调用；后端 `/api/user-config` 等接口保留兼容，界面不再暴露。
- **异常输入自动追踪**：新增 `TraceReport.vue`（`TraceDrawer.vue` 复用同一渲染）；当抽取结果 `relations.length === 0`（含 0 实体）时，`App.vue` 自动调用 `/api/trace` 并在结果区顶部直接内嵌分步追踪，高亮 `error` 断点步骤、默认展开失败步骤，展示每步摘要与中间结果；点「收起」可折叠，有结果时仍可手动打开抽屉。
- **刷新空白**：`ensureAppReady()` 不再调用 `loadDefaultSample()`，打开 / 刷新 `/app` 时文本框、标题、结果区均为空，仅保留示例芯片供手动点击。
- 回归：后端 pytest **162 passed**、ruff clean、金标准 F1 0.955、通用矩阵 145/145 不变；前端 `npm test` 18 passed、lint clean、`npm run build` 成功。

### 3.20.0 介绍页交互修复、手风琴动效与属性主语清理（前端为主）

- **根因修复（点击后消失 / 复原不了）**：`useReveal` 原本在元素上 `classList.add('is-in')`；Vue 在 `:class` 绑定（看板的 `is-open`、能力项的 `is-selected`、接口卡的 `is-done`）变化时会整体重写 `className`，把外部加的 `is-in` 擦掉。结果元素回到 `html.reveal-anim .reveal { opacity: 0 }` 的初始态、仍占位拦截点击，看起来像「点一下变慢 / 展开后收不回来」。改为 `el.setAttribute('data-reveal', 'in')`，CSS 选择器同步为 `.reveal[data-reveal="in"]`；`/app`、`/theory` 共用同一 composable，一并生效。
- **看板与 FAQ 手风琴动画**：详情由 `v-show` 改为 `grid-template-rows: 0fr → 1fr`（340ms / 300ms）过渡，内层内容淡入上移、左侧朱线 `scaleY` 自上而下绘制、看板行背景 / 阴影颜色过渡、展开标记由「+」收成「−」；`aria-hidden` 同步切换。交互不再跳变，展开、收起、换行都保持连续。
- **首页补充动效**：首屏红线 `scaleX` 描绘；接口示例面板 `is-running` 时朱红扫描带自上而下掠过；「处理流程」点阵分三组（散乱 / 收束 / 有序）依次上浮入场。全部只动 `transform / opacity`，`prefers-reduced-motion: reduce` 下一律关闭；`/theory` 原理页不加入额外动画，保留静态阅读节奏。
- **规则小清理**：`attr.py` 的 `_clean_subject` 主干尾部剥除频度 / 强调状语（大多 / 大都 / 多半 / 通常 / 往往 / 总是 / 本身 / 一直 / 一向），`日子大多平淡，可细碎的专注本身就很有力量。` 从 `日子大多 —属性→ 平淡`、`专注本身 —属性→ 有力量` 修正为 `日子 —属性→ 平淡`、`专注 —属性→ 有力量`；否定 / 疑问 / 无主句守卫不变。
- 回归：金标准 **P 0.974 / R 0.938 / F1 0.955 / Macro 0.972**、通用矩阵 **145/145**、pytest **162 passed**、ruff clean 均不变；前端 `npm test` 18 passed、lint clean、build 成功；Playwright 复测看板展开 / 收起、能力切换、FAQ 展开 / 收起、接口重跑均 0 JS 报错。

### 3.20.1 修复首页进入工作台后输入框消失（前端）

- **现象**：从 `/` 首页点「进入工作台」后，工作台左侧没有输入框、上传 / 开始抽取按钮变成无样式文字、识别能力面板标题丢失，点击空白处无法输入。
- **根因**：`App.vue` 的事件委托拦截站内链接，用 `history.pushState` 从 `/` 切到 `/app` 而不整页刷新；但 Element Plus 只在首次加载路径是 `/app`（或 `/index.html#triples` 等直达锚点）时由 `main.js` 动态注册。首页首次加载不注册组件库，切页后 `el-input` / `el-button` / `el-collapse` 退化成未定义自定义标签——输入框变成空标签、按钮失去样式、折叠面板标题槽不渲染。直接访问或刷新 `/app` 不受影响，所以「时好时坏」。
- **修复**：新增 `utils/entry.js` 的 `needsElementReload(pathname, epReady)`；`element-setup.js` 注册完成后置 `window.__RE_EP_READY = true`。App.vue 在站内链接拦截与 `popstate` 中判断：组件库未就绪而目标是 `/app` 时走整页跳转（`location.assign` / `location.reload`），就绪后仍保留 SPA 过渡；`/application` 等形近路径不误触发。
- 回归：新增 `tests/entry.spec.js` 3 条（前端 18 → 21 tests）；Playwright 复测「首页 → 进入工作台」输入框存在且可输入、示例抽取 18 实体 / 9 关系、浏览器回退再前进仍可用、直接刷新 `/app` 正常、首页 ↔ 原理页 SPA 切换正常，0 JS 报错；规则与后端未改动，金标准 F1 0.955 / Macro 0.972、通用矩阵 145/145、pytest 162 passed 不变。

### 3.23.5 英文 AI 兜底、英文属性句与中英混排（后端规则）

- **范围**：`app/nlp/llm_fallback.py`（`_PlainSentence` + `extract_en`）、`app/nlp/english.py`（`_np_span` / `_attr_relations`、`_relation_dict` 支持置信度与谓词标签、`_en_explanation` 分 attr / llm 两支、`llm_fallback_apply`）、`app/nlp/pipeline.py`（英文分支接 LLM 兜底）、`app/nlp/entity.py`（英文专名机构语境判 `ORG`：`_near_org_trigger` + `_ORG_ORG_TRIGGERS`）；新增 `tests/test_english_attr_and_llm.py` 10 条与 `tests/test_mixed_language.py` 5 条。前端未改，只升 `VERSION`。
- **英文 AI 兜底**：`pipeline.analyze` 英文分支在 `relations` 为空且 `llm_fallback.enabled(use_llm)` 时调用 `llm_fallback_apply`；`llm_fallback.extract_en` 复用中文的 `_predict`（同一 prompt / LRU 缓存）、`_build`（实体逐字子串 + 跨度定位 + 19 类关系 key 与类型约束 + 置信度 clamp 0.55–0.74），返回英文 dict 形状的新实体与关系；`english.llm_fallback_apply` 去重合并实体（交叉跨度丢弃、id 接续）、按跨度落回头尾实体、生成 `LLM 兜底` 解释（`strategy_key=llm`，`matched_template=llm_schema`），重算 counts / stats。LLM 返回空、schema 不符或被类型约束挡掉时保持 0 关系。
- **英文属性句兜底**：`english._attr_relations` 对 `be / seem / look / feel / become / get … + ADJ(acomp)` 且该句无任何商业关系的句子补 `has_attr`（0.60，`rule_base=attr`，`matched_template=copula_adj`）；主语跨度 `_np_span` 向左合并 `det / amod / compound / nummod / poss / advmod`、向右只并入 `of` 短语中心词（`Only a handful of sentences`），没有现成实体补 `CONCEPT`（source=attr），形容词补 `ATTR`，`and` 并列形容词各一条；否定、无主语、代词主语（`It is up to ...` 这类 `subj.pos_ == PRON`）不抽；主语被已有 NER 实体覆盖时复用（`Beijing is beautiful.`）。
- **中英混排**：路由不变（`language.py` CJK 占比 0.15）。中文引擎对英文专名（`EN_TOKEN_RE`）新增机构语境判定：±12 字符窗口内出现「机构→机构」关系的触发词（收购 / 投资 / 签署 / 竞争 / 控股 …，从 `RELATION_RULES` 动态汇总）时判 `ORG`，其余仍 `PRODUCT`；「发布 / 供应」这类以产品为宾语的触发词不在窗口名单，避免 `Redmi` 被误升机构。实测 `腾讯投资了 Riot Games。` → invest 0.9、`苹果公司收购了 Shazam。` → acquire 0.9、`Microsoft 与 OpenAI 签署了合作协议。` → sign + cooperate 0.8、`宁德时代与 Tesla 签署了供货协议。` → sign 0.8、`谷歌收购了DeepMind。` 由 open 0.55 升为 pattern 0.94；`小米发布了 Redmi Note 13。` 仍为 launch（Redmi / Note 为 PRODUCT）。
- **回归**：pytest **178 passed**、ruff clean；金标准 F1 0.955 / Macro 0.972、通用矩阵 145/145 均不变；线上实测 `Satya Nadella works at Microsoft.` → 任职于（llm 0.74）、`Alibaba acquired 饿了么 for $9.5 billion.` → 收购（llm 0.74）、`Only a handful of sentences in this paragraph would be useful.` → `Only a handful of sentences —属性→ useful`（attr 0.60）、`Running fast.` / `Apple acquired.` 经 LLM 确认仍 0 关系。

### 3.23.4 倒装喜好句修复与测试资产（后端规则 + 文档）

- **范围**：`app/nlp/backfill.py`（`_CLEFT_PREFERENCE_RE` 与跳过逻辑）、`app/nlp/copula.py`（`_PREFER_RE` 尾部名词范围、书名号 / 引号、指代词排除）、`tests/test_copula_wei_and_backfill.py`（新增 1 条回归，4 句正例 + 非倒装对照）；新增 `测试文档/实际测试.docx` 与 `测试文档/上传样例/` 五份文件。前端未改，只升 `VERSION`。
- **根因**：「A 是 [who] 最 喜欢 的 B」语序倒装（被喜欢的对象在「是」前、喜欢的人在「是」后）。旧逻辑按触发词左右就近回填，把「是我最」剥成代词「我」、把尾部「英雄 / 老师 / 水果」当尾实体，产出 `我 —喜欢→ 英雄` 或假人名「我最喜欢」。
- **修复**：`backfill.py` 识别「是 [who] [最] 喜欢 之 / 的」结构并跳过触发词回填；社交称谓模板对同类片段同样跳过；整句交给 `copula.py` 的 `_PREFER_RE`，其尾部允许 1–4 字类属名词（英雄 / 老师 / 水果 / 小说），支持《》/ 引号对象，排除「这个 / 那个」等指代对象。输出 `猪猪侠(PERSON)`、`我(PERSON)` + `我 —喜欢→ 猪猪侠`（fond, copula 0.62）。
- **回归**：pytest **163 passed**、ruff clean；金标准 F1 0.955 / Macro 0.972、通用集 145/145 均不变；`/api/extract` 实测修复句与 4 句同类句，跨度均与原文对齐；五个上传样例经 `/api/extract/file` 全部 200（实体 239–394 / 关系 18–103）。

### 3.23.3 转场、按键与输入手感打磨（前端，无后端改动）

- **范围**：`LandingPage.vue`（标题去句号、按钮按压）、`App.vue`（`handoffTo` 整页交接、`page` 过渡 + `mode=out-in`、`is-arriving`）、`styles.css`（转场类、选区、`.btn-quiet/.btn-icon` 按压）、`element-overrides.css`（按钮按压、聚焦外环）、`TextWorkbench.vue`（`is-typing` 呼吸光与计数变色）、`TheoryPage.vue`（CTA 按压）。后端只改 `VERSION`。
- **进入工作台**：`/app` 首次进入仍需整页加载，点击时 `html.is-handoff` 让 `#app` 在 280ms 内 `opacity→0`、`scale→1.015`，随后 `location.assign`；落地后靠 `sessionStorage` 的一次性标记挂 `is-arriving`，`.page-shell` 播 `pageArrive`（`translateY(18px) scale(.99)` → 终态，620ms）。只动 `opacity/transform`，不加 `filter`，避免 WebGL 画布重栅格化；reduced-motion 直接跳转。
- **SPA 切页**：`<Transition name="page" mode="out-in">`，旧页向上淡出、新页向下 14px 淡入，各 260ms。
- **按键**：`.gl-btn / .gl-nav-cta / .tp-cta / .tp-try` 与 Element 按钮、`.btn-quiet / .btn-icon`、`.sample-chip / .wb-lang-btn / .wb-clear` 统一 `:active` 压到 0.92–0.96；主按钮按下加径向暖光与 `brightness(.94)`。
- **输入**：聚焦 3px 橘色外环；`bumpTyping()` 在 `@input` 挂 `is-typing`，输入框亮橘线 + 柔光、计数变 `#ffb38f`，停手 480ms 回落；placeholder 聚焦降透明；`::selection` 改橘色。
- 回归：lint clean、21 tests、build 无警告；Playwright 复核离场/落地/SPA 转场、输入光晕与回落、按压矩阵，0 报错；后端 ruff clean、pytest 162 passed。

### 3.23.2 首页四视图换图与缓存失效（前端 + 静态缓存头）

- **根因**：`public/media/view-*.png` 在 3.23.0 已重拍为夜空版，但 URL 不变且后端 `/media/` 给 1 天缓存，旧浏览器缓存让首页仍显示米白旧图。
- **修复**：`LandingPage.vue` 的 `views` 与 `styles.css` 字体 URL 统一带 `?v=3.23.2`（`MEDIA_V` 常量）；`main.py` 静态缓存改为 `/fonts/` `max-age=31536000, immutable`、`/media/` `max-age=300`、`favicon.svg` 1 天、其余 `no-cache`。
- 回归：curl 核对缓存头；Playwright 首页视图图 `naturalWidth 1440`、为新夜空图，1440 / 390 0 溢出 0 报错；lint clean、21 tests、build 无警告；后端 ruff clean、pytest 162 passed。

### 3.23.1 全站字体换为思源宋体（前端，无后端改动）

- **范围**：`styles.css` 字体令牌与 `@font-face`、`index.html` 主题色、`LandingPage.vue` 标题字重、`public/fonts/noto-serif-sc-ui.woff2`。后端只改 `VERSION`。
- **做法**：`--font-sans` 与 `--font-serif` 统一为 `Noto Serif SC UI` → 系统 `Noto Serif SC / Source Han Serif SC / Songti SC / STSong / SimSun` → `serif`，正文、表单、表格、图表标签、标题全部由无衬线换为宋体；等宽栈不动。用 `fontTools.subset` 从 OFL 的 `NotoSerifSC-VF.ttf` 按前后端文案常用字（4016 字，含 GB2312 一级）裁出变量字重子集 woff2（1.45 MB），`font-weight: 200 900`、`font-display: swap`，随 `dist/fonts/` 发布，不引网络字体，缺字回落系统宋体。
- **细节**：首页 `.gl-h1 / .gl-h2` 字重 500→600；`index.html` 的 `theme-color` 由旧纸色 `#f6f3ea` 改 `#041228`、`color-scheme` 改 `dark`（此前残留的浅色声明顺手修正）。
- 回归：lint clean、21 tests、build 无警告；Playwright 1440 首页 / 工作台 / 原理页 0 溢出 0 报错、两套字体 `document.fonts` 均 loaded；后端 ruff clean、pytest 162 passed，评测口径未动。

### 3.23.0 可读性提升、诗意标题与手写箭头（前端，无后端改动）

- **范围**：`LandingPage.vue`（标题与箭头）、新增 `components/ArrowNib.vue`、`TheoryPage.vue`（CTA / 返回箭头）、`App.vue`（空状态排版、返回箭头、页脚）、`styles.css` 全局文字色板与玻璃面板、`TextWorkbench.vue / EntityAnnotator.vue / TripleTable.vue / StatsOverview.vue / RelationGraph.vue` 的字号与配色、`public/media/view-*.png` 四张工作台视图重拍。后端只改 `VERSION`。
- **标题**：章节标题 → 落笔之处，先识其名 / 句读之间，牵丝成线 / 一言既出，有迹可循 / 中英异语，同归一卷 / 落笔可改，行远可携；区块标题 → 牵丝成网，落笔有痕 / 灯下对账，一格一格重算 / 方寸一屏，四望皆明 / 启程之前，先替你问几句 / 不妨，把一段文字放进来。释义仍在各段描述内，数字口径不变。
- **箭头**：`ArrowNib.vue` 以固定路径绘制略带弧度的细线箭头（`stroke-linecap: round`、`stroke-width: 1.7`、`vector-effect: non-scaling-stroke`），支持 `dir=right|down|left` 与 `size`；首页导航 / 首屏双 CTA / 演示卡两处流程 / 底部 CTA、原理页导航与结尾 CTA、返回首页、工作台页脚「返回首页」统一替换；父级 hover 时 `translateX(4px)`（down 为 `Y`，left 为 `-X`）。
- **视图截图**：以 Playwright 在 1440×900 下对 `/app` 跑一遍内置示例后按四个页签截屏，覆盖 `public/media/view-*.png`，并把 `.gl-window-img` 的占位底色从纸色 `#f4f1e8` 改为 `#071a38`。
- **对比度与字号**：`--brand-ink #f7faff / --brand-ink-2 #dbe6f9 / --brand-muted #b6c7e3 / --faint #93a7c9`；`--glass` 0.82/0.90 → 0.92/0.95，`--line` 0.14→0.18、`--line-strong` 0.26→0.32。输入框 14.5px、实体句子 15px（改用 `--ink`）与 `--c-soft/--c-hover/--c-line` 提深（`1c/30/a6` → `2e/4a/d9`）、实体清单行高 40px 字号 13.5px、三元组表格 13.5px / 行高 48px / 关系色提亮 `nightInk()` / 置信度亮色三档、统计卡数字 22px 与条形图字号 +1、图谱节点 12.5px / 边 11px / tooltip 12.5px、工作台空状态改衬线 23px 标题。
- 回归：lint clean、21 tests、build 成功无警告；Playwright 1440 / 390 两档 0 溢出 0 报错，首页 / 工作台 / 原理页 / 移动端截图复核；后端 ruff clean、pytest 162 passed。

### 3.22.0 内页夜空主题与文案润色（前端，无后端改动）

- **范围**：工作台（`App.vue` 及 `TextWorkbench / EntityAnnotator / TripleTable / RelationGraph / StatsOverview / HistoryDrawer / TraceReport`）、原理页（`TheoryPage.vue`）、404 与全局样式；后端、规则与评测未动，只改展示与文案。
- **星轨背景**：新增 `components/SpaceBackdrop.vue`（Canvas 2D，约 110–260 颗星 + 3 组椭圆轨道与巡游光点 + 5 片银杏叶，按宽度自适应、≤30fps、标签页隐藏暂停、`prefers-reduced-motion` 只绘一帧）；由 `App.vue` 在内页挂载，首页仍走 Three.js 场景。
- **深色皮肤**：`styles.css` 的 `:root` 由纸 / 墨 / 朱换为深空蓝 `#041228` / 星尘白 `#eef4ff` / 轨道橘 `#ff6a3d` / 银杏金 `#f3bf5c`，`--tone-0..4` 全量改深；面板改半透玻璃 + 顶部一线微光，分段控件、按钮、进度条、骨架、预览条换橘金；`element-overrides.css` 重写为深色 Element Plus 映射；`--r` 提到 10px、面板 16px。
- **图表与硬编码色**：关系图谱的节点描边 `#0a2044`、标签 `#e4edff`（深色描边）、边标签与 tooltip、空态 / 图例 / 键盘选中条与 PNG 导出底色（`#071a38`）；三元组 / 实体 / 统计 / 追踪中的浅色徽标、hover 底色与 `.alt-card` 候选卡改为半透品种；补写 `.sample-chip` 样式。
- **原理页**：重写 `TheoryPage.vue`——吸顶玻璃导航 + `BrandMark` 与「电子科技大学 · UESTC」、渐变标题、流程 SVG 改深色卡片（`url(#tp-card)`/`url(#tp-warm)`）、例句表与引擎卡改玻璃，步骤 2 由「6 类」更正为「8 类」，关系小节标题 / 注释写明「系统 28 类，金标准覆盖 19 类商业关系」。
- **首页增量**：滚动进度线、首屏指针跟随暖光（`--hx/--hy`）、`gl-grad` 渐变呼吸、主按钮扫光、章节后二十八类关系飘带（`gl-ticker`，reduced-motion 停走）。
- **文案**：首页首屏 / 五章节 / Bento / 评测 / 四视图 / FAQ / CTA、工作台空状态与提示、原理页首屏与结尾统一改写为短句 + 画面感表达；功能、数字与口径未变。
- 回归：`npm run lint` clean、`npm test` **21 passed**、`npm run build` 成功无警告；Playwright（SwiftShader WebGL）截图检查工作台空态 / 实体 / 三元组展开 / 图谱 / 统计 / 历史抽屉、原理页五段、首页首屏与飘带、404 与 390 移动端，0 JS 报错、0 横向溢出；后端 ruff clean、pytest 162 passed。

### 3.21.0 首页重写：双轨 · GINKGO ORBIT（前端，Three.js 场景）

- **范围**：只重写产品首页（`LandingPage.vue`）并新增 `src/landing/orbitScene.js`；后端、规则与评测口径未动。同步把工作台（`TextWorkbench.vue`）、`App.vue` 空状态、`index.html` 与首页里过时的「19 类关系 / 6 类实体」改为「28 类关系 / 8 类实体」；`/theory` 与历史文档中「19 类金标准关系」指 gold.json 覆盖的 19 类商业关系，口径不同保持不动。
- **Three.js 场景**（`three@0.188.0`，仅首页动态 `import('../landing/orbitScene')`）：深蓝夜空（`#041228` + 指数雾）中两条交错电子轨道带电子沿椭圆巡游、外圈淡蓝细轨、96 片程序化银杏叶（`InstancedMesh`，扇形叶面 + 中央缺口，四色金）飘落；9 个实体节点 + 8 条贝塞尔弧线复刻真实示例「腾讯收购搜狗」，弧线按 `edgeReveal` 用 `setDrawRange` 逐条绘制，光子沿线巡游。`EffectComposer + RenderPass + UnrealBloomPass + OutputPass`，Bloom 强度随镜头在 0.34–0.5 间变化，`toneMappingExposure = 0.92`；节点自发光与光晕尺寸收紧，避免泛光过曝压住左侧文案。
- **镜头编排**：`STAGES` 定义 6 个状态（首屏 + 五个功能章节）的机位纵深、关系显隐、节点亮度、泛光、绕 Y 旋转、聚焦与轨道亮度；`setStage(i)` 切目标、`setProgress(p)` 叠加章节进度微移，帧内按指数平滑插值；宽屏（≥1080）把图谱右移到 `layoutX 2.25`，窄屏按宽高比拉远镜头。聚焦阶段主关系（收购）加亮 1.3 倍、其余弧线压暗，节点与光子同步提亮。
- **页面结构**：吸顶导航（校徽 + 站名 + 电子科技大学 · UESTC，锚点高亮、玻璃化、滚动锁定菜单）→ 首屏（眉标「电子科技大学 · UESTC · 1956 · 成都」、标题「从一段文字里，看见关系。」、释义、双 CTA、特性 chips、浮动示例卡）→ 五个滚动分镜（识别 / 抽取 / 追溯 / 双语 / 闭环，各配演示卡）→ Bento 功能矩阵（关系云含 19 商业 + 9 日常、可解释性、双引擎、人工校正、导出、历史、隐私）→ 评测数字（0.955 / 145/145 / 28 / 8 / 0，进入视口后 1400ms 计数，`prefers-reduced-motion` 直接终值）→ 工作台四视图截屏切换 → FAQ 手风琴 → CTA（银杏叶浮动）→ 成电页脚（校徽、中英文校名、校训、1956 · 成都）。文案只讲功能，不铺原理。
- **视觉与可读性**：首屏与五个分镜各加左侧径向暗色遮罩（`::before`），导航默认带顶部渐变，正文次要色提亮为 `--gl-ink-2 #c6d6f1 / --gl-muted #93a8c9`；`.gl-chapter / .gl-sec / .gl-cta` 设 `scroll-margin-top` 避让吸顶栏。
- **降级与性能**：WebGL 初始化失败时显示 SVG 静态轨道海报（`is-fallback`），场景创建后按需释放 geometry / material / texture；`prefers-reduced-motion` 只渲染静态帧并停止 rAF，标签页隐藏暂停；`vite.config.js` 用 `manualChunks` 把 `three` 拆为独立块（592.9 kB / gzip 147.2 kB），`orbitScene` 仅 10.8 kB，构建无体积警告；首页入口不下载 Element Plus。
- 回归：`npm run lint` clean、`npm test` **21 passed**、`npm run build` 成功无警告；Playwright（SwiftShader WebGL）1440 / 820 / 390 三档 0 横向溢出、0 JS 报错，WebGL ready 无降级，五章节与 Bento / 数字 / 四视图 / FAQ / CTA / 页脚正常渲染，数字滚动终值正确，锚点点击后区块顶部落在导航下沿之外；金标准 F1 0.955 / Macro 0.972、通用矩阵 145/145、pytest 162 passed 不变。

### 模型接入与语义约束

- 模型位置 `backend/models/ie/{ner,rel,label_maps.json,metrics.json}`（环境变量 `IE_MODEL_DIR`
  可改）；文件缺失、`format != marker_v1`、标签数不符、词表缺 marker token 或
  `transformers/torch` 不可用时 `available()` 为 False，自动跳过，不影响规则链路。
- `use_model=None` 时读 `IE_MODEL_ENABLED`（**默认关闭**）；`model_mode` 读 `IE_MODEL_MODE`：
  - `fallback`（默认，推荐）：只给「规则没有任何关系的句子」补模型关系；
  - `union`：所有句子都跑，仅追加规则没抽到的三元组（金标准 FP 22，不推荐）。
- 合并规则：模型关系必须满足该 key 的类型约束；与规则已有实体重叠时复用规则实体；
  模型新实体只有被采纳的关系用到才进入输出；同 (头, 关系, 尾) 去重；`rule_base="model"`。
- **阈值** `IE_MODEL_THRESHOLD` 默认 **0.95**：模型只在规则零关系句上做高置信兜底。
- **语义有效性约束**（`model_extract.py`，与规则引擎 has_attr 口径一致，不是针对测试集的补丁）：
  1. `is_interrogative`：句末 `? / ？ / 吗 / 呢 / 么` 或含 `是否 / 是不是 / 有没有 / 能不能 / 会不会`
     的疑问句不产出模型关系——关系是陈述事实，规则引擎本来也不从问句抽关系；
  2. `attr_relation_valid`：`has_attr` 必须是否定 / 疑问 / 程度补语之外的肯定属性陈述——
     主语与属性词之间有否定成分（「小明不聪明」「这朵花不漂亮」）、属性词以否定开头
     （「不稳定」；固定肯定词「不错」除外）、或「V 得 补语」（「小王跑得很快」）都不成立。

## 4. 端到端对比（`eval/hybrid_eval.py`）

金标准与通用矩阵均未参与训练。规则引擎（默认）在 145 条矩阵上 **145/145**，金标准保持
**P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972**（TP 75 / FP 2 / FN 5）。

| 方案 | 通用矩阵 | 金标准 P | R | F1 | Macro-F1 | TP/FP/FN |
| --- | --- | --- | --- | --- | --- | --- |
| 纯规则（默认） | **145/145** | **0.974** | 0.938 | **0.955** | 0.972 | 75/2/5 |
| RoBERTa v1 fallback，阈值 0.7 / 0.95（3.13.0 交付） | 145/145 | 0.962 | 0.950 | 0.956 | 0.976 | 76/3/4 |
| RoBERTa v1 union，阈值 0.95 | 145/145 | 0.776 | 0.950 | 0.854 | 0.911 | 76/22/4 |
| RoBERTa v2 fallback，阈值 0.95（v5 硬负例） | 145/145 | 0.927 | 0.950 | 0.938 | 0.975 | 76/6/4 |
| rbt3 v6 fallback，阈值 0.7 | 144/145（F08） | 0.950 | 0.950 | 0.950 | 0.954 | 76/4/4 |
| rbt3 v6 fallback，阈值 0.85 / 0.9 | 144/145（F08） | 0.962 | 0.950 | 0.956 | 0.971 | 76/3/4 |
| **rbt3 v6 fallback，阈值 0.95 / 0.97（3.14.0 交付）** | **145/145** | 0.962 | **0.950** | **0.956** | 0.971 | 76/3/4 |
| rbt3 v6 union，阈值 0.95 | 145/145 | 0.784 | 0.950 | 0.859 | 0.874 | 76/21/4 |
| RoBERTa v6 fallback，阈值 0.7 / 0.85 | 145/145 | 0.905 | 0.950 | 0.927 | 0.969 | 76/8/4 |
| RoBERTa v6 fallback，阈值 0.90 | 145/145 | 0.916 | 0.950 | 0.933 | 0.969 | 76/7/4 |
| RoBERTa v6 fallback，阈值 0.95 / 0.97 / 0.98 | 145/145 | 0.927 | 0.950 | 0.938 | 0.969 | 76/6/4 |
| RoBERTa v6 fallback，阈值 0.99 / 0.995 | 145/145 | 0.938 | 0.950 | 0.944 | 0.969 | 76/5/4 |
| RoBERTa v6 union，阈值 0.95 | 145/145 | 0.800 | 0.950 | 0.869 | 0.917 | 76/19/4 |

3.14.0 交付模型选 **rbt3 v6**：在 145 条矩阵 145/145 与金标准 F1 0.956 上，它与旧 RoBERTa v1 持平
（两者都补回 c24「复旦大学附属中山医院 —任命→ 樊嘉」，同为 TP 76 / FP 3 / FN 4），Macro-F1 0.971
比 0.976 低 0.005（rbt3 v6 的误报是 c06「招商银行 —成立于→ 2023年」，RoBERTa v1 是 c29 的代词
主语）；但 dev 上关系正类 F1 0.9482 / Macro-F1 0.9753 明显高于 RoBERTa v1 的 0.9457 / 0.9428，NER
0.8915 也高于 0.8472，模型目录 293MB 不到对方（780MB）的四成。

在阈值 0.7 / 0.85 / 0.9 时 rbt3 v6 会把 F08「小明每天早上跑步」判成 `action(小明, 每天早上)`（置信度
0.9355），0.95 才压住，与 3.13.0 的结论一致：阈值 0.95 是安全边界。

**12 层 RoBERTa v6 为什么没交付**：它的 dev 是全部版本里最高的（NER 0.9216 / 关系 Macro 0.9827，
真实来源 NER 分项也高约 5 个点），但端到端在 gold 上多出 3 条误报（F1 0.938，阈值升到 0.99 仍有
5 条 FP、F1 0.944），明细与机理见第 5 节第 7 条。dev 更高而 held-out 更差说明 dev 里的模板句
（占 10%）把 12 层模型的「这类句式就该有关系」先验推得更强，对泛称宾语 / 代词片段过触发更明显。

## 5. 错误分析与取舍

1. **模板扩训把稀有类从「学不动」拉回可用**：v4 里 `subsidiary` 180 条、`born` 249 条，
   rbt3 的 F1 只有 0.72 级；v6 每个 key 1,500 条模板句后，rbt3 的 `subsidiary`/`has_attr`/
   `employ` 分别到 0.967 / 0.968 / 0.959，Macro-F1 0.918→0.9753，端到端从 0.950 升到 0.956。
   这验证了「**句型规则当数据生成器 + 类别均衡**」比继续用 LLM 堆同质句子更划算（CPU 分钟级、零 API）。
2. **模板不能只复刻触发词**：所有模板都由 `RELATION_RULES` 的类型约束校验，
   但每条关系都掺入规则词典外的日常表达（`拿下 / 收入囊中 / 效力于 / 从…毕业 / 把总部搬到了` 等），
   抽样规则引擎只能抽中 59% 的同一三元组——给模型留出了规则之外的泛化空间。
   模板数据仍只占 NER 训练 45%（真实 42%、其余合成 13%），且与评测集归一化去重 0 泄漏。
3. **3.13.0 的硬负例教训**：v5 用 2,728 条硬负例把矩阵压到阈值 0.7 全过，但金标准误报增到 6~8 条
   （F1 0.938）。v6 保留这批负例的同时用 42k 正例重新平衡（正例 32,845→66,693），
   F1 不再掉、稀有类还升了，说明问题不在负例本身，而在**正负比例与类别均衡**。
4. **v1 残留负例误报的机理**：首轮边界负例里带 ATTR 的负对不足 200 个，模型对
   「否定形容词 / 形容词疑问句 / 得字补语」仍给出 0.95+ 的 has_attr 置信度；纯阈值无法压掉，
   所以补了与规则同口径的语义有效性约束。
5. **union 为什么不用**：规则已有关系的句子里模型仍会给出大量共现型误报（FP 22），
   说明「规则已覆盖句只用规则」的 fallback 边界是必要的。
6. **jieba 高频词误判修复**：`王者荣耀主播顺子在抖王杯赛中表现出色` 曾把高频普通词「荣耀」
   判成 PERSON（jieba `nr` 词频 493）。现在高频 `nr`（词频≥100）必须有人物上下文
   （职衔前词或动词/称谓后词）才判 PERSON，低频真名（李四、刘备、鲁迅）直接信任；
   新增 `tests/test_nr_filter.py` 守住。同句规则输出 0 实体 0 关系。
7. **RoBERTa v6 的 dev 更高但端到端更差**：同一份 v6 数据下 12 层模型 dev 关系 Macro-F1 0.9827 /
   NER 0.9216（rbt3 v6 为 0.9753 / 0.8915），端到端 gold 却由 0.956 降到 0.938。多出的 3 条误报是：
   c03「华为技术有限公司 —总部位于→ 深圳」（与句内既有总部表述共存的跨度变体）、
   c05「恒瑞医药 —投资→ 生物医药企业」（原文「已投资多家生物医药企业」是真关系，但尾是泛称不是
   命名实体，金标准不标）、c29「公司总部位于上海」把代词片段「公」当 ORG（NER 碎片化）。
   阈值 0.95→0.99 只把 FP 从 6 降到 5（F1 0.944），是置信度分布问题而非阈值问题；rbt3 v6 在这
   三条上全部不触发。交付按**端到端 held-out 指标 + 体积/延迟（293MB vs 780MB）**选 rbt3 v6，
   RoBERTa v6 的产物与全部数字留在 `training/kaggle_out_roberta_v6/`，可一行命令复现第 4 节对比。
   下一步的类别自适应阈值 / 温度标定正是冲这类过触发去的。

## 6. 复现步骤

```bash
cd backend
# 1) 开源数据转换（DuIE / CLUENER / MSRA -> training/open/*.jsonl）
python training/build_open_data.py
# 2) DeepSeek 定向合成 + 预标（需 backend/.env 的 DEEPSEEK_API_KEY）
python training/prelabel.py --gen-keys 220 --gen-extra 1200 --prelabel --workers 14
# 3) 边界负例句：生成 -> 规则过滤 -> 预标
python training/gen_negatives.py --n 3600
python training/prelabel.py --prelabel --workers 14
# 4) 句型模板合成（CPU 分钟级，固定 seed；v6 新增）
python training/gen_templates.py --per-key 1500 --ner-neg 3500
# 5) 汇总切分 -> training/kaggle_data/（含评测泄漏检查）
python training/build_dataset.py
# 6) 上传数据集 + 推送训练内核
HTTPS_PROXY=http://127.0.0.1:7890 python -m kaggle datasets version -p training/kaggle_data -m "v6 ..."
python -m kaggle kernels push -p training/kaggle_kernel_rbt3v2   # 小模型快验
python -m kaggle kernels push -p training/kaggle_kernel_roberta   # 12 层正式
# 7) 拉回产物（多线程分片）并安装（3.14.0 交付 rbt3 v6；RoBERTa v6 同样可拉，作对照）
HTTPS_PROXY=http://127.0.0.1:7890 python training/kaggle_fetch.py \
  explorerclien/chinese-ie-rbt3-marker-train training/kaggle_out_rbt3_v6
cp -r training/kaggle_out_rbt3_v6/out/* models/ie/
HTTPS_PROXY=http://127.0.0.1:7890 python training/kaggle_fetch.py \
  explorerclien/chinese-ie-roberta-train training/kaggle_out_roberta_v6
# 8) 评测
python eval/run_eval.py
python eval/general_eval.py
python eval/hybrid_eval.py --modes rules fallback
IE_MODEL_ENABLED=1 python eval/run_eval.py      # 默认阈值 0.95
```

## 7. 下一步方向

1. 关系模型换成按类别自适应阈值或校准（temperature scaling），进一步压低长尾误报——RoBERTa v6 在
   c03 / c05 / c29 上的过触发正是这个方向（0.95→0.99 压不住）。
2. 代词候选目前只覆盖「他的 + 亲属称谓 + 动词 + 他」与「A 和 B + 动词」两种句式，置信度是启发式先验（0.58 / 0.42）；
   下一步可在带指代标注的语料上做候选排序校准（`alternatives` 字段已留好）。
3. 模板句里再系统补否定 / 疑问 / 程度补语等硬负例的模板化生成（现在硬负例主要来自 DeepSeek + 规则过滤）。
4. 用规则引擎对无标注新闻语料做远监督预标，补真实新闻分布；保持模板占比不高于 50%。
