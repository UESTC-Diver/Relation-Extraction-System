<template>
  <div class="lp" :class="{ 'is-fallback': webglFailed }">
    <a class="gl-skip" href="#lp-main">跳到主要内容</a>

    <div class="gl-space" aria-hidden="true"></div>
    <canvas ref="canvasEl" class="gl-canvas" :class="{ 'is-ready': sceneReady }" aria-hidden="true"></canvas>
    <div class="gl-progress" aria-hidden="true"><i :style="{ transform: `scaleX(${progress})` }"></i></div>

    <div v-if="webglFailed" class="gl-fallback" aria-hidden="true">
      <svg viewBox="0 0 1200 800" preserveAspectRatio="xMidYMid slice">
        <g fill="none" stroke-linecap="round">
          <ellipse cx="820" cy="400" rx="360" ry="128" stroke="#3f7dff" stroke-width="1.4" opacity=".5" transform="rotate(-24 820 400)" />
          <ellipse cx="820" cy="400" rx="300" ry="106" stroke="#ff6a3d" stroke-width="1.4" opacity=".55" transform="rotate(28 820 400)" />
          <ellipse cx="820" cy="400" rx="460" ry="170" stroke="#9fc0ff" stroke-width="1" opacity=".18" transform="rotate(8 820 400)" />
        </g>
        <g fill="#3f8cff">
          <circle cx="820" cy="400" r="7" />
          <circle cx="980" cy="340" r="5" opacity=".8" />
          <circle cx="690" cy="470" r="4" opacity=".7" />
          <circle cx="930" cy="490" r="5" opacity=".75" />
        </g>
        <g fill="#f3bf5c">
          <circle cx="640" cy="300" r="2.4" opacity=".8" />
          <circle cx="1040" cy="300" r="2" opacity=".7" />
          <circle cx="760" cy="250" r="1.8" opacity=".6" />
          <circle cx="1110" cy="520" r="2.4" opacity=".7" />
        </g>
      </svg>
    </div>

    <header class="gl-nav-wrap" :class="{ 'is-scrolled': scrolled, 'is-open': menuOpen }">
      <nav class="gl-nav" aria-label="页面导航">
        <a class="gl-brand" href="/" @click="closeMenu">
          <img class="gl-brand-logo" src="/uestc-logo.png" alt="" width="38" height="38" />
          <span class="gl-brand-text">
            <strong>文本关系抽取系统</strong>
            <small>电子科技大学 · UESTC</small>
          </span>
        </a>

        <div :id="menuId" class="gl-links" :class="{ 'is-open': menuOpen }">
          <a
            v-for="item in navItems"
            :key="item.href"
            :href="item.href"
            :class="{ 'is-active': activeSection === item.href }"
            @click="closeMenu"
          >{{ item.label }}</a>
        </div>

        <a class="gl-nav-cta" href="/app">进入工作台 <ArrowNib dir="right" :size="15" /></a>

        <button
          class="gl-menu-btn"
          type="button"
          :aria-expanded="menuOpen ? 'true' : 'false'"
          :aria-controls="menuId"
          aria-label="打开或关闭导航菜单"
          @click="menuOpen = !menuOpen"
        >
          <span></span><span></span>
        </button>
      </nav>
    </header>

    <main id="lp-main" class="gl-main">
      <!-- ===================== 首屏 ===================== -->
      <section ref="heroEl" class="gl-hero" data-screen aria-labelledby="gl-title" @pointermove="onHeroMove">
        <div class="gl-wrap gl-hero-inner">
          <p class="gl-eyebrow reveal">
            <i aria-hidden="true"></i>电子科技大学 · UESTC<i aria-hidden="true">·</i>1956 · 成都
          </p>
          <h1 id="gl-title" class="gl-h1 reveal">
            从一段文字里，<br /><span class="gl-grad">看见关系</span>
          </h1>
          <p class="gl-hero-lede reveal">
            把一段中英文交给它：八类实体在字里亮起，二十八类关系在句间连成线。每一条线索都系着证据句，顺着它，走回原文那一行。
          </p>
          <div class="gl-hero-cta reveal">
            <a class="gl-btn gl-btn--primary" href="/app">进入工作台 <ArrowNib dir="right" :size="16" /></a>
            <a class="gl-btn gl-btn--ghost" href="#features">先看看它能做什么 <ArrowNib dir="down" :size="16" /></a>
          </div>
          <ul class="gl-hero-chips reveal" aria-label="核心特性">
            <li v-for="chip in heroChips" :key="chip.label">
              <i :style="{ background: chip.color }" aria-hidden="true"></i>{{ chip.label }}
            </li>
          </ul>
        </div>

        <aside class="gl-float reveal" aria-hidden="true">
          <div class="gl-float-head">
            <span class="gl-live-dot"></span>真实抽取 · 第 1 句
          </div>
          <div class="gl-float-triple">
            <b>腾讯控股</b><span class="gl-rel-pill">收购</span><b>搜狗公司</b>
          </div>
          <div class="gl-float-meta">
            <span>证据句 · 置信度 0.77</span>
            <span class="gl-float-bar"><i style="width: 77%"></i></span>
          </div>
          <p class="gl-float-ev">{{ heroEvidence }}</p>
        </aside>

        <div class="gl-scroll-cue" aria-hidden="true"><span>向下滚动</span><i></i></div>
      </section>

      <!-- ===================== 滚动分镜：五个功能 ===================== -->
      <section id="features" ref="storyEl" class="gl-story" aria-label="功能介绍">
        <article
          v-for="(ch, i) in chapters"
          :key="ch.id"
          :id="ch.id"
          class="gl-chapter"
          :data-chapter="i"
          :aria-labelledby="`${ch.id}-title`"
        >
          <div class="gl-wrap gl-chapter-inner">
            <div class="gl-chapter-copy">
              <p class="gl-step reveal"><span>{{ ch.step }}</span><i></i>{{ ch.kicker }} / 05</p>
              <h2 :id="`${ch.id}-title`" class="gl-h2 reveal">{{ ch.title }}</h2>
              <p class="gl-chapter-lede reveal">{{ ch.desc }}</p>
              <ul class="gl-points reveal">
                <li v-for="point in ch.points" :key="point">{{ point }}</li>
              </ul>
            </div>

            <div class="gl-demo-card reveal" :class="`gl-demo--${ch.demo}`">
              <template v-if="ch.demo === 'entities'">
                <div class="gl-card-head"><span>原文 · 实体高亮</span><span class="gl-tag">8 类</span></div>
                <div class="gl-ec-row">
                  <span
                    v-for="e in entityChips"
                    :key="`${e.label}-${e.text}`"
                    class="gl-ec"
                    :style="{ '--c': e.color }"
                  >
                    <i aria-hidden="true"></i>{{ e.text }}<em>{{ e.label }}</em>
                  </span>
                </div>
                <p class="gl-card-foot">示例取自真实 Demo：不同类型对应不同颜色，正文高亮与右侧清单联动</p>
              </template>

              <template v-else-if="ch.demo === 'relation'">
                <div class="gl-card-head"><span>三元组 · 置信度</span><span class="gl-tag">28 类</span></div>
                <ul class="gl-triples">
                  <li v-for="r in relationRows" :key="`${r.head}-${r.label}-${r.tail}`">
                    <b>{{ r.head }}</b>
                    <span class="gl-rel-pill">{{ r.label }}</span>
                    <b>{{ r.tail }}</b>
                    <em class="gl-conf">{{ r.confidence.toFixed(2) }}</em>
                  </li>
                </ul>
                <p class="gl-card-foot">句式模板与触发词锚定 <ArrowNib dir="right" :size="11" /> 类型约束校验 <ArrowNib dir="right" :size="11" /> 输出带证据句的三元组</p>
              </template>

              <template v-else-if="ch.demo === 'evidence'">
                <div class="gl-card-head">
                  <span>证据句</span>
                  <span class="gl-tag gl-tag--gold">{{ evidenceRel.label }} · {{ evidenceRel.confidence.toFixed(2) }}</span>
                </div>
                <p class="gl-ev-sentence">
                  <template v-for="(part, pi) in evidenceParts" :key="pi">
                    <mark v-if="part.mark">{{ part.text }}</mark>
                    <template v-else>{{ part.text }}</template>
                  </template>
                </p>
                <dl class="gl-ev-meta">
                  <div><dt>触发词</dt><dd>{{ evidenceRel.trigger }}</dd></div>
                  <div><dt>解释链</dt><dd>句式模板 <ArrowNib dir="right" :size="11" /> 类型校验 <ArrowNib dir="right" :size="11" /> 触发词命中 <ArrowNib dir="right" :size="11" /> 置信度合成</dd></div>
                  <div><dt>位置</dt><dd>第 {{ (evidenceRel.sentence_index ?? 0) + 1 }} 句 · 可点击回跳原文</dd></div>
                </dl>
              </template>

              <template v-else-if="ch.demo === 'bilingual'">
                <div class="gl-card-head"><span>双语输出 · 同一 schema</span><span class="gl-tag">auto</span></div>
                <div class="gl-bi-grid">
                  <div class="gl-bi">
                    <p class="gl-bi-tag">中文 · 规则引擎</p>
                    <p class="gl-bi-triple"><b>搜狗公司</b><span>成立于</span><b>2004年</b></p>
                    <p class="gl-bi-sent">搜狗公司成立于2004年，总部位于北京。</p>
                  </div>
                  <div class="gl-bi">
                    <p class="gl-bi-tag">English · spaCy</p>
                    <p class="gl-bi-triple"><b>Apple</b><span>acquired</span><b>Sogou Inc.</b></p>
                    <p class="gl-bi-sent">Apple acquired Sogou Inc. in 2021.</p>
                  </div>
                </div>
              </template>

              <template v-else>
                <div class="gl-card-head"><span>导出与校正</span><span class="gl-tag">6 种格式</span></div>
                <div class="gl-fmt-row">
                  <span v-for="f in formats" :key="f">{{ f }}</span>
                </div>
                <div class="gl-edit-row">
                  <span class="gl-edit-tag">人工校正</span>
                  <span>搜狗公司</span><i>成立于</i><span>2004年</span>
                  <em>已写回历史</em>
                </div>
                <p class="gl-card-foot">撤销 / 重做 / 另存副本；历史记录支持全文检索与复现</p>
              </template>
            </div>
          </div>
        </article>
      </section>

      <!-- 关系名飘带：二十八类关系在章节与能力之间缓缓流过 -->
      <div class="gl-ticker" aria-hidden="true">
        <div class="gl-ticker-track">
          <span v-for="(r, i) in tickerRelations" :key="i"><b>{{ r }}</b><i>·</i></span>
        </div>
      </div>

      <!-- ===================== Bento 功能矩阵 ===================== -->
      <section id="bento" class="gl-sec gl-bento-sec" data-screen aria-labelledby="gl-bento-title">
        <div class="gl-wrap">
          <header class="gl-sec-head reveal">
            <p class="gl-kicker">功能一览</p>
            <h2 id="gl-bento-title" class="gl-h2">牵丝成网，<br />落笔有痕。</h2>
            <p class="gl-sec-sub">输入、抽取、核对、校正、导出——五件事，连成一条顺手的工作流。</p>
          </header>

          <div class="gl-bento">
            <article class="gl-bcard gl-bcard--rel reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">关系与实体</p>
              <p class="gl-bcard-big"><strong>28</strong><span>类关系</span><i></i><strong>8</strong><span>类实体</span></p>
              <div class="gl-rel-cloud">
                <p class="gl-rel-group">
                  <em>商业关系 19</em>
                  <span v-for="r in bizRelations" :key="r">{{ r }}</span>
                </p>
                <p class="gl-rel-group">
                  <em>日常关系 9</em>
                  <span v-for="r in dailyRelations" :key="r">{{ r }}</span>
                </p>
              </div>
            </article>

            <article class="gl-bcard gl-bcard--ev reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">可解释性</p>
              <h3 class="gl-bcard-title">每条关系都能回到原文</h3>
              <p class="gl-bcard-text">点开任意三元组，证据句亮起，触发词与模板骨架摊开，四步判定链告诉你它为什么被留下。</p>
              <div class="gl-ev-visual" aria-hidden="true">
                <span>腾讯控股</span><i>收购</i><span>搜狗公司</span>
                <em>证据句 · 置信度 0.77</em>
              </div>
            </article>

            <article class="gl-bcard gl-bcard--sm reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">双引擎</p>
              <h3 class="gl-bcard-title">中文英文，一套输出</h3>
              <p class="gl-bcard-text">中文靠词典与触发词规则，英文借 spaCy 拆句法；语言自动分辨，两边字段一一对齐。</p>
              <p class="gl-lang-badges"><span>自动识别</span><span>中文</span><span>English</span></p>
            </article>

            <article class="gl-bcard gl-bcard--sm reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">人工校正</p>
              <h3 class="gl-bcard-title">改得了。</h3>
              <p class="gl-bcard-text">三元组可增可删可改，撤销重做随时撤回；实体边界与类型也能单独校正，保存后写回历史，并标注人工来源。</p>
              <p class="gl-key-hint"><kbd>Ctrl</kbd> + <kbd>Z</kbd><span>撤销</span></p>
            </article>

            <article class="gl-bcard gl-bcard--sm reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">导出</p>
              <h3 class="gl-bcard-title">也带得走。</h3>
              <div class="gl-fmt-row gl-fmt-row--tight">
                <span v-for="f in formats" :key="f">{{ f }}</span>
              </div>
            </article>

            <article class="gl-bcard gl-bcard--half reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">历史记录</p>
              <h3 class="gl-bcard-title">写过的东西，搜得到</h3>
              <p class="gl-bcard-text">SQLite 落盘，FTS5 全文检索；翻页、载入、复现、删除都在。示例只是预览，只有你亲手抽的那一次才入库。</p>
              <div class="gl-search-mock" aria-hidden="true"><i></i>搜「搜狗」<span>3 条记录</span></div>
            </article>

            <article class="gl-bcard gl-bcard--half reveal" @pointermove="onCardMove">
              <p class="gl-bcard-label">隐私与部署</p>
              <h3 class="gl-bcard-title">全程本机处理</h3>
              <p class="gl-bcard-text">文字、规则与结果都留在本机；不调用云端模型，拔了网线也能走完全程。一个端口，本地起服务。</p>
              <p class="gl-privacy"><strong>0</strong><span>次云端调用</span><i></i><span>本机 SQLite</span></p>
            </article>
          </div>
        </div>
      </section>

      <!-- ===================== 评测数字 ===================== -->
      <section id="numbers" class="gl-sec gl-numbers-sec" data-screen aria-labelledby="gl-numbers-title">
        <div class="gl-wrap">
          <header class="gl-sec-head reveal">
            <p class="gl-kicker">可验证的评测</p>
            <h2 id="gl-numbers-title" class="gl-h2">灯下对账，<br />一格一格重算。</h2>
            <p class="gl-sec-sub">评测脚本放在仓库里，一条命令就能在本机重跑；指标不靠界面上的好看。</p>
          </header>

          <div class="gl-stats">
            <div v-for="(s, i) in stats" :key="s.label" class="gl-stat reveal">
              <p class="gl-stat-value">{{ statText(i) }}</p>
              <p class="gl-stat-label">{{ s.label }}</p>
              <p class="gl-stat-note">{{ s.note }}</p>
            </div>
          </div>
          <p class="gl-stat-foot reveal">
            金标准 22 篇 / 80 条三元组 · P 0.974 / R 0.938 / F1 0.955 / Macro-F1 0.972 · 通用矩阵 145/145 · pytest 162 passed
          </p>
        </div>
      </section>

      <!-- ===================== 工作台四视图 ===================== -->
      <section id="demo" class="gl-sec gl-demo-sec" data-screen aria-labelledby="gl-demo-title">
        <div class="gl-wrap">
          <header class="gl-sec-head reveal">
            <p class="gl-kicker">工作台</p>
            <h2 id="gl-demo-title" class="gl-h2">方寸一屏，<br />四望皆明。</h2>
            <p class="gl-sec-sub">实体高亮、三元组、关系图谱、统计洞察——同一份结果的四个侧面，点哪边，另一边都跟着转身。</p>
          </header>

          <div class="gl-tabs reveal" role="tablist" aria-label="工作台视图">
            <button
              v-for="(v, i) in views"
              :key="v.id"
              class="gl-tab"
              :class="{ 'is-active': activeView === i }"
              type="button"
              role="tab"
              :aria-selected="activeView === i ? 'true' : 'false'"
              @click="activeView = i"
            >{{ v.label }}</button>
          </div>

          <div class="gl-window reveal">
            <div class="gl-window-bar" aria-hidden="true">
              <span class="gl-dots"><i></i><i></i><i></i></span>
              <span class="gl-url">127.0.0.1:8000/app — 关系抽取工作台</span>
              <span class="gl-window-tag">实时</span>
            </div>
            <Transition name="gl-fade" mode="out-in">
              <img
                :key="activeView"
                class="gl-window-img"
                :src="views[activeView].src"
                :alt="views[activeView].alt"
                width="1440"
                height="900"
                loading="lazy"
              />
            </Transition>
          </div>
          <p class="gl-view-caption reveal">{{ views[activeView].caption }}</p>
        </div>
      </section>

      <!-- ===================== 常见问题 ===================== -->
      <section id="faq" class="gl-sec gl-faq-sec" data-screen aria-labelledby="gl-faq-title">
        <div class="gl-wrap gl-faq-grid">
          <header class="gl-sec-head reveal">
            <p class="gl-kicker">常见问题</p>
            <h2 id="gl-faq-title" class="gl-h2">启程之前，<br />先替你问几句。</h2>
          </header>

          <div class="gl-faq-list reveal">
            <div
              v-for="(item, i) in faqs"
              :key="item.q"
              class="gl-faq-item"
              :class="{ 'is-open': openFaq === i }"
            >
              <button
                class="gl-faq-q"
                type="button"
                :aria-expanded="openFaq === i ? 'true' : 'false'"
                :aria-controls="`gl-faq-a-${i}`"
                :id="`gl-faq-q-${i}`"
                @click="toggleFaq(i)"
              >
                <span class="gl-faq-index">0{{ i + 1 }}</span>
                <span class="gl-faq-text">{{ item.q }}</span>
                <span class="gl-faq-mark" aria-hidden="true"></span>
              </button>
              <div
                :id="`gl-faq-a-${i}`"
                class="gl-faq-a"
                role="region"
                :aria-labelledby="`gl-faq-q-${i}`"
                :aria-hidden="openFaq === i ? 'false' : 'true'"
              >
                <div class="gl-faq-a-inner"><p>{{ item.a }}</p></div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- ===================== 收尾 CTA ===================== -->
      <section class="gl-cta" data-screen aria-labelledby="gl-cta-title">
        <span
          v-for="(leaf, i) in ctaLeaves"
          :key="i"
          class="gl-cta-leaf"
          :style="leaf.style"
          aria-hidden="true"
        >
          <svg viewBox="0 0 100 100"><path d="M50 94 50 56C20 56 5 32 20 12c16 8 26 24 30 38 4-14 14-30 30-38 15 20 0 44-30 44Z" /></svg>
        </span>
        <div class="gl-wrap gl-cta-inner reveal">
          <p class="gl-kicker">开始使用</p>
          <h2 id="gl-cta-title" class="gl-cta-title">不妨，把一段文字放进来。</h2>
          <p class="gl-cta-sub">无需注册 · 打开即用 · 数据只留在本机</p>
          <a class="gl-btn gl-btn--primary gl-btn--big" href="/app">进入工作台 <ArrowNib dir="right" :size="18" /></a>
        </div>
      </section>
    </main>

    <!-- ===================== 页脚：成电身份 ===================== -->
    <footer class="gl-footer">
      <div class="gl-wrap gl-footer-grid">
        <div class="gl-footer-brand">
          <img class="gl-footer-logo" src="/uestc-logo.png" alt="电子科技大学校徽" width="64" height="64" loading="lazy" />
          <div>
            <p class="gl-footer-school">电子科技大学</p>
            <p class="gl-footer-en">University of Electronic Science and Technology of China</p>
            <p class="gl-footer-motto">求实求真 · 大气大为<span>1956 · 成都</span></p>
          </div>
        </div>
        <div class="gl-footer-cols">
          <div>
            <p class="gl-fh">产品</p>
            <a href="/app">抽取工作台</a>
            <a href="/theory">原理说明</a>
            <a href="#features">功能介绍</a>
            <a href="#numbers">评测指标</a>
          </div>
          <div>
            <p class="gl-fh">技术</p>
            <span>Vue 3 · Three.js</span>
            <span>FastAPI · SQLite</span>
            <span>spaCy · 规则引擎</span>
            <span>本机离线运行</span>
          </div>
        </div>
      </div>
      <div class="gl-wrap gl-footer-bottom">
        <span>© 2026 文本关系抽取系统 · UESTC</span>
        <span>每条关系，都能回到原文那一句</span>
      </div>
    </footer>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useReveal } from '../composables/useReveal'
