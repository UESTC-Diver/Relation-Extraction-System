# 文本关系抽取系统（Text Relation Extraction System）

> 面向中文文本的实体识别与关系抽取系统 · 每条关系都能追溯到原文，全程本机离线
>
> 前端 **Vue 3 + Element Plus + Three.js** ｜ 后端 **FastAPI + SQLite** ｜ 双引擎：**中文** jieba + 词典 + 触发词规则（离线、确定性、可解释）／**英文** spaCy NER + 依存句法（扩展能力）

用户粘贴一段新闻（中文或英文，或上传 `.txt / .md / .text / .pdf / .docx` 文件），系统自动完成**分句 → 分词 → 实体识别 → 关系抽取 → 三元组输出 → 图谱可视化**，并以「实体高亮标注 / 三元组表格 / 节点-关系图 / 统计洞察」四种形式呈现。**双引擎架构体现技术选型的思考**：中文侧自研「词典 + 触发词规则」引擎（手写规则的工作量、零模型依赖、确定性可复现）；英文侧接 spaCy 成熟模型（NER + 依存句法，体现"什么时候该用现成工具"的判断），两者输出**同一套三元组 schema**，工作台顶部的「自动 / 中文 / English」切换即可体验。

在核心链路之上，保留两层真正服务于"可信"的能力：**可解释性**（每条关系都能展开命中策略、触发词、模板骨架、类型约束与置信度构成，证据句与原文联动）与**人工校正**（改边界、改三元组、存历史，留改动痕迹）。量化证据放在开发者侧：内置 22 篇 / 80 条金标准的 CLI 评测、消融实验与 ADR 记录取舍，不占产品界面。对外部署另有一层最小安全集（来源白名单、限流、上传沙箱、结构化日志）。核心抽取链路全部在本机完成，不调用云端模型、不联网。

> **3.0.0 起把系统收敛为三个入口。** 1.x–2.x 期间叠加过的知识库、案卷、规则实验室、复核、批量、领域包、标注闭环、项目包与离线报告已下线，原因见 [ADR 0009](docs/decisions/0009-converge-to-core.md)。**3.1.0 再做一次表达层收敛**：标题衬线、动效收敛到一次淡入、删微标签与 AI 插画；界面评测台退守命令行（CLI 与消融照常可跑），理由见 [ADR 0010](docs/decisions/0010-de-slop-and-drop-ui-eval.md)。不是为了少做，而是让主路径唯一、讲得透。其余取舍见 [`docs/decisions/`](docs/decisions/)。

站点只有三个入口，首屏不直接摆业务表单：

| 路径 | 页面 | 职责 |
| --- | --- | --- |
| `/` | 产品首页（`LandingPage.vue`） | 用真实结果说明系统做什么，把访问者送到工作台 |
| `/app` | 抽取工作台（`App.vue`） | 输入、抽取、核对、人工校正、查历史 |
| `/theory` | 原理说明（`TheoryPage.vue`） | 抽取流水线图解 + 19 类金标准关系的真实例句图例 |
| `/app?record=12#triples` | 结果深链 | 打开即复现第 12 条历史记录并停在三元组页 |
| 其他路径 | 品牌 404 | 引导回首页或工作台 |

首页用到的都是真实产物：演示三元组由 `app.nlp.pipeline.analyze()` 对内置示例跑出，视图是 `docs/screenshots/` 里的实际截图；没有编造客户数、证言或价格。3.21.0 起首页重写为「双轨 · GINKGO ORBIT」：深蓝夜空 + Three.js 实时 3D 主视觉（两条电子轨道、飘散银杏叶、真实实体关系图谱），融入电子科技大学校徽与校训，只讲功能不写原理；五个滚动分镜对应识别 / 抽取 / 追溯 / 双语 / 闭环，下面接 Bento 功能矩阵、可复现评测数字、工作台四视图、FAQ 与 CTA。首页初始加载不触碰业务 API，后端未启动也能正常展示；WebGL 不可用或 `prefers-reduced-motion` 时降级为 SVG 静态海报 / 静态帧。评测数据只在 [`backend/eval/REPORT.md`](backend/eval/REPORT.md) 与本文第九节维护。

![产品首页](docs/screenshots/90-landing-orbit-1440-3.21.png)

---

## 一、功能一览

