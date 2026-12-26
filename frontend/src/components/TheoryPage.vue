<template>
  <div class="theory">
    <a class="tp-skip" href="#tp-main">跳到正文</a>

    <header class="tp-nav-wrap">
      <nav class="tp-nav" aria-label="页面导航">
        <a class="tp-brand" href="/" aria-label="文本关系抽取系统，返回首页">
          <BrandMark class="tp-brand-mark" />
          <span class="tp-brand-text">
            <strong>文本关系抽取系统</strong>
            <small>电子科技大学 · UESTC</small>
          </span>
        </a>
        <nav class="tp-links" aria-label="页内导航">
          <a href="#pipeline">处理流程</a>
          <a href="#relations">关系类型</a>
          <a href="#engine">引擎取舍</a>
          <a href="/app" class="tp-try">进入工作台 <ArrowNib dir="right" :size="15" /></a>
        </nav>
      </nav>
    </header>

    <main id="tp-main" class="tp-main">
      <section class="tp-hero reveal">
        <p class="tp-eyebrow"><i aria-hidden="true"></i>原理 · 从句子到星图</p>
        <h1>一段文字，<br /><em>怎样被读成一张星图</em></h1>
        <p class="tp-lede">
          不联网，也不喊大模型。中文走一条手写的路：分句，认名字，找动词与句式，配对成关系。
          每一步都在原文里留下坐标，所以每一条结果，都能牵回它出生的那一句。
        </p>
        <div class="tp-hero-tags" aria-label="流程概览">
          <span>分句</span><span>认实体</span><span>找触发词</span><span>套句式</span><span>落三元组</span>
        </div>
      </section>

      <!-- ==================== 流程图：每一步都写清输入与输出 ==================== -->
      <section id="pipeline" class="tp-section reveal">
        <div class="tp-sec-head">
          <h2>五步，把夜色收成星座</h2>
          <p>同一份纯文本，逐层收敛成带出处的结构化关系。</p>
        </div>

        <div class="tp-flow" role="img" aria-label="处理流程图：分句、实体识别、触发词匹配、句式模板、三元组输出">
          <svg viewBox="0 0 1040 300" class="tp-flow-svg" preserveAspectRatio="xMidYMid meet">
            <defs>
              <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M0 0 L10 5 L0 10 z" fill="#5d7db0" />
              </marker>
              <linearGradient id="tp-warm" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stop-color="#ff7a45" />
                <stop offset="100%" stop-color="#f3bf5c" />
              </linearGradient>
              <linearGradient id="tp-card" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#0e2852" />
                <stop offset="100%" stop-color="#081a3a" />
              </linearGradient>
            </defs>

            <g v-for="(step, i) in steps" :key="step.n" :transform="`translate(${i * 208}, 0)`">
              <rect x="4" y="52" width="192" height="150" rx="12" fill="url(#tp-card)" stroke="rgba(148,180,255,0.22)" />
              <rect x="4" y="52" width="192" height="3" rx="1.5" fill="url(#tp-warm)" />
              <text x="20" y="84" font-size="11" fill="#6f88b3" font-family="ui-monospace, monospace">0{{ step.n }}</text>
              <text x="20" y="114" font-size="19" font-weight="500" fill="#eef4ff">{{ step.title }}</text>
              <text x="20" y="140" font-size="12" fill="#9db1d3">{{ step.line1 }}</text>
              <text x="20" y="158" font-size="12" fill="#9db1d3">{{ step.line2 }}</text>
              <text x="20" y="186" font-size="11.5" fill="#f3bf5c">{{ step.out }}</text>
            </g>

            <line v-for="i in 4" :key="'a' + i" :x1="i * 208 - 4" y1="127" :x2="i * 208 + 2" y2="127"
                  stroke="#5d7db0" stroke-width="1.4" marker-end="url(#arrow)" />

            <path d="M4 246 H1032" stroke="rgba(148,180,255,0.24)" stroke-width="1" stroke-dasharray="3 6" />
            <text x="4" y="272" font-size="12" fill="#8ea3c6">每个实体、每条关系都记下句子序号与证据句 —— 不做字符串模糊回找，坐标贯穿全程</text>
          </svg>
        </div>

        <div class="tp-example">
          <div class="tp-example-head">
            <span class="tp-tag">真实输入</span>
            <code>{{ demoText }}</code>
          </div>
          <div class="tp-example-out">
            <span class="tp-tag tp-tag-red">输出结果</span>
            <code v-for="t in demoTriples" :key="t">&lt;{{ t }}&gt;</code>
          </div>
        </div>
      </section>

      <!-- ==================== 关系类型：真实金标准例句 ==================== -->
      <section id="relations" class="tp-section reveal">
        <div class="tp-sec-head">
          <h2>金标准里的 19 类关系</h2>
          <p>系统一共认得 28 类关系；金标准集覆盖其中 19 类商业关系。下表每一句都从金标准真实抽取而来，不是为讲解另造的句子。</p>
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
          注：<b>control（控股）</b>在规则里有定义，但当前 22 篇金标准尚未覆盖它的正向样例——评测中该类是 0/3。
          这是留给下一版的空白，此处不编造例句。
        </p>
      </section>

      <!-- ==================== 引擎取舍 ==================== -->
      <section id="engine" class="tp-section reveal">
        <div class="tp-sec-head">
          <h2>两条引擎，一种写法</h2>
          <p>中文主线自己写规则，英文借 spaCy 的力；两边最后落到同一个 schema。</p>
        </div>
        <div class="tp-engine-grid">
          <article class="tp-engine-card tp-engine-main reveal">
            <span class="tp-engine-badge">主线</span>
            <h3>中文 · 词典与规则</h3>
            <p>
              jieba 分词给出词性，机构与地名后缀、人物上下文词典补足实体边界，触发词搭配句式模板定下关系。
              它确定、可解释、不依赖任何模型；代价是词典和模板要一直养，长尾句式难免漏掉。
            </p>
            <ul>
              <li>轻量指代消解：该工厂 / 双方 / 后者，回到真实实体</li>
              <li>主语链继承：并列分句沿用上一句的主语</li>
              <li>机构名归一：剥掉「有限公司 / 集团」等后缀再合并节点</li>
            </ul>
          </article>
          <article class="tp-engine-card reveal" style="--d: 60ms">
            <span class="tp-engine-badge tp-engine-badge-alt">扩展</span>
            <h3>英文 · spaCy</h3>
            <p>
              用 <code>en_core_web_sm</code> 做 NER，以依存句法里的动词为锚找主谓宾，再映射到与中文相同的 28 类关系。
              界面可选「自动识别」，按 CJK 占比分流。
            </p>
            <ul>
              <li>成熟工具，省去英文词典与词形变化的维护</li>
              <li>输出字段与中文逐项对齐，前端和评测层零改动</li>
              <li>模型缺失时返回 503，中文链路照常走</li>
            </ul>
          </article>
        </div>
      </section>

      <section class="tp-closing reveal">
        <p class="tp-eyebrow"><i aria-hidden="true"></i>下一步</p>
        <h2>道理讲完了，<br />不如亲手贴一段。</h2>
        <p>工作台支持粘贴文本或上传 .txt / .pdf / .docx，结果可以带走 CSV / JSON / Markdown / GraphML / Cypher。</p>
        <a href="/app" class="tp-cta">进入工作台 <ArrowNib dir="right" :size="17" /></a>
      </section>
    </main>

    <footer class="tp-footer">
      <div class="tp-footer-brand">
        <img src="/uestc-logo.png" alt="" width="36" height="36" loading="lazy" />
        <span>电子科技大学 · 求实求真 · 大气大为</span>
      </div>
      <div class="tp-footer-links">
        <a href="/"><ArrowNib dir="left" :size="14" /> 返回首页</a>
        <span>全程本机处理 · 1956 · 成都</span>
      </div>
    </footer>
  </div>