import ArrowNib from './ArrowNib.vue'
import demoData from '../data/landing-demo.json'

const demo = demoData.sample
const menuId = 'gl-nav-links'

/* ------------------------------------------------------------------
   文案与真实示例数据
   ------------------------------------------------------------------ */
const navItems = [
  { label: '功能', href: '#features' },
  { label: '能力', href: '#bento' },
  { label: '评测', href: '#numbers' },
  { label: '工作台', href: '#demo' },
  { label: '常见问题', href: '#faq' },
]

const heroChips = [
  { label: '8 类实体', color: '#3f8cff' },
  { label: '28 类关系', color: '#ff6a3d' },
  { label: '中英双引擎', color: '#f3bf5c' },
  { label: '全程本机', color: '#38d6b0' },
]

const chapters = [
  {
    id: 'ch-entity', step: '01', kicker: '识别', demo: 'entities',
    title: '落笔之处，先识其名',
    desc: '人物、机构、地点、时间、金额、产品、概念、属性——八类实体，逐字亮起。原文里每一个名字，都不会被当作普通文字滑过去。',
    points: ['词典、词法规则与上下文线索一起判断', '机构名剥掉后缀，再归一', '按类型显隐，点名字回到原文'],
  },
  {
    id: 'ch-relation', step: '02', kicker: '抽取', demo: 'relation',
    title: '句读之间，牵丝成线',
    desc: '二十八类关系，商业与日常各占一片：收购、投资、任职、合作，也认喜欢、居住、亲属与属性。每条结果都带着置信度和触发词。',
    points: ['句式模板与触发词，两头锚定', '指代消解与主语链，让「它」有了名字', '八类实体、二十八类关系，一次看全'],
  },
  {
    id: 'ch-evidence', step: '03', kicker: '追溯', demo: 'evidence',
    title: '一言既出，有迹可循',
    desc: '点开任意一条，视线落回证据句并亮起；命中策略、触发词、模板骨架与置信度层层摊开。答案从何而来，摊在纸上给你看。',
    points: ['证据句与三元组，点哪边都找得到对方', '四步判定链，答一句「为什么」', '改过的结果写回历史，留下人的手迹'],
  },
  {
    id: 'ch-bilingual', step: '04', kicker: '双语', demo: 'bilingual',
    title: '中英异语，同归一卷',
    desc: '中文走自研词典与触发词，英文借 spaCy 认实体、拆句法；两条路，最后落到同一套三元组。语言自动分辨，也可由你指定。',
    points: ['按 CJK 占比分流，结果可复现', '中英的实体、关系、解释字段一一对上', '英文被动句，方向也不会倒'],
  },
  {
    id: 'ch-output', step: '05', kicker: '闭环', demo: 'export',
    title: '落笔可改，行远可携',
    desc: '三元组能增、能删、能改，撤销重做都在手边；实体边界与类型也可单独校正。六种格式导出，历史里搜一个词，旧记录就回来。',
    points: ['CSV 带 BOM，Excel 打开不乱码', 'GraphML / Cypher 直进 Gephi、Neo4j', 'FTS5 全文检索，一键复现'],
  },
]