| 需求 | 实现 |
| --- | --- |
| **文本输入** | 支持粘贴长文本（≤ 20000 字），或上传 `.txt / .md / .text / .pdf / .docx` 文件（≤ 2MB，64KB 分块读取）；纯文本自动识别 UTF-8 / GB18030（含 GBK）/ UTF-16 / BIG5，按 CJK 占比与乱码特征给候选解码打分取最优；PDF 与 DOCX 用本地解析库取文字层，全程离线不联网。**输入框默认常驻**，顶栏「新建输入」一键清空结果回到可编辑状态 |
| **中英双引擎**（2.4.0） | 工作台顶部切「自动 / 中文 / English」：**中文**走自研规则引擎（无模型依赖、确定性、可解释）；**英文**走 spaCy 的 `en_core_web_sm`（NER 识别实体 + 依存句法以动词为锚点找主谓宾，再映射到同一套 19 类关系）。适配英文词形变化（acquired / founded / became）与 `X is the CEO of Y` 等句式，纠正小模型把 Alibaba / Epic Games 误判为地名的偏差。**两边输出完全相同的 schema**（实体、三元组、explanation 逐字段对齐），前端与评测层零改动；英文只多 `language` / `engine` 两个元信息字段。模型缺失时接口返回 503 提示、中文链路完全不受影响 |
| **语言自动识别**（2.5.0） | 工作台「语言」默认「自动识别」：按正文 **CJK 字符占比**（阈值 0.15）确定性判别该走中文规则引擎还是英文 spaCy 引擎，不调概率模型、同文本结果逐字一致；中文新闻里夹 CEO / Inc. 等拉丁缩写不会误判。判别细节随结果写进 `language_detection` 字段；仍可手动切到 `zh` / `en` 覆盖，手动指定时 `language_detection=null`。接口 `language` 支持 `auto`（默认）/ `zh` / `en` |
| **实体识别** | 识别人物、组织机构、地理位置、时间、金额、产品技术、概念、属性共 **8 类实体**，正文中彩色高亮 + hover 显示类型与置信度 + 侧栏实体清单，可按类型显隐 |
| **关系抽取** | 输出 `<头实体, 关系, 尾实体>` 三元组，覆盖收购、投资、任职于、总部位于、创立、合作、签署协议等 **28 类关系**（19 类商业关系 + 喜欢 / 居住在 / 创作 / 亲属 / 社交 / 就读 / 动作 / 是（系词属性）/ 属性 9 类通用日常关系），每条结果附带置信度、触发词、证据句与所用规则；内置**轻量指代消解**（"该工厂 / 双方 / 后者"自动回指到真实实体）与**主语链继承**（"……并与 B 签署……"继承上一分句主语），并在三元组表格中标注"指代消解 / 主语链"规则来源 |
| **实体归一** | 机构名递归剥离"有限公司 / 集团 / 控股"等后缀（腾讯控股有限公司 → 腾讯），同一实体的多种写法在图谱、清单与统计中合并为一个节点 |
| **结果可视化** | ① 三元组表格（按关系类型/置信度过滤、关键词搜索、展开行查看完整证据句与「为什么抽出来」）② ECharts 力导向/环形关系图（可拖拽、缩放、合并同义实体）③ 统计洞察（实体/关系分布、句级关系数、全库累计） |
| **结果导出** | 右上角统一导出菜单：三元组 **CSV**（带 BOM，Excel 打开不乱码，表头含规范化名）、完整 **JSON**、**Markdown** 分析报告、**GraphML**（Gephi / yEd / NetworkX 直接打开）、**Neo4j Cypher**（MERGE 语句，含证据与置信度属性）、关系图谱 **PNG** |
| **历史记录** | 页面初始化时的示例抽取仅作预览、**不写库**（避免刷新产生重复记录）；主动抽取或点击「存入历史」才入库，支持 FTS5 `trigram` 中文子串检索（短词自动回退 LIKE）、分页、载入复现、单条删除与一键清空 |
| **人工校正** | 三元组表格支持新增、修改、删除、**撤销 / 重做**（按钮与 `Ctrl/⌘ + Z`、`+ Shift + Z`）；点「保存校正」写回历史，保存后提示新增 / 删除条数，`rule_base` 区分自动与手工，人工行标注「人工」；实体清单的「校正」入口可改**实体边界、类型与归一写法**、增删实体，改动写入 `entity_corrections` 留痕；人工新增关系带进来的实体会随三元组一起回写记录快照与计数，未指定证据句的关系记为 `-1` 而不是错指到第 0 句；预览态可直接「保存为新记录」，已有记录也能「另存副本」不覆盖原件 |
| **可解释性** | 每条三元组带一个 `explanation`：命中策略与判定方式、命中的触发词、句式模板骨架（如 `A宣布正式收购了B`）、类型约束（`组织机构 → 组织机构`）、置信度构成公式、证据句与 4 步判定链。三元组表格展开行即可看到；历史记录由同一份纯函数重建。解释字段不参与判定，P/R/F1 不变 |
| **通用领域配置**（3.5.0） | 工作台「领域配置」抽屉：增删用户词（同步注入 jieba）、自定义关系类型（key / 名称 / 头尾实体类型 / 触发词）、自由叠加平权领域包，保存到 `backend/data/user_config.json` 并立即生效；内置「导入示例并体验」一键填入「猪猪侠爱吃棒棒糖」的示例词与「喜爱」关系并重抽，可直接看到 `猪猪侠 —喜爱→ 棒棒糖`；「恢复默认」清空配置。后端 `/api/user-config` 与 `/api/domain-packs` 提供同一份能力 |
| **通用日常关系与实体回填**（3.6.0） | 内置 `fond`（喜欢 / 喜爱 / 爱吃…）、`reside`（住在 / 居住于…）、`author`（作者 / 创作…）3 类日常关系；新增**关系触发词回填**：触发词一侧在窗口内没有任何实体时，按规则声明的头尾类型把紧邻词语回填为未登录实体（小X / 姓氏 / 角色后缀 → 人物，尾侧优先产品），不配置词典也能抽出「喜羊羊喜欢灰太狼」「小明喜欢小红」「猪猪侠爱吃棒棒糖」「熊二爱吃蜂蜜」「小王住在杭州」「灭霸的爸爸是灭建国」「小明讨厌下雨」；《书名号》作品名与「品牌+数字+品类」产品型号（小米14手机）走正则；另建独立测试集 `eval/general_cases.json`（30 条，与 gold.json 无关、不进 F1 口径，只统计通过率） |
| **分句级开放兜底与领属称谓同位语**（3.9.0） | 兜底从「整句无关系才跑」改为**按逗号分句逐个判断**：前半句已有关系不再挡住后半句；新增「父称 / 职称后缀」（博士 / 教授 / 先生 / 医生…）判人物、「他的<亲属>-<名字> / 他的<亲属><名字>」领属同位语解析（同时给出动作 + 亲属两条关系）、分句内「他 / 她」主语承接、亲属/社交称谓只在同一分句配对，以及 jieba 把单字动词并进人名（`灭/v 建国/ns`）的识别修复；单句 `灭霸的爸爸是猪猪侠，他还特别喜欢奇异博士，然后灭建国经常打他的儿子-灭霸` 抽出 4 条关系，角色名全陌生时同样成立 |
| **属性句、把被句与 131 条通用矩阵**（3.11.0） | 新增 `ATTR` 属性实体与 `has_attr` 关系（标签「属性」），对无关系的分句做「X 很 / 真 / 非常 + 形容词」「X 是 形容词 的」「X 又 A 又 B」属性句兜底（`动物世界很奇妙` → 动物世界 —属性→ 奇妙；`小明的房间非常干净` 剥定语后头实体为「房间」；否定 / 疑问 / 无程度副词不猜）；补齐把字句 / 被字句语态还原（`小红被小明打了` → 小明 —打→ 小红）、句首时间状语、代词主语与否定句回填；通用矩阵从 36 条扩到 **131 条**，按 A 完整陈述句 / B 句式变体 / C 多分句长句 / D 不完整片段 / E 属性与判断句 / F 负例 分类统计，负例要求真正 0 输出 |
| **可选深度学习通道与开源数据训练**（3.12.0） | 新增 `training/` 训练管线：把 **DuIE 2.0**（sample+dev 30,652 句 / 43,738 条映射关系）与 **CLUENER2020**（10,423 句）转换成项目 8 类实体 / 28 个关系 key 的标注格式，再用 DeepSeek 预标生成 2,831 条新闻商业关系句补齐开源数据缺失的关系；汇总为 `ner_train 39,597 / ner_dev 4,534`、`rel_train 61,105 / rel_dev 8,418`，在 **Kaggle GPU** 上微调 `hfl/rbt3` 得到实体 BIO + 实体对关系两个模型（dev NER F1 0.730 / 关系正类 F1 0.857，耗时约 34 分钟）。接入为 `app/nlp/model_extract.py` 可选通道（环境变量 `IE_MODEL_ENABLED` 打开，默认关闭；模型缺失自动回退纯规则），提供 `fallback / union` 两种合并方式与置信度阈值；`python eval/hybrid_eval.py` 实测**第一版模型尚不能超过规则引擎**（金标准最好 0.949 vs 规则 0.955），因此默认不启用，详见 [`docs/model-training.md`](docs/model-training.md) |
| **RoBERTa 12 层 + marker_v1 + 语义有效性约束**（3.13.0） | 数据清洗后扩到 **NER 47,650 句 / 关系 79,408 对**：DuIE 2.0 只做关系（部分标注）、CLUENER2020 + MSRA 做 NER、DeepSeek 定向合成覆盖全部 28 个 key，并新增 `gen_negatives.py` 生成边界负例句（另保留 2,728 条硬负例 v5 对照实验），构建时归一化比对评测集做到 **0 泄漏**；关系输入改为 **marker_v1**（原文中嵌 `<e1><t:TYPE>…</e1>` / `<e2><t:TYPE>…</e2>`，特殊 token 随 tokenizer 保存，头尾倒序保持角色），基座换成 `hfl/chinese-roberta-wwm-ext`（12 层）。dev：NER F1 **0.8472**（P 0.859 / R 0.835）、关系正类 F1 **0.9457**（acc 0.9545 / Macro-F1 0.9428）；模型通道新增疑问句 / has_attr 否定与程度补语的语义有效性约束、默认阈值升到 0.95，`eval/hybrid_eval.py` 实测 **fallback 金标准 F1 0.956（规则 0.955）、通用矩阵 131/131 不回退**；默认仍关闭（`IE_MODEL_ENABLED=1` 启用），详见 [`docs/model-training.md`](docs/model-training.md) |
| **句型模板扩训与口语属性句**（3.14.0） | 新增 `training/gen_templates.py`：按 28 个关系 key 的 `head_types / tail_types` 约束 + 实体词表反推 7–12 种句式框架（主动 / 被动 / 把字 / 定中 / 口语变体，掺入规则词典外的日常说法），固定 seed 在 CPU 分钟级合成 **42,000 条关系句（每 key 1,500）+ 3,500 条有实体零关系负例**，归一化比对评测集 0 重叠；数据集 v6 达 **NER 90,577 句 / 关系 177,565 对**（正例 66,693 / NONE 110,872，稀有类 subsidiary / born / control 由 180~249 补到 1,500 以上，封顶 6,000），交付模型为 `hfl/rbt3` 微调（目录 293MB）：dev NER F1 0.8915（真实来源分项与旧版同水平）、关系正类 F1 0.9482 / Macro-F1 **0.9753**（旧 0.918），端到端 fallback 阈值 0.95 金标准 F1 **0.956** / Macro 0.971 / 通用矩阵 **145/145**；12 层 RoBERTa v6 的 dev 更高（NER 0.9216 / 关系 Macro 0.9827）但端到端金标准多 3 条误报（F1 0.938），留作对照；同版修口语句末语气词属性句（`丽江的树真美啊` → 树 —属性→ 美；疑问 / 否定仍 0 输出），通用矩阵扩到 **145 条**（145/145），详见 [`docs/model-training.md`](docs/model-training.md) |
| **地名补录与开放兜底语义守卫**（3.14.1） | `LOC_GAZETTEER` 补录 丽江 / 大理 / 张家界 / 西双版纳，`丽江的树真美啊` 现输出 丽江(LOC) + 树(CONCEPT) + 美(ATTR)，关系仍是 `树 —属性→ 美`（与「昆明的花真美啊」同口径：定语「…的」不并进中心语头实体，地点本身作为独立 LOC 实体保留）；补录后暴露 `open_rel.py` 开放谓词兜底缺语义守卫——有地名作锚点时「丽江的树真美吗 / 不美啊」会被猜成 `丽江 —action→ 真美吗`，现与 attr / copula / 模型通道同口径：疑问句（吗 / 呢 / ？/ 是否…）与否定句（不 / 没 / 别 / 未 / 莫，排除「非常 / 特别」）分句不产出开放关系；通用矩阵仍 **145/145**（E14 期望补上 丽江 LOC，F15/F16 改为无地名同型句「这棵树真美吗 / 不美啊」保持真正 0 输出），金标准 F1 0.955 不变 |
| **猜测质量修复与多候选解读**（3.15.0） | 修开放谓词兜底的三类误猜：叠字副词（`慢慢`）不再当人名（叠字副词黑名单 + jieba 词性排除）、含「的 / 地 / 得」的短语（`脚下的路`）不再当地名、泛称主语（`公司总部`）不再当动作头；未登录名词允许猜类型并标来源 `guess` / 置信度 0.55——单个整词普通名词（含单字 `风`）可作开放谓词主语、剥掉「……的时候」后 `风掠过窗沿的时候，总带着一点松弛的暖意。` → **风(CONCEPT, 猜测 55%) —掠过→ 窗沿(CONCEPT, 猜测 55%)**，文艺句不再出现 `慢慢(PERSON)` / `脚下的路(LOC)`（其余 6 条通用用例的产品技术类型保持）；新增 `ambiguity.py` **多候选解读**：先认「A 和 B + 动词」并列人物句，再对「他的 / 她的 + 亲属称谓 + 动词 + 他 / 她」按同句前文人物逐个候选生成解读——`小明和小王打架了，他的爸爸打了他` → 候选 1（主结果，58%）`爸爸 —打→ 小明` + `小明 —亲属→ 爸爸`；候选 2（42%）`爸爸 —打→ 小王` + `小王 —亲属→ 爸爸`；主结果取第一候选，其余写入 `result.alternatives`（附 `alternatives_note`，关系带 `explanation` 策略「代词指代候选解读」），置信度为**启发式先验非模型概率**；前端结果区顶部并列展示候选卡片与百分比，实体清单对猜测实体显示「猜测 55%」；金标准 F1 0.955 / 通用矩阵 145/145 不变，pytest **137 passed** |
| **文言系词、喜好判断句与可选 AI 兜底**（3.16.0） | 规则侧补两类高频漏抽：① `copula.py` 认文言系词「为 / 乃 / 系」（带上下文排除「因为 / 认为 / 作为 / 称为 / 为主 / 为例 / 为期 / 关系 / 联系 / 系列…」）并新增喜好判断句模板「A 是/为 我 最喜爱 之/的 B」——`吃饭为我生平最喜爱之事` → 实体 `吃饭(CONCEPT)` + `我(PERSON)`、关系 **我 —喜欢→ 吃饭**（`fond`，copula 0.62；`吃饭是我最喜欢的事`、`他的爸爸是我最喜欢的人` 同）；② `backfill.py` 修假人名与跨度错位：回填前剥「最 / 更 / 太 / 极为…」程度副词、禁止「是 / 为 / 乃 / 系」入实体、单类型 PERSON 回填只收干净的 2–4 字短名（`小明最喜欢吃饭` 不再产出 `小明最`，`我最喜欢吃饭` 不再产出错位 `我`），并修代词截断后 start 未随 raw 重算的偏移 bug；「为」判断句只在宾语以「一种 / 一类 / 一个…」等定义性词开头时成 `is_a`（`我们为学校争光` / `创始人为汤晓鸥` / `总额约为35亿美元` 均 0 关系）。**可选 AI 兜底**（默认关闭，仅规则 / 模型 / 候选解读全为 0 关系的句子调用 DeepSeek `chat/completions`，`json_object` 输出按同一套 8 类实体 / 28 类关系 schema 校验、实体须原文逐字子串、类型须满足关系约束、疑问与否定句跳过；置信度压到 0.55–0.74 低区间、`rule_base="llm"`、`explanation` 策略「LLM 兜底」，按文本 LRU 缓存 128 条、超时 12s、失败静默回退规则结果）：开关优先级请求 `use_llm` > 环境 `IE_LLM_FALLBACK=1`（密钥读 `DEEPSEEK_API_KEY`，模型 `DEEPSEEK_MODEL` 默认 `deepseek-chat`，地址 `DEEPSEEK_BASE_URL`）；前端工作台语言行下新增「AI 兜底 开 / 关」开关（默认关，仅随请求传入），实体清单对来源 `llm` 显示「AI xx%」。实测散文 `偶尔停下来喘口气也没关系，不用一直紧绷…` 开兜底 → 实体 `你 / 稳定 / 光亮…`（source=llm）+ `你 —action(想要)→ 稳定 / 光亮`（0.6），关兜底仍为 0 实体 0 关系；金标准 F1 0.955 / 通用矩阵 **145/145** / pytest **152 passed**（新增 15 条回归），规则链路原有分母不变 |
| **文艺 / 口语形容词属性扩展**（3.17.0） | 属性句兜底（`attr.py`）从「必须带程度副词」扩到日常与文艺句：① 程度副词补「越来越 / 有点 / 愈发 / 越发 / 无比 / 简直 / 真是 / 着实 / 略微 / 稍微 / 最 / 更」，形容词后可带「了 / 的 / 起来 / 了起来 / 极了 / 就好」（`这朵花太美了`、`天气越来越冷了`、`风也温柔了起来`、`这朵花美极了`）；② 无程度副词时按封闭形容词词表 + 叠词形态（AA / ABB / AABB）识别「X + 形容词 / 叠词 + 的」——`夜色温柔`、`岁月静好`、`阳光正好，微风不燥`（否定分句跳过）、`生活明朗，万物可爱`、`心里暖暖的`、`云朵软软的`、`星星亮晶晶的`、`日子甜甜的` 均输出 `主体 —属性→ 形容词`（ATTR 0.6，触发词标「形容词谓语 / 叠词形容词 / 程度副词」）；③ 主语可带「也 / 都 / 还 / 就」等副词小词（`他也很开心` → `他 —属性→ 开心`），并拒绝切进副词短语的残片与问候 / 祝福短句（`生日快乐`、`老师好`、`很漂亮` 仍 0 输出）；`小王跑得很快`（V 得补语）、否定 / 疑问、比喻句「生活像一杯温水…」保持 0，规则层不硬凑；金标准 F1 0.955 / Macro 0.972、通用矩阵 145/145 不变，pytest **161 passed**（新增 `test_attr_literary.py` 9 条） |
| **零关系句自动启用 AI 兜底**（3.18.0） | 按约定改为**默认自动**：规则 / 模型 / 候选解读全为 0 关系时，只要配置了 `DEEPSEEK_API_KEY` 就直接调用 DeepSeek 兜底，不再需要手动开开关——界面工作台「AI 兜底」开关 3.18.0 默认显示 **开**（3.19.0 起界面不再显示，行为默认保持开启）；`POST /api/extract` / `/api/extract/file` 省略 `use_llm` 默认走环境 `IE_LLM_FALLBACK`（缺省视为 1）；显式关闭方式：界面点「AI 兜底 关」/ 请求 `use_llm:false` / 服务端 `IE_LLM_FALLBACK=0`。实测散文句不带任何开关 → `你 —action(想要)→ 稳定 / 光亮`（来源 llm，0.6，低置信）；`use_llm:false` 仍为 0；评测脚本（gold / 通用矩阵 / hybrid）固定 `use_llm=False`，金标准 F1 0.955、通用矩阵 145/145 不变，pytest **162 passed**（新增默认自动调用 1 条，并给其他测试统一关兜底防联网） |
| **界面精简与异常输入自动追踪**（3.19.0） | ① **隐藏 AI 兜底开关**：工作台不再显示「AI 兜底」按钮与提示行，行为保持默认开启（零关系句自动调用 DeepSeek，低置信 0.55–0.74）；需要关闭仍可走接口 `use_llm:false` 或服务端 `IE_LLM_FALLBACK=0`。② **移除「领域配置」入口**：删除工作台按钮与配置抽屉（`UserConfigDrawer.vue` 及对应前端 API 调用），用户词 / 自定义关系 / 领域包不再从界面配置。③ **异常输入自动展示分步追踪**：抽取结果关系数为 0（含 0 实体）时，在结果区直接内嵌展开分步追踪，标出「断点 / 提示」步骤并默认展开失败步骤（分句 → 分词 → 实体识别 → 指代 / 模板 / 触发词 → 系词 / 属性 / 开放谓词 → 去重），无需再手动点抽屉；有结果时仍可点「分步追踪」查看。④ **刷新不再预填示例**：打开 / 刷新 `/app` 文本框与结果区保持空白，示例需手动点示例芯片；通用矩阵 145/145、金标准 F1 0.955、pytest 162 passed、前端 18 tests 不变 |
| **介绍页交互修复与动效升级**（3.20.0） | 修首页「点一下元素就消失、再也收不回来」的根因：`useReveal` 原先给 `.reveal` 加 `class="is-in"`，而 Vue 在 `:class`（`is-open / is-selected / is-done`）变化时会整体覆盖 `className`，把 `is-in` 擦掉 → 元素回到 `opacity: 0` 且仍占位拦截点击（看板行、能力列表项、FAQ、接口示例卡都会中招）；改用 `data-reveal="in"` 属性选择器后点击 / 切换 / 收起全部即时生效，「复原不了」不再出现。看板详情与 FAQ 改为 `grid-template-rows 0fr→1fr` 手风琴动画，配朱线自上而下绘制、内容上移淡入、＋→− 图标旋转；接口示例面板重跑时红色扫描带、首屏红线描绘、处理流程点阵分三段（散乱 → 收束 → 有序）依次入场；`prefers-reduced-motion` 全部关闭；`/theory` 原理页保持静态。顺带 `attr.py` 主语尾部剥「大多 / 本身…」——`日子大多平淡，可细碎的专注本身就很有力量。` → `日子 —属性→ 平淡`、`专注 —属性→ 有力量`（旧版头实体为 `日子大多 / 专注本身`）；金标准 F1 0.955 / Macro 0.972、通用矩阵 145/145、pytest 162 passed、前端 18 tests 不变 |
| **工作台入口组件库注册修复**（3.20.1） | 修「首页点『进入工作台』后没有输入框、上传 / 开始抽取没有样式、怎么都输入不了」：站内链接拦截把 `/` → `/app` 改成 `pushState` SPA 切页，但 `main.js` 只在首次加载 `/app` 时注册 Element Plus，组件库未注册让 `el-input` 退化成空标签（`el-button` 失样式、`el-collapse` 标题槽不渲染）。新增 `utils/entry.js` 的 `needsElementReload`：组件库未就绪（`window.__RE_EP_READY`）时进入 `/app` 走整页加载，`popstate` 回流同理；就绪后仍保留站内过渡；`/application` 等形近路径不误触发。新增 `tests/entry.spec.js` 3 条（前端 21 tests）；Playwright 复测首页进工作台可输入、示例抽取 18 实体 / 9 关系、回退前进与直接刷新正常、首页 ↔ 原理页仍 SPA；后端与评测口径未变 |
| **首页重写：双轨 · GINKGO ORBIT**（3.21.0） | 首页从「纸色校样」改为深蓝夜空的 3D 产品落地页，只讲功能、不写原理：Three.js（0.188）实时场景把两条电子轨道 + 96 片银杏叶 + 真实示例（腾讯收购搜狗）的实体关系图谱放在同一画面，滚动驱动 6 个镜头（首屏 + 五个功能章节：识别实体 / 抽取关系 / 证据追溯 / 中英双语 / 校正导出），聚焦阶段主关系弧线加亮、其余变暗；右侧 5 个分镜演示卡随章节切换（实体高亮 / 三元组置信度 / 证据句与判定链 / 双语 schema / 六种导出格式）。融入电子科技大学元素：导航与页脚校徽、`求实求真 · 大气大为 · 1956 · 成都` 与英文校名。下方依次是 7 张 Bento 功能卡（含 28 类关系云）、进入视口后滚动的评测数字（0.955 / 145/145 / 28 / 8 / 0）、工作台四视图截屏切换、FAQ 手风琴、银杏叶 CTA 与成电页脚；导航玻璃化、锚点偏移避让吸顶栏。性能与降级：`three` 单独成块、`orbitScene.js` 仅首页动态 import，WebGL 失败自动降级 SVG 静态海报，`prefers-reduced-motion` 只渲染静态帧；构建无体积警告。同步把工作台 / 页头过时的「19 类关系」改为「28 类关系」；后端与评测口径未变（F1 0.955 / Macro 0.972、通用矩阵 145/145、pytest 162 passed、前端 21 tests） |
| **系词属性与概念实体**（3.10.0） | 整句没有任何关系时，对「什么是 X」「A 是 B」「A 是一名 B」「A 属于 B」补出**概念实体 `CONCEPT`** 与 `is_a` 属性关系（标签「是」，「属于」句取「属于」）：`什么是星座，我是射手座，他是狮子座` 输出 5 个实体 + 2 条关系，`鲸鱼属于哺乳动物` 输出概念对，`小明是中国人` 整体回填并替换被包住的短实体「中国」；否定句 / 形容词谓语 / 疑问语气不猜，来源 `copula`、置信度 0.62 |
| **开放谓词兜底与社交/就读槽位**（3.8.0） | 一条已登记关系都没命中的句子，按「主语 + 动词 + 宾语」猜实体并**直接用句中动词当关系名**（`relation=action`，`relation_label` 为 讨厌 / 踢 / 写 / 拥有…），不再为每个新动词补触发词；同步补上社交（X 和 Y 是朋友 / X 是 Y 的老师 / X 的 Y 是 Z）与就读、在职（X 在 Y 读书 / 工作）的句式槽位猜测；`action` / `social` / `study` 入目录；3.10.0 再加 `is_a` 系词属性，共 27 类 |
| **亲属称谓与未知人名猜测**（3.7.0） | 新增 `kin` 亲属关系（爸爸 / 妈妈 / 哥哥 / 姐姐 / 妻子 / 丈夫等 23 个封闭称谓词），两端人物可由句式槽位直接猜出，不必先把人名收进词典：`灭霸的爸爸是灭建国`、`张三的妈妈是李芳`、`熊大是熊二的哥哥` 均输出 2 个人物 + 1 条亲属三元组；顺带支持 `X 的<亲属>是/叫 Y` 与倒装 `X 是 Y 的<亲属>` 两种语序 |
| **回填去重修复**（3.6.1） | 修复「熊二爱吃蜂蜜」这类分句：jieba 把「熊二爱」整段标成 `nr`，回填出「熊二」后旧实体仍留在结果里（界面只剩 1 个错误人物、0 条关系）。现在回填结果与旧实体重叠时以回填为准丢弃旧实体，输出 `熊二 —喜欢→ 蜂蜜`；新增 G17 用例 |
| **效果评测**（开发者 CLI，3.1.0 起不进界面） | 内置 **22 段**人工标注金标准集（80 条关系），`python eval/run_eval.py --json` 输出 P/R/F1、分类型指标与漏抽/误抽明细。3.1.0 移除界面评测台与 4 个 `/api/eval*` 接口，评测退守命令行，理由见 ADR 0010 |
| **消融实验**（2.8.0） | `python eval/ablation.py` 用进程内 patch 逐个关掉三项手写机制重跑 22 篇金标准，**不改生产代码**：指代消解 −0.040 F1、主语链 −0.012、触发词容错 −0.012，三项全关 −0.066（F1 0.955→0.889）。证明每项机制都有可测贡献，工作量和思考是数字而非描述；3 条 pytest 守住「关掉机制必须变差」与「patch 不泄漏」 |
| **技术决策记录**（2.8.0 起，3.3.0 更新） | [`docs/decisions/`](docs/decisions/) 十二篇 ADR：中文自研规则不用 LTP/BERT、英文用 spaCy、推断关系强隔离、下线演示层功能、下线信息甄别与断言极性、收敛为三个入口、去 AI 味与评测退守命令行、**恢复滚动显现与换品牌标记**、**一屏只放一屏内容**。每篇按「背景 / 考虑过的方案 / 决策 / 取舍理由 / 事后证据」写，回答"为什么这么做而不是更省事的做法"——包括做过又撤掉的功能为什么撤，这是答辩时可复述、可追问的思考证据 |
| **原理说明页**（3.0.0） | `/theory`：一张 SVG 流水线图（分句 → 分词 → 实体四通道 → 指代/主语链 → 关系模板与触发词 → 归一去重）+ 19 类关系的真实例句图例（从金标准实际抽取，覆盖不到的诚实标注缺口），让"系统怎么工作"不只在 README 里 |
| **交互体验** | 内置 4 条中文新闻示例（一键切换并自动抽取）、空状态引导、字数计数、错误提示、响应式布局（≤1120px 单列，≤720px 顶栏与页签自动换行且 390px 无横向溢出）；结果与证据双向联动（表格→原文定位、图谱→三元组下钻、统计→原文定位）；长文本按 40 块分批挂载；图谱超过 80 个节点自动降级为环形布局。3.1.0 起全站标题衬线、正文无衬线；3.3.0 起首页按一屏一屏翻，翻到哪一屏、哪一屏才依次浮现，reduced-motion 下全关 |
| **上线最小安全集** | CORS 默认只放行本机开发源（不再 `*`）、per-IP 滑动窗口限流、全局请求体上限、上传扩展名 + magic bytes 双检、PDF 页数上限与解析硬超时、DOCX 解压体积检查、结构化访问日志与 `X-Request-ID`；完整配置清单与生产 checklist 见 `backend/.env.example` |

