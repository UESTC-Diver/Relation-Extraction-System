<template>
  <div class="theory">
    <a class="tp-skip" href="#tp-main">跳到正文</a>

    <header class="tp-nav">
      <a class="tp-brand" href="/" aria-label="文本关系抽取系统，返回首页">
        <span class="tp-brand-mark">抽</span>
        <span>文本关系抽取系统</span>
      </a>
      <nav class="tp-links" aria-label="页内导航">
        <a href="#pipeline">处理流程</a>
        <a href="#relations">关系类型</a>
        <a href="#engine">引擎取舍</a>
        <a href="/app" class="tp-try">进入工作台 →</a>
      </nav>
    </header>

    <main id="tp-main" class="tp-main">
      <section class="tp-hero">
        <p class="tp-kicker">原理说明 / HOW IT WORKS</p>
        <h1>一段新闻，怎么变成三元组</h1>
        <p class="tp-lede">
          系统不调用大模型，也不联网。中文走一条确定性的流水线：分句 → 实体识别 →
          触发词匹配 → 句式模板 → 输出三元组。每一步都能在结果里回指到原文。
        </p>
        <div class="tp-hero-strip">
          <span><b>6</b> 类实体</span>
          <span><b>19</b> 类关系</span>
          <span><b>22</b> 篇金标准</span>
          <span><b>F1 0.921</b> 实测</span>
        </div>
      </section>

      <!-- ==================== 流程图：每一步都写清输入与输出 ==================== -->
      <section id="pipeline" class="tp-section">
        <div class="tp-sec-head">
          <span class="tp-sec-no">01</span>
          <h2>五步流水线</h2>
          <p>同一份纯文本，逐层收敛成带出处的结构化关系。</p>
        </div>

        <div class="tp-flow" role="img" aria-label="处理流程图：分句、实体识别、触发词匹配、句式模板、三元组输出">
          <svg viewBox="0 0 1040 300" class="tp-flow-svg" preserveAspectRatio="xMidYMid meet">
            <defs>
              <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M0 0 L10 5 L0 10 z" fill="#8b8577" />
              </marker>
            </defs>

            <!-- 五个节点：纸面卡片 + 墨色标题 + 朱色输出 -->
            <g v-for="(step, i) in steps" :key="step.n" :transform="`translate(${i * 208}, 0)`">
              <rect x="4" y="52" width="192" height="150" rx="4" fill="#fffdf6" stroke="#ddd5c2" />
              <rect x="4" y="52" width="192" height="4" rx="2" fill="#a8322a" />
              <text x="20" y="86" font-size="12" fill="#8b8577" font-family="monospace">STEP {{ step.n }}</text>
              <text x="20" y="112" font-size="19" font-weight="700" fill="#1e1c18">{{ step.title }}</text>
              <text x="20" y="140" font-size="12" fill="#615d52">{{ step.line1 }}</text>
              <text x="20" y="158" font-size="12" fill="#615d52">{{ step.line2 }}</text>
              <text x="20" y="186" font-size="11.5" fill="#a8322a">{{ step.out }}</text>
            </g>

            <!-- 箭头 -->
            <line v-for="i in 4" :key="'a' + i" :x1="i * 208 - 4" y1="127" :x2="i * 208 + 2" y2="127"
                  stroke="#8b8577" stroke-width="1.4" marker-end="url(#arrow)" />

            <!-- 下方：贯穿五步的原文基线 -->
            <path d="M4 246 H1032" stroke="#ddd5c2" stroke-width="1" stroke-dasharray="3 5" />
            <text x="4" y="272" font-size="12" fill="#615d52">原文偏移贯穿全程：每个实体、每条关系都记录句子序号与证据句，不做字符串模糊回找</text>
          </svg>
        </div>

        <div class="tp-example">
          <div class="tp-example-head">
            <span class="tp-tag">真实输入</span>
            <code>{{ demoText }}</code>
          </div>
          <div class="tp-example-out">
            <span class="tp-tag tp-tag-red">输出结果</span>
            <code v-for="t in demoTriples" :key="t.triple">&lt;{{ t.triple }}&gt;</code>
          </div>
        </div>
      </section>

      <!-- ==================== 关系类型：真实金标准例句 ==================== -->
      <section id="relations" class="tp-section">
        <div class="tp-sec-head">
          <span class="tp-sec-no">02</span>
          <h2>19 类关系，每类一个原文例句</h2>
          <p>下表例句全部取自内置金标准集的实际抽取结果，不是为说明另造的句子。</p>
        </div>

        <div class="tp-rel-table-wrap">
          <table class="tp-rel-table">
            <thead>
              <tr><th>关系</th><th>抽出的三元组</th><th>原文证据</th><th>命中片段</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in relationRows" :key="row.key">
                <td>
                  <span class="tp-rel-label">{{ row.label }}</span>
                  <span class="tp-rel-key">{{ row.key }}</span>
                </td>
                <td class="tp-triple">{{ row.triple }}</td>
                <td class="tp-evidence">{{ row.evidence }}</td>
                <td class="tp-trigger">{{ row.trigger || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="tp-note">
          注：<b>control（控股）</b>在 19 类规则中有定义，但当前 22 篇金标准尚未覆盖正向样例——
          评测中该类为 0/3，是已知的下一版改进方向，此处不编造例句。
        </p>
      </section>

      <!-- ==================== 引擎取舍 ==================== -->
      <section id="engine" class="tp-section">
        <div class="tp-sec-head">
          <span class="tp-sec-no">03</span>
          <h2>引擎取舍</h2>
          <p>中文主线自研规则，英文作为扩展能力，两者输出同一套 schema。</p>
        </div>
        <div class="tp-engine-grid">
          <article class="tp-engine-card tp-engine-main">
            <span class="tp-engine-badge">主线</span>
            <h3>中文 · 词典 + 规则</h3>
            <p>
              jieba 分词提供词性，机构/地名后缀与人物上下文词典补实体边界，触发词加句式模板定关系。
              优点是确定、可解释、零模型依赖；代价是需要维护词典与模板，长尾句式覆盖有限。
            </p>
            <ul>
              <li>轻量指代消解：该工厂 / 双方 / 后者回指真实实体</li>
              <li>主语链继承：并列分句沿用上一句主语</li>
              <li>机构名归一：剥离「有限公司 / 集团」等后缀合并节点</li>
            </ul>
          </article>
          <article class="tp-engine-card">
            <span class="tp-engine-badge tp-engine-badge-alt">扩展</span>
            <h3>英文 · spaCy</h3>
            <p>
              用 <code>en_core_web_sm</code> 做 NER，以依存句法的动词为锚点找主谓宾，
              再映射到与中文相同的 19 类关系。界面可选「自动识别」，按 CJK 占比分流。
            </p>
            <ul>
              <li>成熟工具，省去英文词典与词形变化维护</li>
              <li>输出字段与中文逐项对齐，前端与评测层零改动</li>
              <li>模型缺失时返回 503，中文链路不受影响</li>
            </ul>
          </article>
        </div>
      </section>

      <section class="tp-closing">
        <h2>想看它实际跑一遍？</h2>
        <p>工作台支持粘贴文本或上传 .txt 文件，结果可导出为 CSV / JSON / Markdown / GraphML / Cypher。</p>
        <a href="/app" class="tp-cta">进入工作台 →</a>
      </section>
    </main>

    <footer class="tp-footer">
      <a href="/">← 返回首页</a>
      <span>文本关系抽取系统 · 全程本机处理</span>
    </footer>
  </div>
</template>

<script setup>
import examples from '../data/relation-examples.json'

const demoText = '9月5日，腾讯控股宣布以每股58美元的价格收购搜狗公司全部流通股，交易总金额约为35亿美元。'
const demoTriples = [
  { triple: '腾讯控股, 收购, 搜狗公司' },
  { triple: '腾讯控股, 收购, 搜狗公司（证据：第 1 句）' },
]

const steps = [
  { n: '1', title: '分句', line1: '按中文标点切句', line2: '记录起止偏移', out: '→ 句子数组 + 偏移' },
  { n: '2', title: '实体识别', line1: 'jieba 词性 + 词典', line2: '后缀、上下文、职位', out: '→ 6 类带位置实体' },
  { n: '3', title: '触发词', line1: '扫描收购/任命等', line2: '容错与自定义说法', out: '→ 候选关系类型' },
  { n: '4', title: '句式模板', line1: '类型约束配对', line2: '指代消解、主语链', out: '→ 置信度 + 证据句' },
  { n: '5', title: '三元组', line1: '归一实体名', line2: '去重、排序、解释', out: '→ 〈头, 关系, 尾〉' },
]

// 从金标准真实结果生成；control 在金标准中缺正向样例，显式标注而不编造
const order = [
  ['acquire', '收购'], ['invest', '投资'], ['control', '控股'], ['subsidiary', '子公司'],
  ['employ', '任职于'], ['appoint', '任命'], ['headquarter', '总部位于'], ['locate', '位于'],
  ['found', '创立'], ['founded_at', '成立于'], ['graduate', '毕业于'], ['born', '出生于'],
  ['cooperate', '合作'], ['compete', '竞争'], ['supply', '供应'], ['sign', '签署协议'],
  ['sue', '诉讼'], ['launch', '发布'], ['belong', '隶属于'],
]
const relationRows = order.map(([key, label]) => {
  const e = examples[key]
  return e
    ? { key, label, triple: `${e.head} — ${label} — ${e.tail}`, evidence: e.evidence, trigger: e.trigger }
    : { key, label, triple: '（金标准暂无正向样例）', evidence: '—', trigger: '—' }
})
</script>

<style scoped>
.tp-skip {
  position: absolute; left: -9999px;
}
.tp-skip:focus { left: 12px; top: 12px; z-index: 10; padding: 8px 12px; background: var(--brand-ink); color: var(--brand-paper); }

.theory { min-height: 100vh; background: var(--bg); color: var(--ink); font-family: var(--font-sans, inherit); }

.tp-nav {
  max-width: 1120px; margin: 0 auto; padding: 20px 24px;
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  border-bottom: 1px solid var(--line);
}
.tp-brand { display: flex; align-items: center; gap: 10px; color: var(--ink); text-decoration: none; font-size: var(--brand-scale-2); font-weight: 700; }
.tp-brand-mark { display: grid; place-items: center; width: 28px; height: 28px; background: var(--brand-red); color: #fff; font-size: 14px; border-radius: 2px; }
.tp-links { display: flex; align-items: center; gap: 22px; font-size: var(--brand-scale-1); }
.tp-links a { color: var(--muted); text-decoration: none; }
.tp-links a:hover { color: var(--accent); }
.tp-try { color: var(--accent) !important; font-weight: 600; }

.tp-main { max-width: 1120px; margin: 0 auto; padding: 0 24px 80px; }
.tp-hero { padding: 72px 0 56px; border-bottom: 1px solid var(--line-strong); }
.tp-kicker { margin: 0 0 16px; font-family: monospace; font-size: 12px; letter-spacing: .12em; color: var(--accent); }
.tp-hero h1 { margin: 0 0 20px; font-size: var(--brand-scale-5); line-height: 1.12; letter-spacing: -.02em; }
.tp-lede { max-width: 720px; margin: 0; font-size: var(--brand-scale-2); line-height: 1.9; color: var(--ink-2); }
.tp-hero-strip { display: flex; flex-wrap: wrap; gap: 28px; margin-top: 36px; }
.tp-hero-strip span { font-size: var(--brand-scale-1); color: var(--muted); }
.tp-hero-strip b { display: block; font-size: var(--brand-scale-4); color: var(--ink); line-height: 1.2; }

.tp-section { padding: 64px 0; border-bottom: 1px solid var(--line); scroll-margin-top: 24px; }
.tp-sec-head { margin-bottom: 32px; }
.tp-sec-no { font-family: monospace; font-size: 12px; color: var(--accent); letter-spacing: .1em; }
.tp-sec-head h2 { margin: 8px 0 10px; font-size: var(--brand-scale-4); }
.tp-sec-head p { margin: 0; color: var(--muted); font-size: var(--brand-scale-1); }

.tp-flow { border: 1px solid var(--line); background: var(--tone-1); padding: 12px; overflow-x: auto; }
.tp-flow-svg { display: block; width: 100%; min-width: 900px; height: auto; }

.tp-example { margin-top: 24px; background: var(--surface); border-left: 3px solid var(--accent); padding: 20px 24px; }
.tp-example-head, .tp-example-out { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 10px 16px; }
.tp-example-out { margin-top: 14px; }
.tp-tag { flex: none; padding: 2px 8px; font-size: 11px; background: var(--tone-3); color: var(--muted); border-radius: 2px; }
.tp-tag-red { background: var(--red-soft); color: var(--accent); }
.tp-example code { font-size: 13px; line-height: 1.7; color: var(--ink-2); }

.tp-rel-table-wrap { overflow-x: auto; border: 1px solid var(--line); background: var(--surface); }
.tp-rel-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tp-rel-table th { text-align: left; padding: 12px 14px; background: var(--tone-2); color: var(--muted); font-weight: 600; border-bottom: 1px solid var(--line); white-space: nowrap; }
.tp-rel-table td { padding: 12px 14px; border-bottom: 1px solid var(--line); vertical-align: top; line-height: 1.6; }
.tp-rel-table tr:last-child td { border-bottom: none; }
.tp-rel-label { font-weight: 700; color: var(--ink); }
.tp-rel-key { display: block; font-family: monospace; font-size: 10px; color: var(--faint); }
.tp-triple { white-space: nowrap; color: var(--accent); }
.tp-evidence { min-width: 300px; color: var(--ink-2); }
.tp-trigger { color: var(--muted); }
.tp-note { margin: 16px 0 0; font-size: 12.5px; line-height: 1.8; color: var(--muted); }
.tp-note b { color: var(--accent); }

.tp-engine-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.tp-engine-card { position: relative; padding: 28px; background: var(--surface); border: 1px solid var(--line); }
.tp-engine-main { border-top: 3px solid var(--accent); }
.tp-engine-badge { position: absolute; top: -1px; right: 20px; padding: 3px 10px; background: var(--accent); color: #fff; font-size: 11px; }
.tp-engine-badge-alt { background: var(--tone-4); color: var(--ink-2); }
.tp-engine-card h3 { margin: 0 0 14px; font-size: var(--brand-scale-3); }
.tp-engine-card p { margin: 0 0 16px; font-size: 13px; line-height: 1.9; color: var(--ink-2); }
.tp-engine-card code { font-family: monospace; font-size: 12px; background: var(--tone-2); padding: 1px 4px; }
.tp-engine-card ul { margin: 0; padding-left: 18px; font-size: 12.5px; line-height: 2; color: var(--muted); }

.tp-closing { padding: 72px 0; text-align: center; }
.tp-closing h2 { margin: 0 0 12px; font-size: var(--brand-scale-4); }
.tp-closing p { margin: 0 0 28px; color: var(--muted); }
.tp-cta { display: inline-block; padding: 12px 28px; background: var(--brand-red); color: #fff; text-decoration: none; font-weight: 600; }
.tp-cta:hover { background: var(--brand-hover); }

.tp-footer { max-width: 1120px; margin: 0 auto; padding: 24px; display: flex; justify-content: space-between; border-top: 1px solid var(--line); font-size: 12px; color: var(--muted); }
.tp-footer a { color: var(--muted); text-decoration: none; }

@media (max-width: 720px) {
  .tp-hero h1 { font-size: 36px; }
  .tp-nav { flex-direction: column; align-items: flex-start; }
  .tp-links { flex-wrap: wrap; gap: 14px; }
  .tp-engine-grid { grid-template-columns: 1fr; }
  .tp-footer { flex-direction: column; gap: 10px; }
}
</style>