const seenEntities = new Set()
const entityChips = demo.entities
  .filter((e) => {
    const key = `${e.label}:${e.text}`
    if (seenEntities.has(key)) return false
    seenEntities.add(key)
    return true
  })
  .slice(0, 7)
  .map((e) => ({ text: e.text, label: e.label, color: e.color }))

const pickRelation = (label, head) =>
  demo.relations.find((r) => r.label === label && (!head || r.head === head)) || null

const relationRows = [
  pickRelation('收购'),
  pickRelation('任职于', '王小川'),
  pickRelation('总部位于'),
].filter(Boolean)

const evidenceRel = pickRelation('收购') || demo.relations[0]
const heroEvidence = evidenceRel.evidence

const evidenceParts = (() => {
  const text = evidenceRel.evidence || ''
  const trigger = evidenceRel.trigger || ''
  const idx = trigger ? text.indexOf(trigger) : -1
  if (idx < 0) return [{ text, mark: false }]
  return [
    { text: text.slice(0, idx), mark: false },
    { text: trigger, mark: true },
    { text: text.slice(idx + trigger.length), mark: false },
  ].filter((p) => p.text)
})()

const formats = ['CSV', 'JSON', 'Markdown', 'GraphML', 'Neo4j Cypher', 'PNG']

const bizRelations = [
  '收购', '投资', '控股', '子公司', '任职于', '任命', '总部位于', '位于', '创立', '成立于',
  '毕业于', '出生于', '合作', '竞争', '供应', '签署协议', '诉讼', '发布', '隶属于',
]
const dailyRelations = ['喜欢', '居住在', '创作', '亲属', '动作', '社交', '就读', '是', '属性']
const tickerRelations = [...bizRelations, ...dailyRelations, ...bizRelations, ...dailyRelations]

const stats = [
  { value: 0.955, decimals: 3, suffix: '', label: '金标准 F1', note: '22 篇 / 80 条三元组 · P 0.974 / R 0.938' },
  { value: 145, decimals: 0, suffix: '/145', label: '通用句式矩阵', note: '日常 / 口语 / 边界负例全覆盖' },
  { value: 28, decimals: 0, suffix: ' 类', label: '关系类型', note: '19 类商业关系 + 9 类日常关系' },
  { value: 8, decimals: 0, suffix: ' 类', label: '实体类型', note: '人物 / 机构 / 地点 / 时间 / 金额…' },
  { value: 0, decimals: 0, suffix: '', label: '云端调用', note: '全程本机处理，断网也能运行' },
]

// 媒体文件名不带内容 hash，而 /media/ 走浏览器缓存；发版时给 URL 带版本号，
// 旧缓存立刻失效，换图后用户刷新就能看到新图。
const MEDIA_V = '3.23.2'

const views = [
  {
    id: 'entities', label: '实体标注', src: `/media/view-entities.png?v=${MEDIA_V}`,
    caption: '正文里八类实体各自亮着颜色，右侧清单可按类型显隐，点一个名字，原文跟着定位。',
    alt: '实体标注视图截图：正文彩色高亮，右侧为实体清单',
  },
  {
    id: 'triples', label: '关系三元组', src: `/media/view-triples.png?v=${MEDIA_V}`,
    caption: '按关系与置信度筛一筛，展开就能看见证据句和它被留下的理由。',
    alt: '三元组表格视图截图：含关系类型筛选、置信度与原文定位',
  },
  {
    id: 'graph', label: '关系图谱', src: `/media/view-graph.png?v=${MEDIA_V}`,
    caption: '力导向与环形，两种摆法；点一个节点，就能下钻到对应三元组。',
    alt: '关系图谱视图截图：节点与连线展示实体间关系',
  },
  {
    id: 'stats', label: '统计洞察', src: `/media/view-stats.png?v=${MEDIA_V}`,
    caption: '实体与关系怎么分布、每句落了几条、库里的累计数。',
    alt: '统计洞察视图截图：分布卡片与句级关系数',
  },
]

const faqs = [
  { q: '需要联网吗？', a: '不用。分句、认实体、配关系，全在本机跑完，不调用云端模型；拔了网线也能用。' },
  { q: '抽错了能手动改吗？', a: '能。三元组可改、可删、可新增，撤销重做都留着；实体的边界与类型也能单独校正，保存后写回历史记录。' },
  { q: '支持哪些输入？', a: '粘贴 20000 字以内的中英文，或上传 .txt / .md / .text / .pdf / .docx（2 MB 以内）。编码自动识别 UTF-8、GB18030、UTF-16 与 BIG5。' },
  { q: '适合什么场景？', a: '读财经与科技新闻时快速列关系、需要逐条核对出处的整理工作、完全离线的演示与内网部署，或者把结果导出接着处理。' },
  { q: '数据存在哪里？', a: '只写本机的 backend/data/app.db。示例仅作预览；你主动抽取或存入历史，它才会落盘。' },
]

const ctaLeaves = [
  { style: 'left: 7%; top: 16%; width: 78px; --r: -24deg; --d: 0s; --o: 0.72' },
  { style: 'left: 17%; top: 64%; width: 46px; --r: 32deg; --d: 1.4s; --o: 0.5' },
  { style: 'right: 9%; top: 18%; width: 92px; --r: 38deg; --d: 0.8s; --o: 0.68' },
  { style: 'right: 20%; top: 70%; width: 42px; --r: -16deg; --d: 2s; --o: 0.46' },
  { style: 'left: 40%; top: 9%; width: 34px; --r: 12deg; --d: 2.6s; --o: 0.4' },
  { style: 'right: 33%; top: 82%; width: 30px; --r: -38deg; --d: 1.1s; --o: 0.42' },
]

/* ------------------------------------------------------------------
   交互状态
   ------------------------------------------------------------------ */
const menuOpen = ref(false)
const scrolled = ref(false)
const progress = ref(0)
const activeSection = ref('')
const activeView = ref(0)
const openFaq = ref(0)

function closeMenu() { menuOpen.value = false }
function toggleFaq(i) { openFaq.value = openFaq.value === i ? -1 : i }