### 界面截图

以下均为 3.3.1 在 1440×900 / 390×844 真实浏览器截图，不是示意图。

首页首屏只放一屏：衬线标题 + 一句说明 + 两个动作，说明与按钮依次浮现；接口契约面板在下一屏，翻下去才出现。

| 首屏（打开态，1440） | 首屏（390） |
| --- | --- |
| ![首页首屏](docs/screenshots/80-landing-first-1440-3.3.png) | ![首页首屏窄屏](docs/screenshots/80-landing-first-390-3.3.png) |

往下翻一屏，是接口契约面板：点左侧句子，右侧列出真实字段值，可现场重跑 `/api/extract`。

![接口契约面板](docs/screenshots/81-landing-demo-1440-3.3.png)

首页「能力」切换器（点击或方向键固定选中，右侧详情卡常驻）与纸墨朱价值段（纯 CSS 校样批注几何，无 AI 生成插画）：

| 能力切换器 | 价值段：纯 CSS 校样批注主视觉 |
| --- | --- |
| ![能力切换器](docs/screenshots/72-landing-capabilities.png) | ![价值段](docs/screenshots/73-landing-closing.png) |

原理说明页（`/theory`）：五步流水线 SVG、19 类关系的真实例句图例与引擎取舍。

![原理说明页](docs/screenshots/61-theory-1440.png)

工作台全貌与四个视图：

![工作台](docs/screenshots/62-workbench-1440.png)

| 关系三元组 | 关系图谱 |
| --- | --- |
| ![三元组](docs/screenshots/63-triples.png) | ![关系图](docs/screenshots/64-graph.png) |

| 统计洞察 | 历史记录 |
| --- | --- |
| ![统计](docs/screenshots/65-stats.png) | ![历史](docs/screenshots/68-history.png) |

三元组展开行即「为什么抽出来」——命中策略、模板骨架、类型约束、置信度构成与 4 步判定链；工具栏同时提供新增 / 撤销重做 / 保存校正 / 另存副本，人工校正就在同一条路径上。

![为什么抽出来](docs/screenshots/66-explain.png)

量化证据改为开发者命令行：`python eval/run_eval.py --json` 实测 **P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972**，`python eval/ablation.py` 给出逐项机制贡献；不占产品界面（ADR 0010）。

390px 窄屏：顶栏与页签自动换行、输入框完整可见，无横向溢出。

| 390 首页 | 390 工作台 |
| --- | --- |
| ![390 首页](docs/screenshots/70-landing-390.png) | ![390 工作台](docs/screenshots/71-workbench-390.png) |

### 中英双引擎

工作台顶部把语言切到 English，同一套界面立即走 spaCy 引擎。下面这段英文实测抽出三条三元组——`Apple —收购→ Sogou Inc.`、`Sundar Pichai —任职于→ Google`、`Jack Ma —创立→ Alibaba`，关系标签、配色、置信度呈现与中文完全一致；触发词列显示 `acquired` / `is CEO of` / `founded`，证明是从英文原句锚定的，不是套中文规则：

![英文抽取](docs/screenshots/69-workbench-en.png)

两个交互设计点（截图里是静态的，实际是联动的）：

- **证据链穿透**：三元组行的「原文」按钮 → 跳到实体标注视图并高亮该证据句；图谱节点 → 切到三元组并带上「实体：腾讯 ✕」筛选；统计页句子行 → 定位到原文。目的是把「这条关系凭什么抽出来」的核对成本压到一次点击。
- **输入 / 结果自适应配比**：抽取完成后左栏从 396px 收窄为 236px 摘要卡（标题 + 字数/句/实体/关系），阅读区宽度增加约 40%，`Ctrl/⌘ + E` 随时展开；≤1120px 自动禁用，保持单列布局。

界面语言按一套固定纪律构建，不是逐处调出来的：