</template>

<script setup>
import BrandMark from './BrandMark.vue'
import { useReveal } from '../composables/useReveal'
import ArrowNib from './ArrowNib.vue'
import examples from '../data/relation-examples.json'

useReveal('.theory')

const demoText = '9月5日，腾讯控股宣布以每股58美元的价格收购搜狗公司全部流通股，交易总金额约为35亿美元。'
const demoTriples = [
  '腾讯控股, 收购, 搜狗公司',
  '腾讯控股, 收购, 搜狗公司（证据：第 1 句）',
]

const steps = [
  { n: '1', title: '分句', line1: '按中文标点切句', line2: '记下起止偏移', out: '→ 句子数组 + 偏移' },
  { n: '2', title: '实体识别', line1: 'jieba 词性 + 词典', line2: '后缀、上下文、职位', out: '→ 8 类带位置实体' },
  { n: '3', title: '触发词', line1: '扫收购 / 任命等说法', line2: '容错与自定义表达', out: '→ 候选关系类型' },
  { n: '4', title: '句式模板', line1: '按类型约束配对', line2: '指代消解、主语链', out: '→ 置信度 + 证据句' },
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
.tp-skip { position: absolute; left: -9999px; }
.tp-skip:focus { left: 12px; top: 12px; z-index: 10; padding: 8px 14px; border-radius: 999px; background: linear-gradient(120deg, #ff7a45, #f3bf5c); color: #1a0c06; font-weight: 600; }

.theory {
  min-height: 100vh;
  color: var(--ink);
  font-family: var(--font-sans);
  position: relative;
}

/* ---------- 顶栏 ---------- */
.tp-nav-wrap {
  position: sticky;
  top: 0;
  z-index: 20;
  background: linear-gradient(180deg, rgba(4, 16, 38, 0.94) 0%, rgba(4, 16, 38, 0.68) 100%);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--line);
}
.tp-nav-wrap::after {
  content: '';
  position: absolute;
  left: 0; right: 0; bottom: -1px;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(74, 134, 255, 0.5) 20%, rgba(255, 106, 61, 0.8) 50%, rgba(243, 191, 92, 0.65) 68%, transparent);
}
.tp-nav {
  max-width: 1120px;
  margin: 0 auto;
  padding: 16px 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.tp-brand { display: flex; align-items: center; gap: 11px; color: var(--ink); text-decoration: none; }
.tp-brand-mark { width: 30px; height: 30px; color: var(--ink); filter: drop-shadow(0 0 8px rgba(255, 106, 61, 0.45)); }
.tp-brand-text { display: flex; flex-direction: column; line-height: 1.2; }
.tp-brand-text strong { font-family: var(--font-serif); font-size: 16px; font-weight: 600; letter-spacing: 0.06em; }
.tp-brand-text small { font-size: 10.5px; letter-spacing: 0.1em; color: var(--muted); }
.tp-links { display: flex; align-items: center; gap: 24px; font-size: 13.5px; }
.tp-links a { color: var(--ink-2); text-decoration: none; transition: color var(--dur-color) var(--ease); }
.tp-links a:hover { color: #f3bf5c; }
.tp-try {
  color: #1a0c06 !important;
  font-weight: 600;
  padding: 8px 18px;
  border-radius: 999px;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  box-shadow: 0 10px 26px -12px rgba(255, 106, 61, 0.8);
  transition: transform var(--dur-color) var(--ease), box-shadow var(--dur-color) var(--ease) !important;
}
.tp-try:hover { transform: translateY(-1px); box-shadow: 0 14px 30px -12px rgba(255, 130, 89, 0.9); }
.tp-try:active { transform: translateY(1px) scale(0.955); filter: brightness(0.94); transition-duration: 0.09s; }

/* ---------- 主体 ---------- */
.tp-main { max-width: 1120px; margin: 0 auto; padding: 0 24px 72px; }
.tp-hero { padding: 92px 0 64px; border-bottom: 1px solid var(--line); }
.tp-eyebrow {
  display: inline-flex; align-items: center; gap: 9px;
  margin: 0 0 20px;
  font-size: 12px; letter-spacing: 0.16em; color: #f3bf5c;
}
.tp-eyebrow i {
  width: 6px; height: 6px; border-radius: 50%;
  background: #f3bf5c;
  box-shadow: 0 0 12px rgba(243, 191, 92, 0.9);
  font-style: normal;
}
.tp-hero h1 {
  margin: 0 0 22px;
  font-family: var(--font-serif);
  font-size: clamp(34px, 5.2vw, 54px);
  line-height: 1.22;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: #f4f8ff;
}
.tp-hero h1 em {
  font-style: normal;
  background: linear-gradient(110deg, #9fc0ff 0%, #f3bf5c 52%, #ff8a63 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.tp-lede { max-width: 720px; margin: 0; font-size: 16px; line-height: 1.95; color: var(--ink-2); }
.tp-hero-tags { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 26px; }
.tp-hero-tags span {
  padding: 5px 14px;
  font-size: 12px;
  letter-spacing: 0.04em;
  color: var(--ink-2);
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(148, 180, 255, 0.06);
}

.tp-section { padding: 68px 0; border-bottom: 1px solid var(--line); scroll-margin-top: 74px; }
.tp-sec-head { margin-bottom: 28px; }
.tp-sec-head h2 { margin: 0 0 10px; font-size: clamp(26px, 3.2vw, 32px); font-family: var(--font-serif); font-weight: 600; letter-spacing: 0.02em; color: #f2f7ff; }
.tp-sec-head p { margin: 0; max-width: 720px; color: var(--muted); font-size: 13.5px; line-height: 1.85; }

.tp-flow {
  padding: 14px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(13, 36, 74, 0.7) 0%, rgba(6, 20, 44, 0.86) 100%);
  box-shadow: inset 0 1px 0 rgba(190, 214, 255, 0.08), 0 24px 60px -36px rgba(0, 4, 16, 0.9);
  overflow-x: auto;
}
.tp-flow-svg { display: block; width: 100%; min-width: 900px; height: auto; }

.tp-example {
  position: relative;
  margin-top: 22px;
  padding: 20px 24px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: rgba(9, 28, 58, 0.62);
  overflow: hidden;
}
.tp-example::before {
  content: '';
  position: absolute; left: 0; top: 0; bottom: 0; width: 3px;
  background: linear-gradient(180deg, #ff7a45, #f3bf5c);
}
.tp-example-head, .tp-example-out { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 10px 16px; }
.tp-example-out { margin-top: 14px; }
.tp-tag { flex: none; padding: 2px 10px; font-size: 11px; border-radius: 999px; background: rgba(148, 180, 255, 0.12); color: var(--muted); }
.tp-tag-red { background: rgba(255, 106, 61, 0.16); color: #ffb095; }
.tp-example code { font-size: 13px; line-height: 1.75; color: var(--ink-2); font-family: var(--font-mono, ui-monospace); }

.tp-rel-table-wrap {
  overflow-x: auto;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: linear-gradient(180deg, rgba(12, 34, 70, 0.78) 0%, rgba(7, 22, 48, 0.9) 100%);
  box-shadow: inset 0 1px 0 rgba(190, 214, 255, 0.07), 0 24px 60px -36px rgba(0, 4, 16, 0.9);
}
.tp-rel-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tp-rel-table th {
  text-align: left; padding: 13px 16px;
  background: rgba(148, 180, 255, 0.06);
  color: var(--muted); font-weight: 600; letter-spacing: 0.04em;
  border-bottom: 1px solid var(--line); white-space: nowrap;
}
.tp-rel-table td { padding: 12px 16px; border-bottom: 1px solid rgba(148, 180, 255, 0.08); vertical-align: top; line-height: 1.65; }
.tp-rel-table tr:last-child td { border-bottom: none; }
.tp-rel-table tbody tr { transition: background var(--dur-color) var(--ease); }
.tp-rel-table tbody tr:hover { background: rgba(148, 180, 255, 0.05); }
.tp-rel-label { font-weight: 500; color: var(--ink); }
.tp-rel-key { display: block; font-size: 11.5px; color: var(--muted); font-family: var(--font-mono, ui-monospace); }
.tp-triple { white-space: nowrap; color: #ffb095; }
.tp-evidence { min-width: 300px; color: var(--ink-2); }
.tp-trigger { color: var(--muted); }
.tp-note { margin: 16px 2px 0; font-size: 12.5px; line-height: 1.85; color: var(--muted); }
.tp-note b { color: #f3bf5c; font-weight: 600; }

.tp-engine-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.tp-engine-card {
  position: relative;
  padding: 30px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(13, 36, 74, 0.7) 0%, rgba(7, 22, 48, 0.9) 100%);
  box-shadow: inset 0 1px 0 rgba(190, 214, 255, 0.07), 0 26px 60px -38px rgba(0, 4, 16, 0.95);
  transition: transform 0.35s cubic-bezier(0.22, 1, 0.36, 1), border-color var(--dur-color) var(--ease), box-shadow var(--dur-color) var(--ease);
}
.tp-engine-card:hover {
  transform: translateY(-3px);
  border-color: rgba(243, 191, 92, 0.36);
  box-shadow: 0 30px 70px -34px rgba(0, 4, 16, 0.95), 0 0 34px -14px rgba(243, 191, 92, 0.45);
}
.tp-engine-main { border-top: 1px solid rgba(255, 106, 61, 0.45); }
.tp-engine-main::before {
  content: '';
  position: absolute; left: 30px; right: 30px; top: -1px; height: 2px;
  background: linear-gradient(90deg, #ff7a45, #f3bf5c 60%, transparent);
}
.tp-engine-badge {
  position: absolute; top: 18px; right: 20px;
  padding: 3px 12px; border-radius: 999px;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  color: #1a0c06; font-size: 11px; font-weight: 600;
}
.tp-engine-badge-alt { background: rgba(148, 180, 255, 0.16); color: var(--ink-2); font-weight: 500; }
.tp-engine-card h3 { margin: 0 0 14px; font-size: 20px; font-family: var(--font-serif); font-weight: 600; letter-spacing: 0.03em; color: #f2f7ff; }
.tp-engine-card p { margin: 0 0 16px; font-size: 13.5px; line-height: 1.95; color: var(--ink-2); }
.tp-engine-card code { font-family: var(--font-mono, ui-monospace); font-size: 12px; background: rgba(148, 180, 255, 0.12); padding: 1px 6px; border-radius: 5px; color: #ffd9a8; }
.tp-engine-card ul { margin: 0; padding-left: 18px; font-size: 12.5px; line-height: 2.05; color: var(--muted); }
.tp-engine-card li::marker { color: #f3bf5c; }

.tp-closing { padding: 90px 0 40px; text-align: center; }
.tp-closing .tp-eyebrow { margin-bottom: 16px; }
.tp-closing h2 { margin: 0 0 14px; font-size: clamp(28px, 3.8vw, 38px); line-height: 1.3; font-family: var(--font-serif); font-weight: 600; letter-spacing: 0.02em; color: #f4f8ff; }
.tp-closing p { margin: 0 auto 30px; max-width: 560px; color: var(--muted); font-size: 14px; line-height: 1.85; }
.tp-cta {
  display: inline-flex; align-items: center; gap: 8px;
  padding: 14px 34px;
  border-radius: 999px;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  color: #1a0c06;
  font-weight: 600;
  font-size: 15px;
  text-decoration: none;
  box-shadow: 0 18px 44px -18px rgba(255, 106, 61, 0.85);
  transition: transform var(--dur-color) var(--ease), box-shadow var(--dur-color) var(--ease);
}
.tp-cta:hover { transform: translateY(-2px); box-shadow: 0 22px 52px -18px rgba(255, 130, 89, 0.95); }
.tp-cta:active { transform: translateY(1px) scale(0.955); box-shadow: 0 8px 24px -14px rgba(255, 130, 89, 0.9); filter: brightness(0.94); transition-duration: 0.09s; }

.tp-footer {
  max-width: 1120px; margin: 0 auto; padding: 28px 24px 40px;
  display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  border-top: 1px solid var(--line);
  font-size: 12px; color: var(--muted);
}
.tp-footer-brand { display: flex; align-items: center; gap: 10px; }
.tp-footer-brand img { opacity: 0.85; }
.tp-footer-links { display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }
.tp-footer a { color: var(--ink-2); text-decoration: none; transition: color var(--dur-color) var(--ease); }
.tp-footer a:hover { color: #f3bf5c; }

@media (max-width: 720px) {
  .tp-nav { flex-direction: column; align-items: flex-start; gap: 12px; padding: 14px 20px; }
  .tp-links { flex-wrap: wrap; gap: 14px; }
  .tp-main { padding: 0 20px 56px; }
  .tp-hero { padding: 60px 0 48px; }
  .tp-engine-grid { grid-template-columns: 1fr; }
  .tp-section { padding: 52px 0; }
}

/* ---------- 3.23.0 箭头的轻位移与对齐 ---------- */
.tp-try, .tp-cta, .tp-footer a { display: inline-flex; align-items: center; gap: 6px; }
.tp-try:hover .arrow-nib--right,
.tp-cta:hover .arrow-nib--right { transform: translateX(4px); }
.tp-footer a:hover .arrow-nib--left { transform: translateX(-4px); }
</style>