function onHeroMove(event) {
  const el = event.currentTarget
  const rect = el.getBoundingClientRect()
  el.style.setProperty('--hx', `${((event.clientX - rect.left) / rect.width) * 100}%`)
  el.style.setProperty('--hy', `${((event.clientY - rect.top) / rect.height) * 100}%`)
}

function onCardMove(event) {
  const el = event.currentTarget
  const rect = el.getBoundingClientRect()
  el.style.setProperty('--mx', `${event.clientX - rect.left}px`)
  el.style.setProperty('--my', `${event.clientY - rect.top}px`)
}

watch(menuOpen, (open) => {
  document.body.style.overflow = open ? 'hidden' : ''
})

/* ------------------------------------------------------------------
   数字滚动：进入视口后从 0 数到真实指标
   ------------------------------------------------------------------ */
const statValues = ref(stats.map(() => 0))
let statsObserver = null
let statRaf = 0

function statText(i) {
  const s = stats[i]
  const v = statValues.value[i]
  const num = s.decimals ? v.toFixed(s.decimals) : String(Math.round(v))
  return `${num}${s.suffix}`
}

function animateStats(final = false) {
  cancelAnimationFrame(statRaf)
  if (final) {
    statValues.value = stats.map((s) => s.value)
    return
  }
  const start = performance.now()
  const duration = 1400
  const tick = (now) => {
    const p = Math.min(1, (now - start) / duration)
    const eased = 1 - Math.pow(1 - p, 3)
    statValues.value = stats.map((s) => s.value * eased)
    if (p < 1) statRaf = requestAnimationFrame(tick)
  }
  statRaf = requestAnimationFrame(tick)
}

/* ------------------------------------------------------------------
   滚动显现
   ------------------------------------------------------------------ */
useReveal('.lp')

/* ------------------------------------------------------------------
   3D 主视觉：动态加载 three.js，失败时自动降级为静态海报
   ------------------------------------------------------------------ */
const canvasEl = ref(null)
const heroEl = ref(null)
const storyEl = ref(null)
const sceneReady = ref(false)
const webglFailed = ref(false)

let sceneCtrl = null
let currentStage = -1
let scrollRaf = 0
let disposed = false
let navObserver = null

function updateSceneState() {
  if (!sceneCtrl || !storyEl.value) return
  const vh = window.innerHeight
  const story = storyEl.value
  const rect = story.getBoundingClientRect()
  const total = Math.max(1, story.offsetHeight - vh)
  const progress = Math.min(1, Math.max(0, -rect.top / total))
  sceneCtrl.setProgress(progress)

  let stage = 0
  const hero = heroEl.value
  if (hero && hero.getBoundingClientRect().bottom > vh * 0.5) {
    stage = 0
  } else {
    const mid = vh * 0.5
    const els = story.querySelectorAll('[data-chapter]')
    stage = 1
    els.forEach((el, i) => {
      const r = el.getBoundingClientRect()
      if (r.top <= mid && r.bottom >= mid) stage = i + 1
    })
  }
  if (stage !== currentStage) {
    currentStage = stage
    sceneCtrl.setStage(stage)
  }
}

function onScroll() {
  scrolled.value = window.scrollY > 16
  const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight)
  progress.value = Math.min(1, Math.max(0, window.scrollY / max))
  if (scrollRaf) return
  scrollRaf = requestAnimationFrame(() => {
    scrollRaf = 0
    updateSceneState()
  })
}

function onResize() {
  if (scrollRaf) return
  scrollRaf = requestAnimationFrame(() => {
    scrollRaf = 0
    updateSceneState()
  })
}

async function initScene() {
  if (disposed) return
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  try {
    const mod = await import('../landing/orbitScene')
    if (disposed) return
    sceneCtrl = mod.createOrbitScene({
      canvas: canvasEl.value,
      reducedMotion: reduced,
    })
    if (disposed) {
      sceneCtrl.dispose()
      sceneCtrl = null
      return
    }
    sceneReady.value = true
    updateSceneState()
  } catch (err) {
    console.warn('[landing] 3D 场景不可用，已降级为静态海报：', err)
    webglFailed.value = true
    sceneCtrl = null
  }
}

onMounted(async () => {
  document.body.classList.add('lp-active')

  window.addEventListener('scroll', onScroll, { passive: true })
  window.addEventListener('resize', onResize, { passive: true })
  onScroll()

  navObserver = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) activeSection.value = `#${entry.target.id}`
    }
  }, { rootMargin: '-20% 0px -55% 0px' })
  document.querySelectorAll('.lp section[id]').forEach((el) => navObserver.observe(el))

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const numbersEl = document.querySelector('#numbers')
  if (reduced || !numbersEl) {
    animateStats(true)
  } else {
    statsObserver = new IntersectionObserver((entries, observer) => {
      if (entries.some((e) => e.isIntersecting)) {
        observer.disconnect()
        statsObserver = null
        animateStats()
      }
    }, { threshold: 0.25 })
    statsObserver.observe(numbersEl)
  }

  await nextTick()
  initScene()
})

onBeforeUnmount(() => {
  disposed = true
  document.body.classList.remove('lp-active')
  document.body.style.overflow = ''
  window.removeEventListener('scroll', onScroll)
  window.removeEventListener('resize', onResize)
  cancelAnimationFrame(scrollRaf)
  cancelAnimationFrame(statRaf)
  statsObserver?.disconnect()
  navObserver?.disconnect()
  sceneCtrl?.dispose()
  sceneCtrl = null
})
</script>

<style scoped>
/* ============================================================
   首页 · 双轨 GINKGO ORBIT
   成电深蓝夜空 + 轨道橘红 + 银杏金；首页不写完整原理，只讲功能。
   ============================================================ */
.lp {
  --gl-bg: #041228;
  --gl-bg-2: #051b3a;
  --gl-ink: #eef4ff;
  --gl-ink-2: #d2dff5;
  --gl-muted: #a8bcdc;
  --gl-blue: #4a86ff;
  --gl-orange: #ff6a3d;
  --gl-gold: #f3bf5c;
  --gl-line: rgba(148, 180, 255, 0.16);
  --gl-line-strong: rgba(148, 180, 255, 0.3);
  --gl-card: rgba(7, 24, 52, 0.66);
  position: relative;
  min-height: 100vh;
  background: var(--gl-bg);
  color: var(--gl-ink);
  overflow-x: clip;
}

:global(body.lp-active),
:global(html:has(.lp)) {
  background: #041228;
}