- **支点**：每一条抽取结果都钉在原文的某句话上。界面因此按校对稿设计，正文是原件（全界面唯一 16px 阅读字号），彩色只负责标出证据位置，表格和图谱是批注的索引。
- **共享字阶**：首页 14 / 16 / 20 / 32 / 48 五档与工作台三档都引用 `:root` 的 `--brand-scale-*`；工作台密集表格保留 12px caption 密度对；间距只用 2 / 4 / 8 / 12 / 16 / 24 / 32 / 48；圆角全站一个决定，4px。
- **两页共用一张纸**：品牌色值只在 `styles.css` 的 `:root` 定义一次（纸底 `#f6f3ea` / 纸面 `#fffdf6` / 纸影 `#ebe5d6` / 墨 `#1e1c18` / 灰墨 `#615d52` / 朱 `#a8322a` / 深墨 `#201e19`），首页、工作台、404 与 Element Plus 皮肤都引用同一组 `--brand-*`；层次靠纸色明度阶而不是描边，19 类实体与关系的数据色保持独立不动。
- **动效统一**：`styles.css` 的 `:root` 是全站唯一节奏源 —— 单一曲线 `cubic-bezier(0.22, 1, 0.36, 1)`、六档时长（按压 140 / 交换 200 / 状态 300 / 位移 500 / 显现 700 / 扫光 600ms）；只动 `transform` 与 `opacity`，`prefers-reduced-motion` 下只留终态。3.3.0 起首页按「一屏一屏」排：每屏 `min-height: 100svh`、内容垂直居中，首屏只放标题、说明和两个动作，翻下去才见到示例屏（3.3.1 删掉了首屏底部那个「往下看」按钮，翻页交给浏览器原生滚动）；入场以 `[data-screen]` 为单位整组触发（`useReveal`），屏顶进到视口 62% 才启动，屏内按 DOM 顺序各错开 90ms、最多五级。首屏高度扣掉吸顶导航的实际高度，打开时下一屏一个像素都不露出。自带 transform 的区块（价值段主视觉、倾斜的边界卡）挂在外层容器上显现，避免与入场 transform 打架。
- **跨页签名**：朱线是唯一贯穿的签名细节——品牌标记（朱笔圈住一行原文，牵出关系线到朱色节点）、首页朱笔下划线、工作台证据定位的句下朱线、首页价值段的朱圈批注；三处字标共用同一个 `BrandMark.vue`。页签指示条按真实 `offsetLeft` 单条滑动，高频列表（句子 / 表格 / 下拉项）不做 stagger，切页签不重播入场。
- 标题用中文衬线系统栈（宋体 / 思源宋体），正文用无衬线系统栈，都离线可用、无网络字体；数字统一 `tabular-nums`。

### 首页：双轨 · GINKGO ORBIT（3.21.0）

首页是产品落地页（Persuade），只有一个主行动「进入工作台」，文案只回答「系统能做什么」，不铺开算法原理（原理留在 `/theory` 与本文第五节）。

- **主视觉**：`frontend/src/landing/orbitScene.js` 用 Three.js 0.188 直接搭 WebGL 场景——背景 `#041228` 深蓝夜空 + 指数雾；两条交错电子轨道（蓝 / 橘 + 淡蓝外轨）带电子沿椭圆巡游；96 片程序化银杏叶（`InstancedMesh`，扇形 + 中央缺口）缓缓飘落；9 个实体节点与 8 条贝塞尔弧线复刻真实示例「腾讯收购搜狗」，边按滚动进度逐条绘制、光子沿线巡游；`EffectComposer` + `UnrealBloomPass` 控光晕，Bloom 随镜头状态在 0.34–0.5 间变化。
- **滚动分镜**：`IntersectionObserver` 判定当前章节，`setStage(i)` 在 6 个镜头间指数平滑插值（机位纵深、图形旋转、关系显隐、节点亮度、泛光强度、聚焦）；`setProgress` 让镜头随章节进度缓慢推移，滚到证据章节时主关系加亮、其余弧线与节点压暗。
- **成电元素**：校徽（`frontend/public/uestc-logo.png`，透明底）出现在吸顶导航与页脚，导航副标「电子科技大学 · UESTC」，首屏眉标与页脚写「1956 · 成都」与校训「求实求真 · 大气大为」，页脚带英文校名；主色取校徽深蓝，橘红对应关系高亮，金色对应银杏。
- **页面结构**：首屏（标题 / 释义 / 双 CTA / 特性 chips / 浮动示例卡）→ 五个功能分镜（识别 · 抽取 · 追溯 · 双语 · 闭环）→ Bento 功能矩阵（28 类 / 8 类 + 19 商业 + 9 日常关系云、可解释性、双引擎、人工校正、导出、历史、隐私）→ 评测数字（进入视口后 1400ms 滚动到终值）→ 工作台四视图截屏切换 → FAQ → CTA → 成电页脚。导航带锚点高亮与 `scroll-margin-top`，避免标题被吸顶栏遮住。
- **降级与性能**：场景走 `import('../landing/orbitScene')` 动态加载，`three` 由 Vite `manualChunks` 单独成块（约 593 kB，gzip 147 kB），只在首页下载；WebGL 初始化失败显示 SVG 静态轨道海报；`prefers-reduced-motion` 下不启动动画循环，只渲染一张与当前章节一致的静态帧；标签页隐藏时暂停渲染。导航 / 分镜文案不触发任何网络请求，后端未启动也能完整展示。
- **文案口径**：首页所有数字与能力描述对齐 3.21.0 现状（8 类实体 / 28 类关系 = 19 商业 + 9 日常）；`/theory` 原理页与历史文档中「19 类金标准关系」指 gold.json 覆盖的 19 类商业关系，口径不同，不混改。

### 首页（3.3–3.20 纸色校样版，3.21.0 已由上一节取代）

以下记录 3.3–3.20 期间的首页设计，现仅作历史参考；`/app` 工作台与 `/theory` 原理页仍沿用其中的纸色与朱红体系。

上面那套纪律是工作台的。首页是另一种模式（Persuade），不复用工作台布局：它是产品落地页，只有一个主行动「进入工作台」。这一版按「交付产品」而不是「作业汇报」重做——**评测区块、指标行、规格表、各段说明句、课程作业字样与操作提示全部摘除**，能靠界面表达的不再写成文字。

方向仍由 `design-taste-frontend` 的 `draw.mjs --sector dev-tool --direction borrowed-category`（seed `687035355`）抽出，借用类别为**中文报纸的校样**。这套身份只保留在视觉层（纸色、红笔、边注栏），不进入任何可见文案。

- **色纸世界**：纸底 `#f6f3ea`、纸面 `#fffdf6`、墨 `#1e1c18`、校改红 `#a8322a`；首页与工作台共用这套色值，朱红同时承担主按钮、焦点环、页签指示条与证据句定位，19 类数据色只负责标出实体位置。
- **排版令牌**：字号 5 档 `14 / 16 / 20 / 32 / 56`，56px 只出现在首屏一处；中文大标题 `letter-spacing: 0`、`line-height: 1.16`、`font-weight: 500`；正文 `16px / 1.63`、`max-width: 34em`；断点 56 → 40 → 32 渐进；`line-break: strict` 与 `text-spacing-trim: space-first`。
- **两个创新模块**（单页上限 2 个，其余全走标准控件）：① **接口契约面板**——点左侧句子，右侧列出 `relation / confidence / trigger / sentence_index / evidence` 的真实字段值，「调用接口重跑」打 `/api/extract` 并回显 HTTP 状态、句数、关系数与实测往返耗时；② **纸墨朱主视觉价值段**——按 Figma AI 工作流生成深墨纸纹与朱红批注笔触（额度耗尽/失败才降级 ImageGen），图内无可读文字与 Logo。
- **常驻详情切换器**（标准控件 + 动效，不新增交互范式）：能力区块改成左右分栏，点击或上下方向键固定选中，hover 只做视觉，右侧详情卡常驻并跟随滚动（`position: sticky`），内容用交叉淡入替换，红色指示条按真实行位置滑动。
- **动效层**（只用 `transform / opacity`，沿用项目 `--ease`）：一屏一屏翻——`[data-screen]` 屏顶进到视口 62% 时整屏启动，屏内按 DOM 顺序各错开 90ms（`useReveal`，只播一次）；切换句子时字段交叉淡入；按钮按压 140ms。`prefers-reduced-motion` 下全部关闭且内容默认终态可见，hover 变换只在 `pointer: fine` 生效。可见性用 `getBoundingClientRect()` 在 `requestAnimationFrame` 里主动判定，不依赖 `IntersectionObserver` 的阈值穿越。
- **叙事顺序**：首屏 → 接口契约面板 → 价值段 → 能力 → 真实输出样例 → 处理流程 → 四视图截图 → 适用范围 → FAQ → 整条 CTA → 页脚。

---

## 二、技术栈

| 层次 | 选型 | 说明 |
| --- | --- | --- |
| 前端框架 | Vue 3（`<script setup>` 组合式 API） | 组件化拆分工作台 / 表格 / 图谱 / 统计 / 历史抽屉 |
| UI 组件库 | Element Plus 2.8（中文 locale） | 输入、表格、抽屉、分页、消息提示等 |
| 可视化 | ECharts 5（graph 关系图） | 力导向与环形两种布局，支持拖拽与导出 |
| HTTP | Axios | 统一拦截后端 `detail` 错误信息 |
| 构建 | Vite 5 | 开发代理 `/api` → `127.0.0.1:8000`，产物 `dist/` |
| 后端框架 | FastAPI（Pydantic v2 校验） | 自动生成 OpenAPI 文档 `/docs` |
| 服务器 | Uvicorn | 单进程即可同时托管 API 与前端静态资源 |
| 数据库 | SQLite（标准库 `sqlite3`） | 零配置，`backend/data/app.db` 单文件持久化 |
| NLP（中文） | jieba 0.42 + 自建词典 + 触发词规则 | 自研纯规则流水线，无需下载模型，毫秒级响应，确定性可复现 |
| NLP（英文，可选） | spaCy 3.8 + `en_core_web_sm` | NER + 依存句法，约 12MB 模型；未安装不影响中文链路，同 schema 输出 |
| 文档解析 | PyMuPDF（`pymupdf`）+ `python-docx` | 可选依赖，只用于 PDF / DOCX 的本地文字层提取；不做 OCR、不联网，缺失时仅这两种格式报明确错误 |

---

## 三、目录结构