.lp ::selection { background: rgba(255, 106, 61, 0.45); color: #fff; }

.gl-skip {
  position: fixed;
  left: -9999px;
  top: 0;
  z-index: 100;
  padding: 10px 16px;
  background: var(--gl-gold);
  color: #10131a;
  font-size: 13px;
  border-radius: 0 0 8px 0;
}
.gl-skip:focus { left: 0; }

/* ---------- 固定背景层 ---------- */
.gl-space,
.gl-canvas,
.gl-fallback {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
}
.gl-space {
  z-index: 0;
  background:
    radial-gradient(ellipse 60% 55% at 72% 38%, rgba(30, 82, 190, 0.36), transparent 62%),
    radial-gradient(ellipse 45% 40% at 12% 78%, rgba(255, 106, 61, 0.13), transparent 65%),
    linear-gradient(180deg, #05162f 0%, #041228 55%, #041228 100%);
}
.gl-space::after {
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(140, 175, 255, 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(140, 175, 255, 0.05) 1px, transparent 1px);
  background-size: 72px 72px;
  mask-image: radial-gradient(ellipse 70% 60% at 55% 40%, #000 15%, transparent 78%);
}
.gl-canvas { z-index: 1; display: block; opacity: 0; transition: opacity 1.1s ease; }
.gl-canvas.is-ready { opacity: 1; }
.gl-fallback { z-index: 1; opacity: 0.9; }
.gl-fallback svg { width: 100%; height: 100%; display: block; }
.is-fallback .gl-space::after { mask-image: none; opacity: 0.7; }

/* ---------- 导航 ---------- */
.gl-nav-wrap {
  position: fixed;
  inset: 0 0 auto 0;
  z-index: 40;
  padding: 12px clamp(14px, 3vw, 40px);
  transition: background 0.35s ease, border-color 0.35s ease, backdrop-filter 0.35s ease;
  border-bottom: 1px solid transparent;
}
.gl-nav-wrap.is-scrolled,
.gl-nav-wrap.is-open {
  background: rgba(4, 18, 40, 0.78);
  border-bottom-color: var(--gl-line);
  backdrop-filter: blur(18px) saturate(1.2);
  -webkit-backdrop-filter: blur(18px) saturate(1.2);
}
.gl-nav {
  max-width: 1320px;
  margin: 0 auto;
  height: 56px;
  display: flex;
  align-items: center;
  gap: 18px;
  background: linear-gradient(180deg, rgba(4, 16, 38, 0.88) 0%, rgba(4, 16, 38, 0.52) 58%, rgba(4, 16, 38, 0) 100%);
}
.gl-brand {
  display: inline-flex;
  align-items: center;
  gap: 11px;
  text-decoration: none;
  color: var(--gl-ink);
  flex: none;
}
.gl-brand-logo {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  filter: drop-shadow(0 0 14px rgba(74, 134, 255, 0.45));
}
.gl-brand-text { display: flex; flex-direction: column; line-height: 1.25; }
.gl-brand-text strong { font-size: 14.5px; font-weight: 600; letter-spacing: 0.02em; }
.gl-brand-text small { font-size: 11px; color: #a3b8d8; letter-spacing: 0.08em; }

.gl-links {
  display: flex;
  align-items: center;
  gap: 26px;
  margin-left: auto;
}
.gl-links a {
  position: relative;
  font-size: 13.5px;
  color: var(--gl-ink-2);
  text-decoration: none;
  padding: 6px 0;
  transition: color 0.25s ease;
}
.gl-links a::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 1.5px;
  background: linear-gradient(90deg, var(--gl-orange), var(--gl-gold));
  transform: scaleX(0);
  transform-origin: left center;
  transition: transform 0.3s cubic-bezier(0.2, 0.8, 0.2, 1);
}
.gl-links a:hover,
.gl-links a.is-active { color: #fff; }
.gl-links a:hover::after,
.gl-links a.is-active::after { transform: scaleX(1); }

.gl-nav-cta {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 36px;
  padding: 0 16px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 500;
  color: #0b1524;
  text-decoration: none;
  background: linear-gradient(120deg, #ff8a4d, #f3bf5c);
  box-shadow: 0 8px 26px rgba(255, 130, 70, 0.28), inset 0 0 0 1px rgba(255, 255, 255, 0.25);
  transition: transform 0.25s ease, box-shadow 0.25s ease, filter 0.25s ease;
  white-space: nowrap;
}
.gl-nav-cta:hover { transform: translateY(-1px); filter: brightness(1.06); box-shadow: 0 12px 34px rgba(255, 130, 70, 0.4); }
.gl-nav-cta:active {
  transform: translateY(1px) scale(0.955);
  filter: brightness(0.94);
  box-shadow: 0 4px 14px rgba(255, 130, 70, 0.34);
  transition-duration: 0.09s;
}

.gl-menu-btn {
  display: none;
  width: 38px;
  height: 38px;
  margin-left: 4px;
  border: 1px solid var(--gl-line);
  border-radius: 10px;
  background: rgba(8, 24, 52, 0.6);
  cursor: pointer;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
}
.gl-menu-btn span { width: 16px; height: 1.5px; background: var(--gl-ink); border-radius: 2px; transition: transform 0.25s ease; }
.gl-menu-btn[aria-expanded='true'] span:first-child { transform: translateY(3.2px) rotate(45deg); }
.gl-menu-btn[aria-expanded='true'] span:last-child { transform: translateY(-3.2px) rotate(-45deg); }

/* ---------- 通用布局 ---------- */
.gl-main { position: relative; z-index: 2; }
.gl-wrap {
  width: 100%;
  max-width: 1280px;
  margin: 0 auto;
  padding: 0 clamp(20px, 5vw, 72px);
}
.gl-kicker {
  margin: 0 0 14px;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11.5px;
  letter-spacing: 0.24em;
  text-transform: uppercase;
  color: var(--gl-gold);
}
.gl-h2 {
  margin: 0;
  font-family: var(--font-serif);
  font-weight: 600;
  font-size: clamp(2.1rem, 4.2vw, 3.6rem);
  line-height: 1.2;
  letter-spacing: 0.005em;
  color: #f8fbff;
  text-shadow: 0 0 46px rgba(74, 134, 255, 0.22);
}
.gl-sec-sub {
  margin: 18px 0 0;
  max-width: 560px;
  font-size: 15.5px;
  line-height: 1.9;
  color: var(--gl-ink-2);
}

/* ---------- 首屏 ---------- */
.gl-hero {
  position: relative;
  min-height: 100svh;
  display: flex;
  align-items: center;
  padding: 132px 0 104px;
}
.gl-hero::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background:
    radial-gradient(115% 120% at 0% 46%, rgba(4, 18, 40, 0.94) 0%, rgba(4, 18, 40, 0.82) 30%, rgba(4, 18, 40, 0.34) 56%, rgba(4, 18, 40, 0) 76%),
    linear-gradient(180deg, rgba(4, 18, 40, 0.55) 0%, rgba(4, 18, 40, 0) 24%, rgba(4, 18, 40, 0) 80%, rgba(4, 18, 40, 0.35) 100%);
}
.gl-hero-inner { position: relative; z-index: 2; }
.gl-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  padding: 7px 15px;
  border-radius: 999px;
  border: 1px solid rgba(243, 191, 92, 0.3);
  background: rgba(243, 191, 92, 0.08);
  font-size: 11.5px;
  letter-spacing: 0.16em;
  color: #f6d58d;
}
.gl-eyebrow i { width: 6px; height: 6px; border-radius: 50%; background: var(--gl-gold); box-shadow: 0 0 10px rgba(243, 191, 92, 0.9); font-style: normal; }
.gl-eyebrow i:nth-of-type(2) { width: 3px; height: 3px; background: var(--gl-muted); box-shadow: none; }

.gl-h1 {
  margin: 26px 0 0;
  font-family: var(--font-serif);
  font-weight: 600;
  font-size: clamp(3rem, 7.2vw, 6.4rem);
  line-height: 1.06;
  letter-spacing: -0.015em;
  color: #f6faff;
  text-shadow: 0 0 70px rgba(74, 134, 255, 0.35);
}
.gl-grad {
  display: inline-block;
  background: linear-gradient(100deg, #ff8a4d 0%, #f3bf5c 55%, #ffe3ae 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  filter: drop-shadow(0 0 30px rgba(255, 150, 70, 0.3));
}
.gl-hero-lede {
  margin: 28px 0 0;
  max-width: 560px;
  font-size: clamp(15px, 1.35vw, 17px);
  line-height: 1.9;
  color: var(--gl-ink-2);
}
.gl-hero-cta { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 36px; }

.gl-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  height: 48px;
  padding: 0 24px;
  border-radius: 999px;
  font-size: 14.5px;
  font-weight: 500;
  text-decoration: none;
  letter-spacing: 0.01em;
  transition: transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), box-shadow 0.28s ease, background 0.28s ease, border-color 0.28s ease;
}
.gl-btn--primary {
  color: #14110c;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  box-shadow: 0 14px 40px rgba(255, 125, 65, 0.3), inset 0 0 0 1px rgba(255, 255, 255, 0.28);
  font-weight: 600;
}
.gl-btn--primary:hover {
  transform: translateY(-2px);
  box-shadow: 0 18px 52px rgba(255, 125, 65, 0.45), inset 0 0 0 1px rgba(255, 255, 255, 0.38);
}
.gl-btn--ghost {
  color: var(--gl-ink);
  border: 1px solid var(--gl-line-strong);
  background: rgba(10, 30, 62, 0.45);
  backdrop-filter: blur(10px);
}
.gl-btn--ghost:hover { border-color: rgba(243, 191, 92, 0.55); background: rgba(16, 42, 84, 0.6); transform: translateY(-2px); }
.gl-btn--big { height: 54px; padding: 0 32px; font-size: 15.5px; }

.gl-hero-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: 44px 0 0;
  padding: 0;
  list-style: none;
}
.gl-hero-chips li {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 999px;
  border: 1px solid var(--gl-line);
  background: rgba(8, 26, 56, 0.5);
  backdrop-filter: blur(8px);
  font-size: 12.5px;
  color: var(--gl-ink-2);
}
.gl-hero-chips i { width: 6px; height: 6px; border-radius: 50%; box-shadow: 0 0 8px currentColor; }

/* 浮动示例卡 */
.gl-float {
  position: absolute;
  right: clamp(24px, 6vw, 96px);
  bottom: clamp(110px, 17vh, 180px);
  z-index: 3;
  width: 300px;
  padding: 18px 20px;
  border-radius: 16px;
  border: 1px solid rgba(243, 191, 92, 0.24);
  background: rgba(6, 22, 48, 0.66);
  backdrop-filter: blur(16px);
  box-shadow: 0 30px 70px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.06);
  animation: glFloat 7s ease-in-out infinite;
}
@keyframes glFloat {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-10px); }
}
.gl-float-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--gl-muted);
}
.gl-live-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: #5ee6a0;
  box-shadow: 0 0 10px rgba(94, 230, 160, 0.9);
  animation: glPulse 2s ease-in-out infinite;
}
@keyframes glPulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
.gl-float-triple {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 14px;
  font-size: 13.5px;
}
.gl-float-triple b { font-weight: 600; color: #f2f7ff; }
.gl-rel-pill {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 500;
  color: #1b1006;
  background: linear-gradient(120deg, #ff9a5c, #f3bf5c);
  white-space: nowrap;
}
.gl-float-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 14px;
  font-size: 10.5px;
  color: var(--gl-muted);
}
.gl-float-bar {
  width: 74px;
  height: 3px;
  border-radius: 99px;
  background: rgba(255, 255, 255, 0.1);
  overflow: hidden;
}
.gl-float-bar i { display: block; height: 100%; border-radius: 99px; background: linear-gradient(90deg, #ff8a4d, #f3bf5c); }
.gl-float-ev {
  margin: 12px 0 0;
  padding-top: 12px;
  border-top: 1px dashed rgba(148, 180, 255, 0.18);
  font-size: 11.5px;
  line-height: 1.75;
  color: var(--gl-ink-2);
}

.gl-scroll-cue {
  position: absolute;
  left: 50%;
  bottom: 26px;
  transform: translateX(-50%);
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10px;
  letter-spacing: 0.26em;
  color: var(--gl-muted);
  text-transform: uppercase;
  z-index: 2;
}
.gl-scroll-cue i {
  width: 1px;
  height: 34px;
  background: linear-gradient(180deg, rgba(243, 191, 92, 0.85), transparent);
  transform-origin: top center;
  animation: glCue 2.2s ease-in-out infinite;
}
@keyframes glCue {
  0% { transform: scaleY(0.2); opacity: 0.2; }
  50% { transform: scaleY(1); opacity: 1; }
  100% { transform: scaleY(0.2); opacity: 0.2; }
}

/* ---------- 滚动分镜 ---------- */
.gl-story { position: relative; }
.gl-chapter {
  min-height: 100svh;
  display: flex;
  align-items: center;
  padding: 110px 0 90px;
  position: relative;
  scroll-margin-top: 76px;
}
.gl-chapter::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background:
    radial-gradient(108% 116% at 0% 50%, rgba(4, 18, 40, 0.93) 0%, rgba(4, 18, 40, 0.8) 34%, rgba(4, 18, 40, 0.3) 60%, rgba(4, 18, 40, 0) 80%),
    linear-gradient(180deg, rgba(4, 18, 40, 0) 0%, rgba(4, 18, 40, 0.22) 100%);
}
.gl-chapter-inner {
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 28px;
}
.gl-chapter-copy,
.gl-demo-card { width: min(100%, 560px); }

.gl-step {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11.5px;
  letter-spacing: 0.22em;
  color: var(--gl-gold);
  text-transform: uppercase;
}
.gl-step span { color: var(--gl-ink-2); }
.gl-step i { width: 28px; height: 1px; background: rgba(243, 191, 92, 0.55); font-style: normal; }

.gl-chapter .gl-h2 { margin-top: 16px; }
.gl-chapter-lede {
  margin: 20px 0 0;
  font-size: 15.5px;
  line-height: 1.95;
  color: var(--gl-ink-2);
}
.gl-points {
  list-style: none;
  margin: 22px 0 0;
  padding: 0;
  display: grid;
  gap: 9px;
}
.gl-points li {
  position: relative;
  padding-left: 18px;
  font-size: 13.5px;
  line-height: 1.75;
  color: #b9cbe8;
}
.gl-points li::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0.62em;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--gl-gold);
  box-shadow: 0 0 10px rgba(243, 191, 92, 0.8);
}

/* 分镜演示卡 */
.gl-demo-card {
  padding: 20px 22px;
  border-radius: 18px;
  border: 1px solid var(--gl-line);
  background: rgba(7, 24, 52, 0.66);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  box-shadow: 0 26px 70px rgba(0, 0, 0, 0.38), inset 0 1px 0 rgba(255, 255, 255, 0.05);
}
.gl-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 11.5px;
  letter-spacing: 0.08em;
  color: var(--gl-muted);
}
.gl-tag {
  display: inline-flex;
  align-items: center;
  height: 22px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 10.5px;
  letter-spacing: 0.04em;
  color: #bcd2ff;
  border: 1px solid rgba(148, 180, 255, 0.28);
  background: rgba(74, 134, 255, 0.12);
}
.gl-tag--gold { color: #f6d58d; border-color: rgba(243, 191, 92, 0.35); background: rgba(243, 191, 92, 0.1); }
.gl-card-foot {
  margin: 14px 0 0;
  padding-top: 12px;
  border-top: 1px dashed rgba(148, 180, 255, 0.16);
  font-size: 11.5px;
  line-height: 1.75;
  color: var(--gl-muted);
}

/* 实体 chips */
.gl-ec-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.gl-ec {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 10px;
  border-radius: 8px;
  border: 1px solid color-mix(in srgb, var(--c) 45%, transparent);
  background: color-mix(in srgb, var(--c) 13%, transparent);
  font-size: 12.5px;
  color: #f0f5ff;
}
.gl-ec i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--c);
  box-shadow: 0 0 8px var(--c);
  flex: none;
}
.gl-ec em {
  font-style: normal;
  font-size: 10px;
  color: var(--c);
  opacity: 0.95;
  padding-left: 4px;
  border-left: 1px solid rgba(255, 255, 255, 0.16);
}