```
软件工程作业（修改框架版）/
├─ backend/
│  ├─ app/
│  │  ├─ main.py              # FastAPI 入口：SPA 托管、GZip、CORS、限流/体限/日志、路由注册
│  │  ├─ db.py                # SQLite 建表、幂等迁移、FTS5、增量计数、records/relations 读写
│  │  ├─ store.py             # 人工校正留痕查询层（eval_runs 已随界面评测台删除）
│  │  ├─ security.py          # 来源白名单、限流、请求体上限
│  │  ├─ samples.py           # 4 条内置中文新闻示例
│  │  ├─ nlp/
│  │  │  ├─ lexicon.py        # 实体词典、28 类关系规则、句式模板、触发词索引
│  │  │  ├─ tokenizer.py      # 分句 + jieba 分词（注入自定义词典）
│  │  │  ├─ entity.py         # 实体识别（词典/后缀/上下文/词性 四通道 + 重叠消解）
│  │  │  ├─ relation.py       # 关系抽取（句式模板优先、触发词扫描兜底、去重与置信度）
│  │  │  ├─ evaluation.py     # P/R/F1 评测核心，CLI 与消融共用一处实现
│  │  │  ├─ explanation.py    # 把一条三元组还原成「为什么抽出来」（纯函数，不参与判定）
│  │  │  ├─ english.py        # 英文引擎：spaCy NER + 依存句法，同 schema 输出
│  │  │  ├─ language.py       # 语言自动识别：CJK 占比确定性判别，auto 分流
│  │  │  └─ pipeline.py       # analyze(text, custom_terms, custom_triggers, language) 双引擎出口
│  │  └─ routers/
│  │     ├─ extract.py        # /api/extract、/api/extract/file、/api/health
│  │     ├─ meta.py           # /api/records（含人工校正）、/stats、/samples、/schema
│  │     └─ quality.py        # /api/records/{id}/entities（实体校正；评测已退守 CLI）
│  ├─ data/app.db             # SQLite 运行时数据（WAL 模式；已移出 git 跟踪）
│  ├─ .env.example            # 生产配置清单与最小 checklist（代码不自动加载 .env）
│  ├─ devtools/check.py       # 离线自检脚本：对内置示例跑抽取并打印结果
│  ├─ eval/
│  │  ├─ gold.json            # 22 段人工标注金标准集（80 条三元组，19 类关系全覆盖）
│  │  ├─ run_eval.py          # CLI 入口，调用 nlp/evaluation.py（--json 可机读输出）
│  │  ├─ ablation.py          # 消融实验：进程内 patch 逐项关掉机制重跑，不改生产代码
│  │  └─ REPORT.md            # 评测报告：指标、分类型结果、错误分析
│  ├─ tests/                  # pytest 回归测试（83 条，临时库隔离）
│  │  ├─ conftest.py          # 每个用例把 db.DB_PATH 指向 tmp_path，不碰真实 app.db
│  │  ├─ test_api.py          # 抽取/上传编码/错误码/静态路径穿越
│  │  ├─ test_features.py     # FTS5/增量计数/健康信息/快照校正
│  │  ├─ test_features_v13.py # 版本/实体级校正/PDF·DOCX 上传
│  │  ├─ test_features_v14.py # CORS/请求体上限/限流/伪造魔数/PDF 页上限
│  │  ├─ test_features_v15.py # 可解释性：解释字段结构与三元组不变
│  │  ├─ test_corrections.py  # 快照保存/人工校正/实体快照回写
│  │  ├─ test_nlp.py          # 主语链 / 双方 / 后者供应 / 机构名边界点状回归
│  │  ├─ test_ablation.py     # 消融：patch 复原、基线一致、机制有贡献
│  │  ├─ test_features_v24.py # 英文引擎：NER/依存句法/句式模板/同 schema/降级/API
│  │  ├─ test_features_v25.py # 语言自动识别 + 手动覆盖 + 版本/品牌
│  │  └─ test_features_v26.py # 版本门槛、SPA 三入口回落、构建产物完整
│  ├─ pytest.ini              # testpaths 与 pythonpath
│  ├─ ruff.toml               # 只开 F / E9，聚焦未定义名与未使用导入
│  ├─ requirements.txt        # 含可选本地解析库 pymupdf / python-docx
│  ├─ requirements-en.txt     # 英文引擎可选依赖：spaCy（中文链路零模型依赖）
│  └─ requirements-dev.txt    # pytest + httpx + ruff
├─ .github/workflows/ci.yml   # push / PR 跑依赖锁校验、ruff、pytest、F1 门槛与 npm build
├─ frontend/
│  ├─ public/uestc-logo.png   # 电子科技大学校徽（透明底），首页导航与页脚使用
│  ├─ src/
│  │  ├─ App.vue              # 站点分流 + 工作台（校正栈、深链、导出、工具入口）
│  │  ├─ landing/orbitScene.js# 首页 Three.js 场景：电子轨道 / 银杏叶 / 关系图谱 / 镜头状态
│  │  ├─ main.js / styles.css # 按入口挂载、全站设计系统（仅 /app 加载组件库）
│  │  ├─ element-setup.js     # Element Plus 按需注册 + 中文 locale（工作台动态 chunk）
│  │  ├─ element-overrides.css# 组件库皮肤覆盖，排在组件库 CSS 之后加载
│  │  ├─ api/client.js        # Axios 封装（抽取/记录/统计/实体校正）
│  │  ├─ utils/export.js      # 导出构建：CSV / JSON / MD / GraphML / Cypher
│  │  ├─ utils/entities.js    # 实体归一、原文定位、校正后的实体同步
│  │  ├─ utils/labels.js      # 抽取来源 / 规则标签的唯一映射
│  │  ├─ utils/entry.js       # 站内切到 /app 且组件库未注册时走整页加载
│  │  ├─ data/landing-demo.json     # 首页演示数据：pipeline 真实抽取结果与关系目录
│  │  ├─ data/relation-examples.json# 原理页：19 类关系的真实例句（从 gold 实际抽取）
│  │  └─ components/
│  │     ├─ LandingPage.vue    # 产品首页：3D 主视觉、五个功能分镜、Bento、数字、四视图、FAQ、CTA
│  │     ├─ TheoryPage.vue     # /theory 原理说明：SVG 流水线 + 19 类关系例句图例
│  │     ├─ TextWorkbench.vue  # 文本输入、示例、上传（含 PDF/DOCX）、清空
│  │     ├─ EntityAnnotator.vue# 正文实体高亮 + 长文本分批渲染 + 实体校正入口
│  │     ├─ TripleTable.vue    # 三元组表格（过滤/校正/解释展开/导出 CSV）
│  │     ├─ RelationGraph.vue  # ECharts 关系图（大图自动降级环形布局）
│  │     ├─ StatsOverview.vue  # 指标卡、类型分布、句级统计、全库累计
│  │     ├─ HistoryDrawer.vue  # 历史记录抽屉（检索/载入/删除/清空）
│  │     └─ EntityFixDialog.vue# 实体级校正：边界 / 类型 / 归一写法与增删
│  ├─ tests/                  # Vitest：实体同步 / 标签映射 / 导出列
│  ├─ eslint.config.js        # ESLint 9 flat config（Vue + browser globals）
│  ├─ public/                 # favicon.svg、robots.txt、media/（系统字体，无网络字体文件）
│  ├─ dist/                   # 生产构建产物（npm run build 生成，不入版本库；后端检测到即单端口托管）
│  └─ index.html / vite.config.js / package.json
├─ docs/
│  ├─ decisions/              # 7 篇 ADR（0001/0002/0006/0007/0008/0009/0010）
│  └─ screenshots/            # 首页、原理页、工作台四视图、校正、解释、窄屏等实际截图
└─ README.md
```

---

## 四、快速开始

### 1. 环境要求

- Python **3.10+**（开发与验证环境：3.11.9）
- Node.js **18+**（开发与验证环境：v24.17.0）、npm

### 2. 启动后端

```bash
cd backend
python -m pip install -r requirements.txt
python main.py                # 一键启动（推荐），访问 http://127.0.0.1:8000
# 可选参数：python main.py --port 9000 ｜ python main.py --reload（开发热更新）
# 等价旧方式：python -m uvicorn app.main:app --reload --port 8000
```

`requirements.txt` 里的 `pymupdf` 与 `python-docx` 只用于 PDF / DOCX 上传的本地文字层解析；纯文本抽取不依赖它们，未安装时这两种格式会返回明确的错误提示，其余功能不受影响。所有解析都在本机完成，不上传、不调用云端模型。

**英文引擎（可选）**：中文链路零模型依赖、开箱即用。若要工作台切到 English 用 spaCy 引擎，额外装：

```bash
python -m pip install -r requirements-en.txt
python -m spacy download en_core_web_sm
```

国内网络下载模型卡住时，可改用镜像直装 wheel（命令见 `requirements-en.txt` 注释）。未装模型时 `health` 报 `engines.en.available=false`，英文抽取返回 503 提示，**中文与其它功能完全不受影响**——两个引擎按语言分流，互不拖累。

- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>（`version` 为 `3.21.0`）

### 3A. 前端开发模式（热更新）

```bash
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>（Vite 默认绑定 `localhost`，若用 `127.0.0.1` 无法访问请改用 `localhost`），Vite 会把 `/api` 代理到 `127.0.0.1:8000`。

### 3B. 生产模式（单端口，推荐用于演示）

```bash
cd frontend
npm install
npm run build          # 产物输出到 frontend/dist
cd ../backend
python -m uvicorn app.main:app --port 8000
```

后端检测到 `frontend/dist` 后会自动托管静态资源，**直接访问 <http://127.0.0.1:8000/> 首页即可**（无需另起前端服务）；点「进入工作台」或访问 <http://127.0.0.1:8000/app> 开始抽取，访问 <http://127.0.0.1:8000/theory> 看原理与关系例句。上传前请确认 `dist/` 中有 `favicon.svg`、`robots.txt`、`fonts/`、`media/` 与最新 `assets/`，它们都是首页所需资源。`frontend/dist/` 是构建产物、不入版本库（`.gitignore` 已忽略 `dist/`），克隆仓库后必须先执行上面的 `npm run build`，8000 端口才有页面可看；不构建时 8000 只提供 API，开发请用 3A 的 `npm run dev`。

### 3C. 对外部署的最小配置

本机零配置即可跑；挂到公网前请按 `backend/.env.example` 用环境变量注入以下值（代码不自动读取 `.env` 文件）：

| 变量 | 作用 |
| --- | --- |
| `APP_ALLOWED_ORIGINS` | 跨域白名单，默认只放行本机 8000 / Vite 5173，生产填自己的域名 |
| `APP_API_TOKEN` | 设置后所有非只读 `/api` 请求须带 `X-API-Token` |
| `APP_RATE_LIMIT_PER_MIN` | 每个 IP 每分钟 `/api` 请求上限，默认 120 |
| `APP_MAX_BODY_BYTES` | 全局请求体上限，默认 4 MB（单文件另受 2 MB 限制） |
| `APP_PARSE_TIMEOUT` | PDF / DOCX 本地解析硬超时，默认 10 秒 |

再确认：HTTPS 由反向代理终止、服务只监听本机端口、后端以单进程运行、`backend/data/` 定期备份。

### 4. 离线自检（无需启动服务）

```bash
cd backend
python devtools/check.py
```

脚本会对 4 条内置示例执行抽取，打印实体数与三元组明细，用于回归验证 NLP 模块。

### 5. 效果评测

```bash
cd backend
python eval/run_eval.py            # 表格报告 + 漏抽/误抽明细
python eval/run_eval.py --json     # 机读格式，便于接入 CI
```

在 `eval/gold.json` 的 **22 段人工标注文本（80 条三元组 / 19 类关系全覆盖）**上计算 Precision / Recall / F1。当前结果 **P 0.974 · R 0.938 · F1 0.955 · Macro-F1 0.972**，完整的分类型指标与错误分析见 [`backend/eval/REPORT.md`](backend/eval/REPORT.md)。

**为什么分数比旧版低，反而是进步**：2.6.0 之前这个集只有 10 段，且与规则同源，F1 报 0.98。2.7.0 扩到 32 段后掉到 0.893，量出了过拟合的程度。2.9.0 下线信息甄别与断言极性，把当时为负例加的 8 条纯负例与 2 条混合例移出金标准，回到 22 段真实案例 / F1 0.921——**评测数字重新只反映抽取能力**，不再被「这条负例该不该算」的口径稀释。代价是放弃了一层断言理解，取舍理由见 ADR 0008。

**已知限制（写在明处的失败模式）**：① 「A隶属于B，位于C」这类零主语分句已由主语继承处理，但「该公司隶属于 X，总部位于 Y」里主语仍可能继承到宾语 X 而非话题主语 A；② 词典覆盖偏商业/科技，文化机构与历史人物类文本召回偏低——没有为了这个评测集去补具体词条，否则又变成对着答案调规则。

3.1.0 起评测不再有界面入口：`/api/eval/gold`、`POST /api/eval`、`/api/eval/runs`、`/api/eval/runs/{id}` 与 `eval_runs` 表一并删除，只留 CLI 与消融两个开发者入口。两者都调用 `app/nlp/evaluation.py`，不存在第二套 P/R/F1 口径；删除理由见 ADR 0010。

### 6. 接口回归测试

```bash
cd backend
python -m pip install -r requirements-dev.txt
python -m ruff check app tests   # lint 门禁
python -m pytest -q              # 120 passed
python eval/run_eval.py --json   # F1 ≥ 0.85（当前 0.955）