/* 三元组列表 */
.gl-triples { list-style: none; margin: 16px 0 0; padding: 0; display: grid; gap: 10px; }
.gl-triples li {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(148, 180, 255, 0.1);
  font-size: 13px;
}
.gl-triples b { font-weight: 500; color: #eef4ff; }
.gl-conf {
  margin-left: auto;
  font-style: normal;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11.5px;
  color: var(--gl-gold);
}

/* 证据句 */
.gl-ev-sentence {
  margin: 16px 0 0;
  padding: 14px 16px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  border-left: 2px solid var(--gl-orange);
  font-size: 13.5px;
  line-height: 1.9;
  color: var(--gl-ink-2);
}
.gl-ev-sentence mark {
  padding: 1px 4px;
  border-radius: 4px;
  background: rgba(255, 106, 61, 0.24);
  color: #ffd9c2;
  box-shadow: 0 0 0 1px rgba(255, 106, 61, 0.35) inset;
}
.gl-ev-meta { margin: 14px 0 0; display: grid; gap: 8px; }
.gl-ev-meta > div { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 10px; font-size: 12px; }
.gl-ev-meta dt { color: var(--gl-muted); }
.gl-ev-meta dd { margin: 0; color: var(--gl-ink-2); line-height: 1.65; }

/* 双语卡 */
.gl-bi-grid { display: grid; gap: 10px; margin-top: 16px; }
.gl-bi {
  padding: 12px 14px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(148, 180, 255, 0.1);
}
.gl-bi-tag { margin: 0; font-size: 10.5px; letter-spacing: 0.1em; color: var(--gl-muted); }
.gl-bi-triple {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0 0;
  font-size: 13px;
}
.gl-bi-triple b { font-weight: 500; color: #eef4ff; }
.gl-bi-triple span {
  padding: 1px 8px;
  border-radius: 999px;
  font-size: 11px;
  color: #ffd9c2;
  background: rgba(255, 106, 61, 0.18);
}
.gl-bi-sent { margin: 8px 0 0; font-size: 11.5px; color: var(--gl-muted); line-height: 1.65; }

/* 导出 */
.gl-fmt-row { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.gl-fmt-row span {
  padding: 5px 11px;
  border-radius: 8px;
  border: 1px solid rgba(148, 180, 255, 0.18);
  background: rgba(255, 255, 255, 0.04);
  font-size: 12px;
  color: var(--gl-ink-2);
}
.gl-fmt-row--tight { margin-top: 12px; gap: 6px; }
.gl-fmt-row--tight span { padding: 3px 8px; font-size: 11px; }

.gl-edit-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
  padding: 10px 12px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(148, 180, 255, 0.1);
  font-size: 12.5px;
  color: var(--gl-ink-2);
}
.gl-edit-tag {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 10.5px;
  color: #14110c;
  background: linear-gradient(120deg, #ff9a5c, #f3bf5c);
}
.gl-edit-row i { font-style: normal; color: var(--gl-gold); }
.gl-edit-row em { margin-left: auto; font-style: normal; font-size: 11px; color: var(--gl-muted); }

/* ---------- 通用深色区块 ---------- */
.gl-sec {
  position: relative;
  z-index: 2;
  padding: clamp(88px, 11vw, 150px) 0;
  background:
    radial-gradient(ellipse 55% 45% at 85% 8%, rgba(45, 100, 210, 0.16), transparent 65%),
    linear-gradient(180deg, #041228 0%, #051a36 55%, #041228 100%);
  scroll-margin-top: 76px;
}
.gl-bento-sec { border-top: 1px solid rgba(148, 180, 255, 0.08); }
.gl-sec-head { max-width: 760px; margin-bottom: clamp(38px, 5vw, 64px); }

/* Bento */
.gl-bento {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: 14px;
}
.gl-bcard {
  position: relative;
  overflow: hidden;
  padding: 26px 26px 24px;
  border-radius: 18px;
  border: 1px solid var(--gl-line);
  background: linear-gradient(160deg, rgba(12, 36, 74, 0.74), rgba(5, 20, 44, 0.78));
  transition: transform 0.35s cubic-bezier(0.2, 0.8, 0.2, 1), border-color 0.35s ease, box-shadow 0.35s ease;
}
.gl-bcard::before {
  content: '';
  position: absolute;
  inset: 0;
  background: radial-gradient(440px circle at var(--mx, 50%) var(--my, 0%), rgba(90, 140, 255, 0.16), transparent 58%);
  opacity: 0;
  transition: opacity 0.35s ease;
  pointer-events: none;
}
.gl-bcard:hover {
  transform: translateY(-4px);
  border-color: rgba(243, 191, 92, 0.32);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
}
.gl-bcard:hover::before { opacity: 1; }
.gl-bcard--rel { grid-column: span 7; }
.gl-bcard--ev { grid-column: span 5; }
.gl-bcard--sm { grid-column: span 3; }
.gl-bcard--half { grid-column: span 6; }
.gl-bcard-label {
  margin: 0;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10.5px;
  letter-spacing: 0.2em;
  text-transform: uppercase;
  color: var(--gl-gold);
}
.gl-bcard-title {
  margin: 12px 0 0;
  font-family: var(--font-serif);
  font-weight: 500;
  font-size: 21px;
  line-height: 1.35;
  color: #f4f8ff;
}
.gl-bcard-text {
  margin: 12px 0 0;
  font-size: 13px;
  line-height: 1.85;
  color: var(--gl-ink-2);
}
.gl-bcard-big {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px;
  margin: 14px 0 0;
}
.gl-bcard-big strong {
  font-family: var(--font-serif);
  font-weight: 500;
  font-size: 56px;
  line-height: 1;
  background: linear-gradient(180deg, #fff 15%, #ffd9a8 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.gl-bcard-big span { font-size: 13px; color: var(--gl-muted); margin-right: 8px; }
.gl-bcard-big i { width: 1px; height: 30px; background: var(--gl-line-strong); margin: 0 10px 0 4px; align-self: center; }

.gl-rel-cloud { margin-top: 20px; display: grid; gap: 12px; }
.gl-rel-group { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 0; }
.gl-rel-group em {
  flex: none;
  width: 100%;
  font-style: normal;
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--gl-muted);
  margin-bottom: 2px;
}
.gl-rel-group span {
  padding: 3px 9px;
  border-radius: 7px;
  font-size: 11.5px;
  color: var(--gl-ink-2);
  border: 1px solid rgba(148, 180, 255, 0.14);
  background: rgba(255, 255, 255, 0.035);
  transition: border-color 0.2s ease, color 0.2s ease;
}
.gl-bcard--rel:hover .gl-rel-group span { border-color: rgba(243, 191, 92, 0.28); }

.gl-ev-visual {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 20px;
  padding: 12px 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(148, 180, 255, 0.12);
  font-size: 12.5px;
}
.gl-ev-visual span { font-weight: 500; color: #eef4ff; }
.gl-ev-visual i {
  font-style: normal;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  color: #1b1006;
  background: linear-gradient(120deg, #ff9a5c, #f3bf5c);
}
.gl-ev-visual em {
  width: 100%;
  font-style: normal;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10.5px;
  color: var(--gl-muted);
}

.gl-lang-badges { display: flex; flex-wrap: wrap; gap: 6px; margin: 16px 0 0; }
.gl-lang-badges span {
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 11px;
  color: var(--gl-ink-2);
  border: 1px solid rgba(148, 180, 255, 0.18);
  background: rgba(255, 255, 255, 0.04);
}
.gl-lang-badges span:first-child { color: #14110c; background: linear-gradient(120deg, #ff9a5c, #f3bf5c); border-color: transparent; }

.gl-key-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 16px 0 0;
  font-size: 11px;
  color: var(--gl-muted);
}
.gl-key-hint kbd {
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 10.5px;
  padding: 2px 7px;
  border-radius: 5px;
  border: 1px solid rgba(148, 180, 255, 0.22);
  background: rgba(255, 255, 255, 0.05);
  color: var(--gl-ink-2);
}

.gl-search-mock {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 18px;
  padding: 9px 12px;
  border-radius: 10px;
  border: 1px solid rgba(148, 180, 255, 0.16);
  background: rgba(3, 14, 34, 0.55);
  font-size: 12px;
  color: var(--gl-ink-2);
}
.gl-search-mock i {
  width: 12px;
  height: 12px;
  border: 1.5px solid var(--gl-muted);
  border-radius: 50%;
  position: relative;
  flex: none;
}
.gl-search-mock i::after {
  content: '';
  position: absolute;
  right: -4px;
  bottom: -3px;
  width: 5px;
  height: 1.5px;
  background: var(--gl-muted);
  transform: rotate(45deg);
}
.gl-search-mock span { margin-left: auto; font-size: 10.5px; color: var(--gl-muted); }

.gl-privacy {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin: 18px 0 0;
  font-size: 12px;
  color: var(--gl-muted);
}
.gl-privacy strong {
  font-family: var(--font-serif);
  font-weight: 500;
  font-size: 34px;
  line-height: 1;
  color: var(--gl-gold);
}
.gl-privacy i { width: 1px; height: 14px; background: var(--gl-line-strong); align-self: center; }

/* ---------- 评测数字 ---------- */
.gl-numbers-sec {
  background:
    radial-gradient(ellipse 60% 50% at 20% 20%, rgba(243, 191, 92, 0.09), transparent 60%),
    linear-gradient(180deg, #041228 0%, #051a36 100%);
  border-top: 1px solid rgba(148, 180, 255, 0.08);
}
.gl-stats {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}
.gl-stat {
  padding: 24px 20px;
  border-radius: 16px;
  border: 1px solid var(--gl-line);
  background: linear-gradient(170deg, rgba(12, 36, 74, 0.62), rgba(5, 20, 44, 0.72));
}
.gl-stat-value {
  margin: 0;
  font-family: var(--font-serif);
  font-weight: 500;
  font-size: clamp(2rem, 3.4vw, 3rem);
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
  background: linear-gradient(180deg, #ffffff 20%, #b9d0ff 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.gl-stat-label { margin: 10px 0 0; font-size: 13px; color: var(--gl-ink); }
.gl-stat-note { margin: 6px 0 0; font-size: 11.5px; line-height: 1.65; color: var(--gl-muted); }
.gl-stat-foot {
  margin: 26px 0 0;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11.5px;
  line-height: 1.8;
  letter-spacing: 0.02em;
  color: var(--gl-muted);
}

/* ---------- 工作台预览 ---------- */
.gl-tabs {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 5px;
  border-radius: 999px;
  border: 1px solid var(--gl-line);
  background: rgba(6, 22, 48, 0.6);
  margin-bottom: 26px;
}
.gl-tab {
  height: 36px;
  padding: 0 18px;
  border: none;
  border-radius: 999px;
  background: transparent;
  font-family: inherit;
  font-size: 13px;
  color: var(--gl-muted);
  cursor: pointer;
  transition: color 0.25s ease, background 0.25s ease;
}
.gl-tab:hover { color: var(--gl-ink); }
.gl-tab.is-active {
  color: #14110c;
  background: linear-gradient(120deg, #ff9a5c, #f3bf5c);
  font-weight: 600;
}
.gl-window {
  border-radius: 16px;
  overflow: hidden;
  border: 1px solid var(--gl-line-strong);
  background: #06182f;
  box-shadow: 0 40px 100px rgba(0, 0, 0, 0.5), 0 0 0 1px rgba(255, 255, 255, 0.03);
}
.gl-window-bar {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(148, 180, 255, 0.12);
  background: rgba(8, 26, 56, 0.9);
}
.gl-dots { display: inline-flex; gap: 6px; }
.gl-dots i { width: 9px; height: 9px; border-radius: 50%; background: rgba(148, 180, 255, 0.28); }
.gl-dots i:first-child { background: #ff6a5c; }
.gl-dots i:nth-child(2) { background: #f3bf5c; }
.gl-dots i:last-child { background: #4fd08c; }
.gl-url {
  flex: 1;
  min-width: 0;
  padding: 5px 12px;
  border-radius: 7px;
  background: rgba(3, 14, 34, 0.65);
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11px;
  color: var(--gl-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.gl-window-tag {
  flex: none;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 10.5px;
  color: #8ff0bd;
  background: rgba(79, 208, 140, 0.12);
  border: 1px solid rgba(79, 208, 140, 0.25);
}
.gl-window-img { display: block; width: 100%; height: auto; aspect-ratio: 16 / 10; object-fit: cover; object-position: top center; background: #071a38; }
.gl-view-caption { margin: 16px 0 0; font-size: 13px; color: var(--gl-muted); }

.gl-fade-enter-active, .gl-fade-leave-active { transition: opacity 0.25s ease; }
.gl-fade-enter-from, .gl-fade-leave-to { opacity: 0; }

/* ---------- FAQ ---------- */
.gl-faq-sec { background: linear-gradient(180deg, #051a36 0%, #041228 100%); }
.gl-faq-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  gap: clamp(28px, 5vw, 80px);
  align-items: start;
}
.gl-faq-grid .gl-sec-head { margin-bottom: 0; position: sticky; top: 110px; }
.gl-faq-list { border-top: 1px solid var(--gl-line); }
.gl-faq-item { border-bottom: 1px solid var(--gl-line); }
.gl-faq-q {
  display: flex;
  align-items: center;
  gap: 14px;
  width: 100%;
  padding: 22px 2px;
  border: 0;
  background: transparent;
  color: var(--gl-ink);
  font-family: inherit;
  font-size: 15.5px;
  text-align: left;
  cursor: pointer;
}
.gl-faq-index {
  flex: none;
  font-family: var(--font-mono, ui-monospace, monospace);
  font-size: 11px;
  color: var(--gl-gold);
  letter-spacing: 0.08em;
}
.gl-faq-text { flex: 1; }
.gl-faq-mark {
  position: relative;
  flex: none;
  width: 16px;
  height: 16px;
}
.gl-faq-mark::before,
.gl-faq-mark::after {
  content: '';
  position: absolute;
  left: 0;
  top: 7px;
  width: 16px;
  height: 1.5px;
  background: var(--gl-ink-2);
  transition: transform 0.3s ease;
}
.gl-faq-mark::after { transform: rotate(90deg); }
.gl-faq-item.is-open .gl-faq-mark::after { transform: rotate(0deg); }
.gl-faq-item.is-open .gl-faq-mark::before,
.gl-faq-item.is-open .gl-faq-mark::after { background: var(--gl-gold); }
.gl-faq-a {
  display: grid;
  grid-template-rows: 0fr;
  transition: grid-template-rows 0.32s cubic-bezier(0.2, 0.8, 0.2, 1);
}
.gl-faq-item.is-open .gl-faq-a { grid-template-rows: 1fr; }
.gl-faq-a-inner { overflow: hidden; }
.gl-faq-a-inner p {
  margin: 0;
  padding: 0 30px 22px 40px;
  font-size: 13.5px;
  line-height: 1.9;
  color: var(--gl-ink-2);
}

/* ---------- CTA ---------- */
.gl-cta {
  position: relative;
  z-index: 2;
  overflow: hidden;
  padding: clamp(100px, 13vw, 170px) 0;
  text-align: center;
  scroll-margin-top: 76px;
  background:
    radial-gradient(ellipse 55% 60% at 50% 50%, rgba(255, 140, 70, 0.16), transparent 68%),
    radial-gradient(ellipse 50% 55% at 50% 50%, rgba(60, 120, 255, 0.12), transparent 70%),
    #041228;
  border-top: 1px solid rgba(148, 180, 255, 0.08);
}
.gl-cta-inner { display: flex; flex-direction: column; align-items: center; }
.gl-cta-title {
  margin: 8px 0 0;
  font-family: var(--font-serif);
  font-weight: 500;
  font-size: clamp(2.4rem, 5.6vw, 4.8rem);
  line-height: 1.12;
  color: #f6faff;
}
.gl-cta-sub { margin: 18px 0 34px; font-size: 14px; color: var(--gl-muted); letter-spacing: 0.04em; }
.gl-cta-leaf {
  position: absolute;
  color: var(--gl-gold);
  opacity: var(--o, 0.4);
  pointer-events: none;
  animation: glLeaf 9s ease-in-out infinite;
  animation-delay: var(--d, 0s);
  transform: rotate(var(--r, 0deg));
}
.gl-cta-leaf svg { display: block; width: 100%; height: auto; fill: currentColor; filter: drop-shadow(0 0 22px rgba(243, 191, 92, 0.5)); }
@keyframes glLeaf {
  0%, 100% { transform: translateY(0) rotate(var(--r, 0deg)); }
  50% { transform: translateY(-18px) rotate(calc(var(--r, 0deg) + 18deg)); }
}

/* ---------- 页脚 ---------- */
.gl-footer {
  position: relative;
  z-index: 2;
  background: #030d1f;
  border-top: 1px solid var(--gl-line);
  padding: 54px 0 28px;
}
.gl-footer-grid {
  display: flex;
  justify-content: space-between;
  gap: 40px;
  flex-wrap: wrap;
}
.gl-footer-brand { display: flex; align-items: center; gap: 16px; }
.gl-footer-logo { width: 64px; height: 64px; border-radius: 50%; flex: none; filter: drop-shadow(0 0 18px rgba(74, 134, 255, 0.35)); }
.gl-footer-school { margin: 0; font-family: var(--font-serif); font-size: 20px; letter-spacing: 0.08em; color: #f2f7ff; }
.gl-footer-en { margin: 4px 0 0; font-size: 10.5px; letter-spacing: 0.04em; color: var(--gl-muted); }
.gl-footer-motto { margin: 8px 0 0; font-size: 12px; color: var(--gl-ink-2); letter-spacing: 0.08em; }
.gl-footer-motto span { margin-left: 12px; color: var(--gl-muted); font-family: var(--font-mono, ui-monospace, monospace); font-size: 10.5px; }
.gl-footer-cols { display: flex; gap: clamp(36px, 6vw, 88px); }
.gl-footer-cols > div { display: flex; flex-direction: column; gap: 8px; }
.gl-fh { margin: 0 0 4px; font-size: 11px; letter-spacing: 0.18em; color: var(--gl-gold); text-transform: uppercase; }
.gl-footer-cols a,
.gl-footer-cols span { font-size: 12.5px; color: var(--gl-muted); text-decoration: none; transition: color 0.2s ease; }
.gl-footer-cols a:hover { color: var(--gl-ink); }
.gl-footer-bottom {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  margin-top: 42px;
  padding-top: 20px;
  border-top: 1px solid rgba(148, 180, 255, 0.1);
  font-size: 11px;
  color: var(--gl-muted);
}

/* ---------- 响应式 ---------- */
@media (max-width: 1120px) {
  .gl-float { display: none; }
  .gl-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .gl-bcard--rel { grid-column: span 12; }
  .gl-bcard--ev { grid-column: span 12; }
  .gl-bcard--sm { grid-column: span 6; }
  .gl-bcard--half { grid-column: span 6; }
}

@media (max-width: 900px) {
  .gl-links {
    position: absolute;
    top: calc(100% + 10px);
    left: clamp(14px, 3vw, 40px);
    right: clamp(14px, 3vw, 40px);
    flex-direction: column;
    align-items: stretch;
    gap: 2px;
    padding: 10px;
    border-radius: 16px;
    border: 1px solid var(--gl-line);
    background: rgba(5, 20, 44, 0.96);
    backdrop-filter: blur(20px);
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.5);
    display: none;
  }
  .gl-links.is-open { display: flex; }
  .gl-links a { padding: 12px 14px; font-size: 14.5px; border-radius: 10px; }
  .gl-links a::after { display: none; }
  .gl-links a:hover, .gl-links a.is-active { background: rgba(255, 255, 255, 0.06); }
  .gl-nav-cta { margin-left: auto; }
  .gl-menu-btn { display: inline-flex; }

  .gl-hero { padding-top: 116px; }
  .gl-chapter {
    padding: 90px 0 70px;
    background: linear-gradient(180deg, rgba(4, 18, 40, 0) 0%, rgba(4, 18, 40, 0.82) 16%, rgba(4, 18, 40, 0.94) 100%);
  }
  .gl-chapter-inner { gap: 22px; }
  .gl-faq-grid { grid-template-columns: minmax(0, 1fr); }
  .gl-faq-grid .gl-sec-head { position: static; }
}

@media (max-width: 640px) {
  .gl-brand-text small { display: none; }
  .gl-brand-text strong { font-size: 13px; }
  .gl-brand-logo { width: 32px; height: 32px; }
  .gl-nav { gap: 10px; height: 50px; }
  .gl-nav-cta { height: 32px; padding: 0 12px; font-size: 12px; }
  .gl-hero { padding: 104px 0 84px; }
  .gl-h1 { font-size: clamp(2.55rem, 12vw, 3.6rem); }
  .gl-eyebrow { font-size: 10px; letter-spacing: 0.1em; padding: 6px 12px; }
  .gl-hero-cta .gl-btn { flex: 1 1 auto; height: 46px; padding: 0 18px; font-size: 13.5px; }
  .gl-hero-chips { margin-top: 34px; }
  .gl-scroll-cue { display: none; }
  .gl-chapter { padding: 76px 0 58px; }
  .gl-demo-card { padding: 16px; border-radius: 14px; }
  .gl-ev-meta > div { grid-template-columns: 56px minmax(0, 1fr); }
  .gl-bcard { padding: 20px; }
  .gl-bcard--sm, .gl-bcard--half { grid-column: span 12; }
  .gl-bcard-big strong { font-size: 42px; }
  .gl-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .gl-stat:last-child { grid-column: span 2; }
  .gl-tabs { display: flex; border-radius: 16px; }
  .gl-tab { flex: 1 1 auto; padding: 0 10px; font-size: 12px; height: 34px; }
  .gl-window-bar { gap: 8px; padding: 10px; }
  .gl-window-tag { display: none; }
  .gl-faq-q { padding: 18px 2px; font-size: 14.5px; }
  .gl-faq-a-inner p { padding: 0 10px 18px 34px; }
  .gl-cta { padding: 84px 0; }
  .gl-footer-grid { flex-direction: column; gap: 30px; }
  .gl-footer-cols { gap: 36px; }
  .gl-float { display: none; }
}


/* ---------- 3.23.0 箭头：细线弯钩，hover 时轻轻滑出 ---------- */
.gl-nav-cta .arrow-nib,
.gl-btn .arrow-nib { margin-left: 2px; }
.gl-nav-cta:hover .arrow-nib--right,
.gl-btn:hover .arrow-nib--right { transform: translateX(4px); }
.gl-btn:hover .arrow-nib--down { transform: translateY(4px); }
.gl-card-foot .arrow-nib,
.gl-ev-meta dd .arrow-nib {
  margin: 0 2px;
  color: var(--gl-gold);
  opacity: 0.85;
  vertical-align: -0.12em;
}

/* ---------- 3.22.0 加一点流动的细节：进度线、跟随光、飘带、扫光 ---------- */
.gl-progress {
  position: fixed;
  left: 0;
  right: 0;
  top: 0;
  z-index: 60;
  height: 2px;
  pointer-events: none;
  background: rgba(148, 180, 255, 0.08);
}
.gl-progress i {
  display: block;
  height: 100%;
  transform-origin: left center;
  background: linear-gradient(90deg, #3f7dff, #f3bf5c 55%, #ff6a3d);
  box-shadow: 0 0 14px rgba(255, 106, 61, 0.75);
  will-change: transform;
}

/* 首屏：一团跟着指针走的暖光，像手电掠过星图 */
.gl-hero::after {
  content: '';
  position: absolute;
  inset: 0;
  z-index: 1;
  pointer-events: none;
  background: radial-gradient(420px circle at var(--hx, 30%) var(--hy, 40%), rgba(255, 138, 99, 0.16), transparent 68%);
  mix-blend-mode: screen;
  opacity: 0;
  transition: opacity 0.6s ease;
}
.gl-hero:hover::after { opacity: 1; }

/* 标题暖色渐变缓慢呼吸 */
.gl-grad {
  background-size: 220% 100% !important;
  animation: glGradFlow 7s ease-in-out infinite;
}
@keyframes glGradFlow {
  0%, 100% { background-position: 0% 50%; }
  50% { background-position: 100% 50%; }
}

/* 主按钮：hover 时一道高光从左边扫到右边 */
.gl-btn--primary { position: relative; overflow: hidden; }
.gl-btn { position: relative; overflow: hidden; -webkit-tap-highlight-color: transparent; }
/* 按下时先压下去再回弹，主按钮补一层从指尖扩散的暖光 */
.gl-btn::before {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: radial-gradient(130px circle at 50% 50%, rgba(255, 255, 255, 0.55), transparent 68%);
  opacity: 0;
  transition: opacity 0.16s ease;
  pointer-events: none;
}
.gl-btn:active { transform: translateY(1px) scale(0.955); transition-duration: 0.09s; }
.gl-btn--primary:active {
  box-shadow: 0 4px 14px rgba(255, 125, 65, 0.32), inset 0 0 0 1px rgba(255, 255, 255, 0.22);
  filter: brightness(0.94) saturate(1.06);
}
.gl-btn--primary:active::before { opacity: 0.75; }
.gl-btn--ghost:active { background: rgba(20, 52, 100, 0.8); border-color: rgba(243, 191, 92, 0.7); }
.gl-btn--primary::after {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: -60%;
  width: 45%;
  background: linear-gradient(100deg, transparent, rgba(255, 255, 255, 0.55), transparent);
  transform: skewX(-18deg);
  transition: left 0.7s cubic-bezier(0.22, 1, 0.36, 1);
  pointer-events: none;
}
.gl-btn--primary:hover::after { left: 130%; }

/* 二十八类关系飘带 */
.gl-ticker {
  position: relative;
  z-index: 2;
  overflow: hidden;
  padding: 20px 0;
  border-top: 1px solid var(--gl-line);
  border-bottom: 1px solid var(--gl-line);
  background: linear-gradient(90deg, transparent, rgba(8, 28, 60, 0.55) 20%, rgba(8, 28, 60, 0.55) 80%, transparent);
  mask-image: linear-gradient(90deg, transparent, #000 12%, #000 88%, transparent);
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 12%, #000 88%, transparent);
}
.gl-ticker-track {
  display: flex;
  width: max-content;
  animation: glTicker 46s linear infinite;
}
.gl-ticker:hover .gl-ticker-track { animation-play-state: paused; }
.gl-ticker-track span {
  display: inline-flex;
  align-items: center;
  gap: 26px;
  padding-right: 26px;
  font-family: var(--font-serif);
  font-size: 19px;
  letter-spacing: 0.14em;
  white-space: nowrap;
  color: rgba(198, 214, 241, 0.72);
}
.gl-ticker-track b {
  font-weight: 500;
  background: linear-gradient(100deg, #c6d6f1, #f3bf5c);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.gl-ticker-track i { font-style: normal; color: rgba(255, 106, 61, 0.7); }
@keyframes glTicker {
  from { transform: translateX(0); }
  to { transform: translateX(-50%); }
}

@media (prefers-reduced-motion: reduce) {
  .gl-float,
  .gl-cta-leaf,
  .gl-scroll-cue i,
  .gl-live-dot { animation: none; }
  .gl-btn, .gl-bcard, .gl-nav-cta { transition: none; }
  .gl-ticker-track { animation: none; }
  .gl-grad { animation: none; }
  .gl-hero::after { display: none; }
  .gl-btn--primary::after { display: none; }
  .gl-btn:hover .arrow-nib { transform: none; }
}
</style>