cd ../frontend
npm install
npm run lint
npm test                         # 18 passed
npm run build
```

这些步骤与 `.github/workflows/ci.yml` 的 backend / frontend job 一致；`ruff.toml` 只开 `F` / `E9`，聚焦未定义名、未使用导入与语法错误这类会让程序悄悄坏掉的问题。

`tests/conftest.py` 在每个用例里把 `db.DB_PATH` 指向 `tmp_path` 下的临时库，测试不会污染 `backend/data/app.db`。3.0.0 精简时删除了只针对已下线功能的用例（标注闭环、案卷、触发词挖掘、知识库、复核、规则实验室、领域包），3.1.0 再删两个 `/api/eval*` 用例——保留全部核心链路与安全断言，测试套件从 182 条收敛到 83 条，与当前能力一一对应。

前端用 Vitest 覆盖实体归一与实体同步、规则来源标签、CSV / Markdown 的人工校正来源列；ESLint 负责组件与工具脚本的静态检查。

---

## 五、NLP 实现原理

> 想看逐行代码走查、c01 /「猪猪侠爱吃棒棒糖」两个逐例分析、通用领域扩展与泛化边界，见 [`docs/architecture-nlp-pipeline.md`](docs/architecture-nlp-pipeline.md)。

### 5.1 流水线

```
原始文本
  │ ① 分句：按 。！？；!? 与换行切分并保留字符偏移，合并过短碎片
  │ ② 分词：jieba.posseg 词性标注；启动时把词典中的机构/人名/地名/产品全部注入用户词典
  │ ③ 实体识别：四条通道并行产出候选，再统一消解
  │      · 词典精确匹配（机构、地名、人名、产品名录）
  │      · 后缀构词（"…有限公司 / …大学 / …研究院"；"…省 / …市 / …区"；
  │        机构名不从地名上扩展，避免"德国默克集团"被粘成"德国默克集团"）
  │      · 上下文正则（"CEO 张勇"、"张勇表示"、"由 王小川"）
  │      · 词性规则（nr/nrfg → 人物，ns → 地名，nt → 机构，nz → 产品）
  │     → 同位置去重、按长度与来源优先级消解重叠、过滤泛称（"子公司/该集团"）
  │ ④ 指代消解（DocumentContext，跨句维护）：
  │      · "该工厂/该公司" —— 依据 "投资建设了 XX 工厂" 的归属登记回指到主体
  │      · "双方/两者" —— 句内最近的两个机构，不足时回溯全文最近两机构
  │      · "后者/前者" —— 句内最近一组并列实体（"A 与 B"）中对应的一方
  │     → 指代词生成"伪实体"参与匹配，落地后替换为真实实体，不进入输出
  │ ⑤ 关系抽取：句内执行
  │      · 句式模板优先（如「{0}成为{1}的全资子公司」「{1}的CEO是{0}」）置信度 0.96
  │      · 触发词扫描兜底（收购 / 投资 / 出任 / 总部位于 …）按距离取最近且类型兼容的实体对
  │      · 主语链：分句以"并/且/也"开头时头实体继承上一分句主语
  │      · 隐性竞争："挤压/蚕食/抢占…市场份额"主语取全文话题实体
  │      · 被动（"被…收购"）、并列（"华为与比亚迪签署"）、后置定语（"总部位于杭州的A公司"）
  │ ⑥ 归一化与去重：(头, 关系, 尾) 取最高分、去除自环、按置信度排序、
  │    机构名去后缀生成 canonical；"总部位于" 覆盖泛化的 "位于"，
  │    "签署协议" 覆盖同向的 "供应"（供货协议类名词短语不再当作供应事件）
  ▼
{ entities, relations, entity_type_counts, relation_type_counts, stats }
```

### 5.2 实体类型

| key | 类型 | 颜色 | 识别依据 |
| --- | --- | --- | --- |
| `PERSON` | 人物 | 靛蓝 | 姓氏表（406 个姓氏 + 复姓）、职位上下文、言说动词、jieba `nr` |
| `ORG` | 组织机构 | 天蓝 | 机构后缀构词、机构名录、jieba `nt`、英文公司后缀（Inc/Corp/Group/Ltd） |
| `LOC` | 地理位置 | 青绿 | 行政区划后缀（省/市/区/县/州）、地名词典、jieba `ns` |
| `TIME` | 时间 | 琥珀 | `\d{4}年`、`\d{1,2}月\d{1,2}日`、"今年以来"等 |
| `MONEY` | 金额 | 紫 | 数字 + 亿美元/亿元/万元/元（排除"20 万名员工"等量词误判） |
| `PRODUCT` | 产品技术 | 玫红 | 产品词典、英文专名、jieba `nz` |

### 5.3 关系类型（28 类）

| key | 关系 | 头 → 尾 类型约束 | 说明 / 触发词示例 |
| --- | --- | --- | --- |
| `acquire` | 收购 | ORG → ORG | 一方取得另一方控制权（收购 / 并购 / 全资收购） |
| `invest` | 投资 | ORG/PERSON → ORG/LOC | 资金换取股权或向某地投资（投资 / 注资 / 建厂） |
| `control` | 控股 | ORG/PERSON → ORG | 持有对方多数股权（控股 / 持股） |
| `subsidiary` | 子公司 | ORG → ORG | 隶属与控股关系（全资子公司 / 成为…的子公司） |
| `employ` | 任职于 | PERSON → ORG | 人物在某组织任职（出任 / 担任 / CEO / 总裁） |
| `appoint` | 任命 | ORG → PERSON | 组织对人物的职务任命（任命 / 委任） |
| `headquarter` | 总部位于 | ORG → LOC | 组织总部所在地（总部位于 / 总部设于） |
| `locate` | 位于 | ORG/LOC → LOC | 实体地理位置（位于 / 坐落于） |
| `found` | 创立 | PERSON → ORG | 人物创建组织（创立 / 创办 / 创始人） |
| `founded_at` | 成立于 | ORG → TIME | 组织成立时间（成立于 / 创建于） |
| `graduate` | 毕业于 | PERSON → ORG | 教育背景（毕业于 / 就读于） |
| `born` | 出生于 | PERSON → LOC | 人物出生地（出生于 / 生于） |
| `cooperate` | 合作 | ORG → ORG | 业务协作（合作 / 战略合作，对称关系） |
| `compete` | 竞争 | ORG → ORG | 市场竞争（竞争 / 对手，对称关系） |
| `supply` | 供应 | ORG → ORG/PRODUCT | 产业链上下游供应（供应 / 供货 / 配套） |
| `sign` | 签署协议 | ORG → ORG | 签署合作协议（签署 / 签订 / 达成协议） |
| `sue` | 诉讼 | ORG/PERSON → ORG/PERSON | 法律诉讼（起诉 / 诉讼 / 索赔） |
| `launch` | 发布 | ORG → PRODUCT | 产品或技术发布（发布 / 推出 / 上线） |
| `belong` | 隶属于 | ORG → ORG | 行政隶属（隶属于 / 隶属） |
| `fond` | 喜欢 | PERSON → PERSON/PRODUCT/ORG/LOC | 通用日常喜好（喜欢 / 喜爱 / 爱吃 / 爱喝），开放论元允许触发词回填未登录实体 |
| `reside` | 居住在 | PERSON → LOC | 人物长期居住地（住在 / 居住于 / 定居于），开放论元允许回填 |
| `author` | 创作 | PERSON → PRODUCT | 人物创作的作品（作者 / 创作 / 撰写 / 著有），开放论元允许回填 |
| `kin` | 亲属 | PERSON → PERSON | 人物之间的亲属关系（爸爸 / 妈妈 / 哥哥 / 姐姐 / 妻子 / 丈夫等 23 个称谓），两端未知人名由句式槽位猜出 |
| `social` | 社交 | PERSON → PERSON | 朋友 / 同学 / 同事 / 老师 / 学生等角色称谓，支持「X 和 Y 是朋友」「X 是 Y 的老师」「X 的老师是 Y」 |
| `study` | 就读 | PERSON → ORG | 人物在某学校读书（X 在 Y 读书 / 就读 / 学习 / 上学） |
| `action` | 动作 | 人物/机构/地点/产品 → 各类 | 开放谓词兜底：句子没有任何已登记关系时，按主谓宾提取，关系标签取句中动词（置信度 0.55，实体来源 guess） |
| `is_a` | 是 | 人物/机构/地点/产品/概念/时间/金额 → 概念 | 系词属性兜底：整句没有任何关系时，按「A 是 B / A 是一名 B / A 属于 B」补出概念实体（CONCEPT）与属性关系（置信度 0.62，来源 copula；「属于」句标签为「属于」） |
| `has_attr` | 属性 | 人物/机构/地点/产品/概念/时间/金额 → 属性 | 属性句兜底：分句没有任何已登记关系时，按「X 很 / 真 / 非常 + 形容词」「X 是 形容词 的」「X 又 A 又 B」补出属性实体（ATTR）与属性关系（置信度 0.60，来源 attr） |

### 5.4 置信度计算

```
句式模板命中：0.96
触发词命中：0.93 − min(0.32, 0.013 × 头尾实体距离)
指代消解命中：0.90 − 距离惩罚（"该工厂/双方/后者"回指的三元组）
主语链命中：0.93 − 距离惩罚 − 0.03
修正项：被动句 −0.06 ｜ 并列结构 −0.05 ｜ 后置定语 −0.04 ｜ "的+职位" −0.05
最终夹在 [0.52, 0.98] 区间
```

### 5.5 三个关键工程要点

1. **实体识别必须受分词边界约束。** 早期版本直接对整句套机构后缀正则，`[\u4e00-\u9fa5…]{1,13}公司` 会把「以每股 58 美元的价格收购搜狗公司」整体识别为机构，进而吞掉其余实体、使关系数归零。改为"以 jieba 切分出的 token 为单位向前扩展"后彻底解决。
2. **句内坐标与全文坐标必须统一。** 实体携带的是全文绝对偏移，而模板/触发词匹配在单句内进行，二者混用会导致"永远找不到实体"。抽取前统一换算为句内相对偏移。
3. **泛称与虚词必须过滤。** "全资子公司 / 该公司 / 董事会"等泛称若被当作实体，会抢占头尾位置；同时必须保证触发词不落在实体内部（否则"腾讯**控股**"会被误抽成「王小川 控股 搜狗」）。

---

## 六、接口文档

**基础与抽取**

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/health` | 健康检查：版本（3.21.0）、关系类型总数（28）、记录数、库大小、FTS5 是否启用、并发上限、双引擎状态（`engines.zh` / `engines.en`，`engine=dual-engine` 表示两引擎都可用） |
| `POST` | `/api/extract` | 请求体 `{text, title, save, language, use_llm}`，返回 `{record_id, result}`；`language` 取 `auto`（默认）/ `zh`（自研规则引擎）/ `en`（spaCy 引擎），结果里回显 `language` / `language_detection`，每条关系带 `explanation`；`use_llm`（可选，布尔）只在规则零关系句上调用 AI 兜底（省略时读环境 `IE_LLM_FALLBACK`，默认开；显式 `false` 关闭）；英文模型缺失返回 503、并发超额返回 429 |
| `POST` | `/api/extract/file` | `multipart/form-data` 上传 `.txt/.md/.text/.pdf/.docx`（≤2MB），可选 `language` / `use_llm` query 参数；纯文本自动识别编码，PDF / DOCX 走本地解析库 |
| `POST` | `/api/trace` | 请求体 `{text, use_user_config}`，返回 9 个阶段中间快照（分句 / 分词 / 五路实体候选与消解 / 指代 / 模板 / 触发词 / 系词属性兜底 / 属性句兜底 / 去重）及最终 `result`；不落库，用于定位断点 |
| `GET` / `PUT` | `/api/user-config` | 读写通用领域配置：平权领域包、用户词典、自定义关系类型与触发词（持久化在 `backend/data/user_config.json`，不进版本库） |
| `GET` | `/api/domain-packs` | 列出当前可用的平权领域包及各包词条数 |

**记录与统计**

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/records` | 历史记录分页，参数 `limit / offset / keyword`；≥3 字走 FTS5 trigram 索引，短词回退 LIKE |
| `POST` | `/api/records` | 把当前结果另存为快照（三元组会先做类型与长度校验） |
| `GET` | `/api/records/{id}` | 单条记录详情（含实体与三元组，每条关系重建 `explanation`） |
| `PUT` | `/api/records/{id}/relations` | 用人工校正后的三元组整体替换，来源标记为 `manual`；可选 `entities` 一并回写实体快照；`sentence_index` 显式传 `null` 落库为 `-1` |
| `DELETE` | `/api/records/{id}` | 删除单条记录 |
| `DELETE` | `/api/records` | 清空全部记录 |
| `GET` | `/api/stats` | 全库统计：记录数、实体数、三元组数、平均耗时、热门关系、活跃实体 |
| `GET` | `/api/samples` | 内置示例新闻 |
| `GET` | `/api/schema` | 实体类型与关系类型目录（含颜色，供前端渲染）与 `relation_count` |

**实体校正**

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `PUT` | `/api/records/{id}/entities` | 实体级校正：替换实体数组并写入 `corrections` 留痕 |

评测在 3.1.0 退守 CLI（`eval/run_eval.py` 与 `eval/ablation.py`），不占 API 与界面，见 ADR 0010。

`result` 结构：

```json
{
  "text": "…原文…",
  "sentences": [{ "index": 0, "start": 0, "end": 37, "text": "…" }],
  "entities": [
    { "id": 1, "text": "腾讯控股", "type": "ORG", "start": 4, "end": 8,
      "confidence": 1.0, "source": "gazetteer", "canonical": "腾讯", "sentence_index": 0 }
  ],
  "relations": [
    { "head": "腾讯控股", "head_type": "ORG", "head_canonical": "腾讯",
      "relation": "acquire", "relation_label": "收购",
      "tail": "搜狗公司", "tail_type": "ORG", "tail_canonical": "搜狗",
      "confidence": 0.77, "evidence": "9月5日，腾讯控股宣布以每股58美元的价格收购搜狗公司…",
      "trigger": "收购", "rule_base": "trigger", "sentence_index": 0,
      "score_parts": { "base": 0.93, "distance_penalty": -0.16, "adjust": 0 },
      "matched_template": "",
      "explanation": {
        "strategy": "触发词锚定", "strategy_key": "trigger",
        "strategy_how": "以触发词为锚点，向左 / 向右寻找符合类型约束且距离最近的实体",
        "matched": "收购", "template": null,
        "type_constraint": "组织机构 → 组织机构",
        "confidence_parts": { "base": 0.93, "distance_penalty": -0.16, "adjust": 0,
                              "final": 0.77, "formula": "0.93 − 0.16（实体距离）= 0.77（限定在 0.52–0.98）",
                              "exact": true },
        "evidence": "…", "sentence_no": 1, "steps": ["…", "…", "…", "…"]
      } }
  ],
  "language": "zh",
  "entity_type_counts": { "ORG": 10, "PERSON": 3, "TIME": 2, "MONEY": 2, "LOC": 1 },
  "relation_type_counts": { "subsidiary": 1, "acquire": 1, "employ": 2 },
  "stats": { "char_count": 171, "sentence_count": 5, "entity_count": 18,
             "relation_count": 9, "elapsed_ms": 1.9 }
}
```

`score_parts` / `matched_template` 只为解释服务，不参与去重、排序与评测；`explanation` 由 `nlp/explanation.py` 的纯函数生成，实时抽取与历史记录共用这一份口径。判定的仍然是 `head / relation / tail` 三元组，因此加这些字段不会改变 P/R/F1。

---

## 七、数据库设计

```sql
CREATE TABLE records (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    title          TEXT    NOT NULL,
    text           TEXT    NOT NULL,
    source         TEXT    NOT NULL DEFAULT 'text',   -- text | file
    char_count     INTEGER, sentence_count INTEGER,
    entity_count   INTEGER, relation_count INTEGER,
    entity_types   TEXT,      -- JSON: {类型: 数量}
    entities_json  TEXT,      -- JSON: 实体数组
    elapsed_ms     REAL,
    created_at     TEXT       -- 本地时间 YYYY-MM-DD HH:MM:SS
);

CREATE TABLE relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id      INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    head TEXT, head_canonical TEXT, head_type TEXT,
    relation TEXT, relation_label TEXT,
    tail TEXT, tail_canonical TEXT, tail_type TEXT,
    confidence REAL, evidence TEXT, trigger TEXT, sentence_index INTEGER
);
```

三元组单独建表（而非仅存 JSON），便于后续做聚合统计与关系检索；`records.entities_json` 保留完整实体信息供历史记录复现。

`head_canonical / tail_canonical` 存归一后的实体名，使"腾讯控股"与"腾讯"在统计聚合中落到同一条记录——否则全库排行榜会把同一实体拆成多行。旧库在启动时由 `db._migrate()` 自动补列并回填（幂等）。

除上面两张业务表外，还有四张支撑表：

| 表 | 作用 |
| --- | --- |
| `counters` | 单行增量计数（记录 / 字数 / 实体 / 关系 / 耗时总和），写路径同步维护，启动时从 `records` 重算一次保证旧库一致；`/api/stats` 的总量不再对全表做 `SUM / AVG` |
| `records_fts` | FTS5 外部内容虚表（`tokenize='trigram'`，`content='records'`），由三个 trigger 同步增删改；启动时 `rebuild` 回填历史数据 |
| `entity_corrections` | 实体级校正痕迹，只记「原写法 → 新写法 / 类型」，不改写原始抽取快照 |

依赖归一化字段的索引（`idx_relations_head` / `idx_relations_confidence` / `idx_relations_record_conf`）支撑实体检索与低置信度筛选。运行时数据文件 `backend/data/app.db` 已移出 git 跟踪（`.gitignore` 覆盖 `*.db`、WAL/SHM），只存在于本机。

连接层开启 `journal_mode=WAL`（每个库只设一次）与 `busy_timeout=5000`，连接按线程复用，避免每个请求重开连接、重设 PRAGMA。SQLite 未编入 FTS5 或版本低于 3.34 时，全文检索自动回退 `LIKE`，功能不降级、只是失去索引加速。

---

## 八、效果示例

输入（内置示例《腾讯收购搜狗》）共 171 字、5 句，抽取结果 **18 个实体 / 9 条三元组**（耗时约 2 ms）：

| 头实体 | 关系 | 尾实体 | 置信度 | 触发词 |
| --- | --- | --- | --- | --- |
| 腾讯控股 | 子公司 | 搜狗 | 94% | 搜狗将成为腾讯控股的全资子公司 |
| 搜狗公司 | 成立于 | 2004 年 | 93% | 成立于 |
| 王小川 | 任职于 | 腾讯控股 | 93% | 出任 |
| 马化腾 | 任职于 | 腾讯控股 | 93% | CEO |
| 腾讯控股 | 投资 | 搜狗 | 92% | 投资 |
| 搜狗公司 | 总部位于 | 北京 | 81% | 总部位于 |
| 搜狗 | 签署协议 | 搜狐 | 80% | 签署（并列结构） |
| 腾讯控股 | 收购 | 搜狗公司 | 77% | 收购 |
| 王小川 | 创立 | 搜狗公司 | 71% | 创始人 |

其余三条示例分别得到：阿里收购饿了么 **15 实体 / 7 关系**、华为与比亚迪 **13 实体 / 6 关系**、特斯拉上海建厂 **13 实体 / 4 关系**。

---

## 九、评测结果

在 22 段人工标注新闻（80 条三元组 / 19 类关系全覆盖）上的当前表现：

| 指标 | 数值 |
| --- | --- |
| Precision | **0.974** |
| Recall | **0.938** |
| F1 | **0.955** |
| Macro-F1 | **0.972** |

系统在 22 篇上共输出 77 条三元组（TP 75 / FP 2），金标准 80 条中命中 75 条（漏抽 5 条）。误抽一条来自标注口径（小米搬迁后的新总部），一条来自「该公司隶属于 X，总部位于 Y」的主语继承偏差；漏抽集中在复合地名切散、机构名边界与跨句指代。逐段指标、分类型结果与完整错误清单见 [`backend/eval/REPORT.md`](backend/eval/REPORT.md)。

**为什么从 0.98 掉到 0.921 是进步**：早先的 10 段金标准与规则同源，分数虚高。2.7.0 扩到 32 段量出过拟合；2.9.0 把为甄别功能加的负例移出后，回到 22 段纯抽取口径。现在的数字只反映抽取能力，且错误分析直接点名了下一步该修哪里（实体边界，见 ADR 0008 的事后证据）；补齐控股与零主语分句后已提升到 0.955。

**消融证明机制不是装饰**：`python eval/ablation.py` 在不改生产代码的前提下逐项关掉手写机制重跑同一批金标准——指代消解 −0.040、主语链 −0.012、触发词容错 −0.012，三项全关 −0.066（0.955 → 0.889）。方向与预期一致，且 3 条 pytest 守着"关掉必须变差"与"patch 不泄漏"。

### 深度学习通道（3.14.0，可选，默认关闭）

`rules` 仍是默认主引擎；模型通道（`backend/models/ie/`，3.14.0 交付为 `hfl/rbt3` 微调，marker_v1 实体标记输入的关系分类 + BIO 实体识别，由 `training/train.py` 在 Kaggle GPU 上训练；3.13.0 的 12 层 RoBERTa v1 与 3.14.0 的 12 层 RoBERTa v6 作对照）只在设置 `IE_MODEL_ENABLED=1` 时参与，模型文件不存在或 `transformers` 未安装时自动跳过。模型只对规则零关系句做高置信兜底（`fallback`，默认阈值 `IE_MODEL_THRESHOLD=0.95`），并带语义有效性约束（疑问句不产出模型关系；`has_attr` 排除否定与「V 得 补语」）。3.14.0 的 v6 数据集（NER 90,577 句 / 关系 177,565 对）由 `training/gen_templates.py` 按 28 类关系的头尾类型约束合成 42,000 条关系句 + 3,500 条零关系负例补齐稀有类。`eval/hybrid_eval.py` 在**未进训练**的 gold 与 145 条通用矩阵上对比：

| 方案 | 通用矩阵 | 金标准 P | 金标准 R | 金标准 F1 | Macro-F1 | TP/FP/FN |
| --- | --- | --- | --- | --- | --- | --- |
| 纯规则（默认） | **145/145** | **0.974** | 0.938 | **0.955** | 0.972 | 75/2/5 |
| RoBERTa v1 fallback，阈值 0.95（3.13.0 交付） | 145/145 | 0.962 | **0.950** | 0.956 | **0.976** | 76/3/4 |
| RoBERTa v1 union，阈值 0.95 | 145/145 | 0.776 | 0.950 | 0.854 | 0.911 | 76/22/4 |
| RoBERTa v2 fallback，阈值 0.95（v5 硬负例） | 145/145 | 0.927 | 0.950 | 0.938 | 0.975 | 76/6/4 |
| RoBERTa v6 fallback，阈值 0.95（v6 数据） | 145/145 | 0.927 | 0.950 | 0.938 | 0.969 | 76/6/4 |
| **rbt3 v6 fallback，阈值 0.95（3.14.0 默认交付）** | **145/145** | 0.962 | **0.950** | **0.956** | 0.971 | **76/3/4** |
| rbt3 v6 union，阈值 0.95 | 145/145 | 0.784 | 0.950 | 0.859 | 0.874 | 76/21/4 |

结论：3.14.0 交付模型换成 **rbt3 v6**（3 层，模型目录 293MB）——通用矩阵 145/145、金标准 F1 0.956 追平 RoBERTa v1（同样补回 c24 任命关系，同时留下 1 条 c06「招商银行 —成立于→ 2023年」误报），而 dev 关系正类 F1 0.9482 / Macro-F1 0.9753（旧 0.9428）、NER F1 0.8915（旧 0.8472）明显更强、体积不到一半。12 层 RoBERTa v6 的 dev 更高（NER 0.9216 / 关系 Macro 0.9827，真实来源 NER 分项也比 rbt3 v6 高约 5 个点），但端到端在 gold 上多 3 条误报（c03 跨度变体、c05 泛称宾语「生物医药企业」、c29 代词片段「公」，F1 0.938；阈值提到 0.99 仍只有 0.944），未交付；`union` 两种模型都会引入大量共现误报（FP 19~22），不采用；阈值低于 0.9 时 rbt3 v6 会把 F08「小明每天早上跑步」判成 `action`，0.95 仍是安全边界。模型通道默认关闭，模型文件不随仓库分发，复现与错误分析见 [`docs/model-training.md`](docs/model-training.md)。

---

## 十、已知限制

1. **规则驱动，泛化有限。** 默认中文链路是词典 + 规则（可选微调模型通道 3.12.0 起存在、默认关闭；3.14.0 的 rbt3 v6 微调模型在阈值 0.95 下金标准 F1 0.956 略超规则 0.955、通用矩阵 145/145，但仍只做规则零关系句兜底），遇到词典与模板完全未覆盖的领域实体（如小众初创公司、生僻人名）会漏识别；不在 28 类关系内的语义若也构不成主谓宾则直接丢弃；能构成主谓宾的走 `action` 开放兜底。**3.16.0 起可选 AI 兜底、3.18.0 起默认自动**（`use_llm` / `IE_LLM_FALLBACK`；`use_llm=false` 或 `IE_LLM_FALLBACK=0` 关闭，无密钥自动跳过）只在这些零关系句上用 DeepSeek 按同一 schema 猜一组低置信结果（0.55–0.74、来源 `llm`、需人工核对），不改变规则链路的判定与评测口径。
2. **是轻量指代，不是完整共指消解。** 关系抽取主体仍在单句内；只处理「该工厂 / 双方 / 后者 / 前者」等有限模式与「并 / 且 / 也」主语链，不解析「他 / 其」的多层嵌套，也不支持跨段话题切换与跨句因果、时序关系。3.15.0 起对「A 和 B + 动词 … 他的 + 亲属称谓 + 动词 + 他」这类明确的人物代词歧义，会并列给出多个候选解读及启发式置信度（`result.alternatives`，先说到的候选 0.58 / 其余 0.42，**不是**校准概率），候选之外的句式仍按原规则处理。
3. **长文本上限 20000 字**（超出返回 413），上传文件上限 2MB（超出也返回 413）。
4. 长度超过 13 字的超长机构名可能被截断（后缀构词窗口限制）。
5. **单句内实体过多时**，窗口截断可能导致少数远距离关系漏抽。
6. **人工校正覆盖三元组与实体，但不回溯重抽**：关系可在表格里改、删、新增并写回历史，实体清单也能改边界 / 类型 / 归一写法、增删实体（改动留痕）；但证据句与字符偏移仍是自动抽取产物，不能手改，改完实体也不会自动重跑关系抽取。
7. **单机单用户设计**：SQLite 单文件、历史记录对所有访问者共享。对外部署可用 `APP_ALLOWED_ORIGINS`、`APP_API_TOKEN`、`APP_RATE_LIMIT_PER_MIN` 做来源收敛、写保护与限流，但不提供多用户账号与数据归属隔离；限流是单进程内存计数，多 worker 部署时额度会按进程数放大。
8. **规则的可配置范围**：3.0.0 起，关系定义（3.11.0 起 28 类）、触发词与句式模板统一由 `lexicon.py` 维护，改完重新构建生效；界面不再提供自定义词典 / 触发词编辑（那是已经下线的扩展层，见 ADR 0009）。中文全文检索用 trigram，≥3 字走索引、1–2 字走 `LIKE` 全表扫描，记录量极大时短词检索会变慢。
9. **PDF / DOCX 只取文字层**：扫描件、图片型 PDF 没有文字层就抽不出内容；解析全部由本地 `pymupdf` / `python-docx` 完成，不接 OCR、不联网、不调用云端模型。

---

## 十一、开发说明与性能基线

- 新增关系类型：在 `backend/app/nlp/lexicon.py` 的 `RELATION_RULES` 中追加 `RelationRule`（key/label/颜色/头尾类型/触发词/说明），如需句法模板再向 `SPECIAL_PATTERNS` 追加一条 `(模板, 关系key, 头序号, 尾序号)`。
- 新增实体词条：向对应 `*_GAZETTEER` 追加，启动时会自动注入 jieba 用户词典。
- **样式分层**：`styles.css` 是首页与工作台共用的基础层；Element Plus 的组件库 CSS 与皮肤覆盖放在 `element-setup.js` / `element-overrides.css`，只在 `/app` 动态加载。新增 `--el-*` 变量或组件级覆盖时请写进 `element-overrides.css`（选择器保留 `html` 前缀），否则首页会白下载组件样式、工作台会被默认蓝盖掉。
- 修改后建议执行 `python devtools/check.py` 做回归，再 `npm run build` 刷新前端产物。
- 提交前依次运行 `python -m ruff check app tests`、`python -m pytest`、`python eval/run_eval.py`；前端运行 `npm run lint && npm test && npm run build`。CI（`.github/workflows/ci.yml`）在 push 与 PR 上自动执行同样步骤，评测会断言 F1 不低于门槛。
- **版本号约定**：每个版本一条提交，message 以 `feat: 3.x.y ...` / `fix: 3.x.y ...` 开头并打同名 `v3.x.y` tag；同步更新 `backend/app/main.py` 的 `VERSION`、本文件 `/api/health` 两处版本说明与「交付基线」标题。语义化递增：修 bug 升补丁位，新增能力升次版本。
- 凡涉及抽取规则、词典或置信度的改动，务必再跑一次 `python eval/run_eval.py` 确认 F1 未回退；新增错误类型可先补进 `eval/gold.json`，让改动有可验证的收益。评测算法只有 `app/nlp/evaluation.py` 一份，CLI 与消融实验都调用它，不要在界面里另写一套 P/R/F1。
- 人工校正的留痕查询集中在 `store.py`；改安全策略看 `security.py` 与 `backend/.env.example`。
- 首页演示数据在 `frontend/src/data/landing-demo.json`，原理页例句在 `frontend/src/data/relation-examples.json`。改过抽取规则后要重新从 `pipeline.analyze()` 导出；首页不展示评测数字，评测集与指标只在 `backend/eval/` 与本文第九节维护。
- 视觉改动可用 `design-taste-frontend` 的 `lint.mjs`（源码静态检查）与 `inspect.mjs`（生产构建 1440 / 768 / 390 渲染检查）复核，当前结论见「首页：可交互的产品入口」。
- `npm run build` 会清空 `frontend/dist/`，截图辅助文件之类的临时内容不要留在 `dist/` 里。

### 交付基线（2026-12-26 实测，3.21.0）

| 项目 | 结论 |
| --- | --- |
| 模型通道 | `training/` 训练管线（DuIE 2.0 关系 + CLUENER2020/MSRA 实体 + DeepSeek 定向合成 28 key + 边界负例 + 句型模板 42,000 正例 / 3,500 零关系负例 → 90,577 句 NER / 177,565 对关系，评测泄漏 0）→ Kaggle GPU 微调 `hfl/rbt3`（marker_v1 标记输入）→ `models/ie/`（293MB）：dev NER F1 0.8915 / 关系正类 F1 0.9482 / Macro-F1 0.9753；`python eval/hybrid_eval.py`：纯规则 145/145 + F1 0.955，模型 fallback 阈值 0.95 时 **145/145 + P 0.962 / R 0.950 / F1 0.956 / Macro-F1 0.971**；12 层 RoBERTa v6 dev 更高但端到端金标准 F1 0.938（多 3 条误报）未交付；**默认关闭**（`IE_MODEL_ENABLED=1` 才启用），模型文件不进版本库 |
| 接口回归 | `python -m pytest -q` → **162 passed**（`frontend/dist` 存在时；不存在时 159 passed + 3 skipped——3 条 SPA 回落 / 构建产物完整性用例自动跳过；3.15.0 新增猜测质量与多候选解读回归 6 条；3.16.0 新增文言系词 / 喜好判断句 / 回填修复 5 条与 AI 兜底 10 条（含请求级开关、schema 校验、置信度 clamp、缓存与失败回退）、3.17.0 新增文艺 / 口语形容词属性回归 9 条（`test_attr_literary.py`）、3.18.0 改为默认开启并补默认自动调用与显式关闭用例（共 11 条）；3.0.0 删去 97 条只测已下线功能的用例，3.1.0 再删 2 条评测接口用例；保留输入/抽取/记录/校正/安全/双语全部核心链路，3.13.0 新增 marker_v1 标记格式/语义有效性 2 条与 jieba 高频 nr 过滤 2 条回归，3.14.0 新增口语语气词属性句正/反例 2 条回归，3.14.1 同一文件加地名实体 + 负例守卫断言 1 条，3.15.0 新增 `test_guess_and_alternatives.py` 6 条），每个用例把 `db.DB_PATH` 指向 `tmp_path` 并放宽限流额度，不碰真实库 |
| 静态检查 | `python -m ruff check app tests` → **All checks passed**；前端 `npm run lint` → **clean** |
| CI 门禁 | `.github/workflows/ci.yml`：backend 跑依赖锁校验 + ruff + pytest + `eval/run_eval.py --json`（断言 F1 门槛 0.85，当前 0.955）；frontend 跑 lockfile 校验 + `npm ci && npm run lint && npm test && npm run build` |
| 效果评测 | **22 篇 / 80 条三元组：P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972**（CLI）。3.0.0–3.3.1 只有边缘层与表达层变动，指标与 2.9.0 一致；3.4.0 补齐控股与零主语后提升；3.6.0 新增 3 类日常关系与回填后金标准 F1 保持 0.949 不回退；3.6.1 只修回填实体重叠去重，指标不变；3.7.0 新增亲属关系，指标仍为 0.949；3.8.0 开放谓词兜底补回 c13「西湖位于浙江省杭州市」1 条召回，P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972；3.9.0 分句级兜底与领属同位语改动后金标准 F1 保持 0.955 不回退；3.10.0 新增系词属性兜底仅作用于整句零关系句，金标准 F1 仍为 0.955；3.11.0 新增属性句 / 把被句 / 分句级覆盖修复后金标准 F1 仍为 0.955；3.12.0 仅接入默认关闭的可选模型通道，规则口径不变；3.13.0 更新模型通道与 jieba 高频 nr 过滤，纯规则仍为 **P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972**，启用模型 fallback（阈值 0.95）后为 **P 0.962 / R 0.950 / F1 0.956 / Macro-F1 0.976**；3.14.0 修口语语气词属性句并把模型通道换成 rbt3 v6，纯规则仍为 **P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972**，启用模型 fallback（阈值 0.95）后为 **P 0.962 / R 0.950 / F1 0.956 / Macro-F1 0.971** |
| 通用日常句式 | `python eval/general_eval.py` → **145/145 通过（100%）**：`general_cases.json` 独立于 gold.json，按 A 完整陈述句 51 / B 句式变体 20 / C 多分句长句 11 / D 不完整片段 16 / E 属性与判断句 30 / F 负例 17 分类（3.14.0 新增 14 条口语语气词属性句与疑问 / 否定负例），逐条核对期望实体与关系；负例要求真正 0 输出，不进 F1 口径 |
| 猜测与多候选 | `风掠过窗沿的时候，总带着一点松弛的暖意。` → 实体 `风 / 窗沿`（CONCEPT, source=guess, 0.55）+ 关系 `风 —掠过→ 窗沿`（open 0.55），旧版误猜的 `慢慢(PERSON)` / `脚下的路(LOC)` 不再出现；`小明和小王打架了，他的爸爸打了他` → `alternatives` 2 条（他→小明 58% 主结果 / 他→小王 42%），各含 `爸爸 —打→ X` 与 `X —亲属→ 爸爸`，`他的爸爸打了他`（无先行词）0 关系 0 候选；金标准与通用矩阵均不回退 |
| 文言系词与 AI 兜底 | `吃饭为我生平最喜爱之事` → `吃饭(CONCEPT)` / `我(PERSON)` + `我 —喜欢→ 吃饭`（fond, copula 0.62）；`吃饭是我最喜欢的事`、`他的爸爸是我最喜欢的人` 同类；`吃饭不是我生平最喜爱之事`、`我们为学校争光`、`创始人为汤晓鸥`、`交易总金额约为35亿美元` 均 0 关系；`小明最喜欢吃饭` / `我最喜欢吃饭` 实体只留 `小明` / `我` 且跨度对齐；散文 `偶尔停下来喘口气也没关系，不用一直紧绷…` 默认 0 实体 0 关系，`use_llm=true` 时 `你 —action(想要)→ 稳定 / 光亮`（来源 llm，0.6，需核对）；金标准 F1 0.955 / Macro 0.972、通用矩阵 145/145、pytest 152 passed、ruff clean |
| 零关系自动 AI | 散文 `偶尔停下来喘口气也没关系…你想要的稳定与光亮，都在慢慢赶来。` 不带任何开关 → 自动调用 DeepSeek，`你 —action(想要)→ 稳定 / 光亮`（来源 llm，0.6，低置信需核对）；`use_llm=false` 或 `IE_LLM_FALLBACK=0` → 0 实体 0 关系；规则已有关系句（`小明喜欢吃苹果`、`吃饭为我生平最喜爱之事`）不调用；金标准 F1 0.955 / 通用矩阵 145/145 / pytest 162 passed / ruff clean |
| 文艺属性句 | `夜色温柔。` → `夜色(CONCEPT) —属性→ 温柔`；`生活明朗，万物可爱。` → 2 条属性关系；`这朵花太美了。` / `天气越来越冷了。` / `风也温柔了起来。` / `这朵花美极了。` 均带「了 / 起来 / 极了」且跨度对齐；`心里暖暖的。` → 心里 —属性→ 暖暖（排除「的」）、`星星亮晶晶的。` → 星星(CONCEPT) —属性→ 亮晶晶；`他也很开心。` → 他 —属性→ 开心；`生日快乐` / `老师好` / `很漂亮` / `这朵花不漂亮` / `微风不燥` / `他的脸红了` / `小王跑得很快` / `生活像一杯温水…` 均 0 输出；金标准 F1 0.955、通用矩阵 145/145、pytest 161 passed、ruff clean |
| 介绍页动效与交互修复 | 点看板行展开：无消失、行高 72→210px 平滑过渡、`data-reveal` 保持 `in`，再点回到 72px；能力列表切换 `关系图谱 / 实体标注` 均可见且滑条跟随；FAQ 展开 / 收起高度 72↔136px 平滑；接口示例卡重跑后仍可见（HTTP 200 · 9 关系 · 11 ms）；`日子大多平淡，可细碎的专注本身就很有力量。` → `日子 —属性→ 平淡`、`专注 —属性→ 有力量`（第 2 句无主语，保持 0 关系）；金标准 F1 0.955 / 通用矩阵 145/145 / pytest 162 passed / 前端 18 tests / ruff clean |
| 消融实验 | `python eval/ablation.py` → 完整 F1 0.955；关掉指代消解 0.915（−0.040）、主语链 0.943（−0.012）、触发词容错 0.943（−0.012）、三项全关 **0.889（−0.066）**。3 条测试守住基线一致性、逐项贡献方向与 patch 复原 |
| 收敛边界 | `app.main.app` 的 `/api` 端点为 13 个路径 / 17 个操作：抽取与分步追踪、文件上传、记录（含人工校正）、统计、样例、schema、通用领域配置与健康检查；评测接口 3.1.0 移除。前端三个入口 `/`、`/app`、`/theory`，其余路径回落到 SPA 入口；`docs/decisions/` 7 篇 ADR（含下线与收敛决策） |
| 真浏览器验证 | Playwright 走查 **41 项断言全过**：三入口可达、输入框默认可见、1440 / 390 / 360 三档 0 横向溢出、0 JS 运行时错误、0 个 4xx/5xx 请求；**打开时第二屏 `top` 等于视口高度（一个像素都不露出）、首屏 3 个区块全部入场且错开 0/90/180ms**、首屏底部已无「往下看」按钮；滚动到底后首页 43/43、原理页 7/7 区块全部显现，无未触发的空白带；`prefers-reduced-motion` 下不启用显现动画且内容全可见；重拍 3.3.1 真截图（1440 / 390 首屏、示例屏、能力屏），逐张看过文字渲染、截断、留白与对齐 |
| 生产构建 | `npm run build` 通过、无体积警告；首页入口**不请求 Element Plus**，`/theory` 与 `/app` 各自独立 chunk，只在访问时下载；3.21.0 起 `three` 单独成块（592.9 kB / gzip 147.2 kB）、`orbitScene` 仅首页动态加载，首页 1440 / 820 / 390 三档 0 横向溢出 |
| 安全集 | CORS 默认白名单（本机 8000 / Vite 5173）、per-IP 滑动窗口限流（默认 120 次/分）、全局请求体上限 4 MB、上传扩展名 + magic bytes 双检、PDF ≤60 页 + 解析硬超时、DOCX 解压体积上限、结构化 JSON 访问日志 + `X-Request-ID` |
| 可解释性 | 每条关系带 `explanation`：策略与判定方式、命中词、模板骨架、类型约束、置信度构成公式与 4 步判定链；实时抽取与历史记录共用 `nlp/explanation.py` 一份口径，纯展示不改 P/R/F1 |
| 中英双引擎 | health 报 `engine=dual-engine`；英文实测 `Apple acquired Sogou Inc. / Sundar Pichai is the CEO of Google / Jack Ma founded Alibaba` 抽出收购 / 任职于 / 创立三条三元组，触发词 `acquired` / `is CEO of` / `founded` 指回英文原句，公司名正确纠正为组织机构、被动句方向不倒挂；中英 schema 逐字段对齐，英文只多 `language`/`engine` |
| 语言自动识别 | 中文新闻（含 CEO / Inc. 缩写）判 `zh`、纯英文句判 `en`、纯数字与空文本回退 `zh`，判别逐次一致；`/api/extract` 默认 auto 返回 `language_detection`，手动覆盖时为 null，未知语言 400 |
| 数据层 | WAL + 连接按线程复用；`counters` 增量统计；FTS5 trigram 中文子串检索（短词回退 LIKE）；`entity_corrections` 由 `_migrate()` 幂等补建，旧库启动即升级；`eval_runs` 表 3.1.0 随界面评测台一并删除；`backend/data/app.db` 已移出 git 跟踪 |
