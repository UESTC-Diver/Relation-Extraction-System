<template>
  <!-- 内页共用一片星轨底；首页自带 Three.js 夜空，不再叠一层 -->
  <SpaceBackdrop v-if="page !== 'landing'" />

  <!-- 页面转场：key 随路由变化，out-in 保证旧页淡出后新页才进场；
       wrapper 承担高度链，让工作台 .app 的 height:100% 仍然成立。 -->
  <Transition name="page" mode="out-in">
    <div :key="page" class="page-shell" :class="{ 'page-shell--app': page === 'app', 'is-arriving': arriving }">
      <LandingPage v-if="page === 'landing'" />

      <TheoryPage v-else-if="page === 'theory'" />

      <div v-else-if="page === 'missing'" class="missing" role="main">
    <p class="missing-code">404</p>
    <h1 class="missing-title">这一页，飘到轨道之外了。</h1>
    <p class="missing-note">链接可能少了一个字母。回首页看看这套系统，或者直接去工作台，贴一段文字试试。</p>
    <div class="missing-links">
      <a href="/">返回首页</a>
      <a href="/app">进入工作台</a>
    </div>
  </div>

  <div v-else class="app">
    <a class="skip-link" href="#result-panel">跳到抽取结果</a>

    <header class="appbar">
      <a class="appbar-brand" href="/" title="返回首页" aria-label="文本关系抽取系统，返回首页">
        <BrandMark class="appbar-logo" />
        <h1 class="appbar-name">文本关系抽取系统</h1>
        <span class="appbar-sub">电子科技大学 · UESTC</span>
      </a>

      <div class="appbar-right">
        <div class="appbar-metric">
          <b>{{ stats.records ?? 0 }}</b>
          <span>次抽取</span>
        </div>
        <i class="appbar-divider"></i>
        <div class="appbar-metric">
          <b>{{ stats.relations ?? 0 }}</b>
          <span>条三元组</span>
        </div>
        <button class="btn-quiet" type="button" @click="startNewInput" title="清空当前结果，展开输入框">
          <el-icon :size="13"><EditPen /></el-icon>
          新建输入
        </button>
        <button class="btn-quiet" type="button" @click="historyOpen = true">
          <el-icon :size="13"><Clock /></el-icon>
          历史记录
        </button>
        <a class="btn-quiet" href="/theory">
          <el-icon :size="13"><InfoFilled /></el-icon>
          原理说明
        </a>
      </div>
    </header>

    <main class="layout" :class="{ 'is-compact': compactActive }">
      <section v-if="compactActive && result" class="panel compact-panel" aria-label="当前文本摘要">
        <div class="cp-head">
          <span class="cp-label">当前文本</span>
          <button class="cp-toggle" type="button" @click="toggleCompact(false)" title="展开输入框（Ctrl/⌘ + E）">
            <el-icon :size="12"><ArrowRight /></el-icon>
          </button>
        </div>
        <div class="cp-title" :title="title || '未命名文本'">{{ title || '未命名文本' }}</div>
        <dl class="cp-meta">
          <div><dt>字数</dt><dd>{{ result.stats.char_count }}</dd></div>
          <div><dt>句子</dt><dd>{{ result.stats.sentence_count }}</dd></div>
          <div><dt>实体</dt><dd>{{ result.stats.entity_count }}</dd></div>
          <div><dt>关系</dt><dd>{{ result.stats.relation_count }}</dd></div>
        </dl>
        <button class="btn-quiet cp-edit" type="button" @click="toggleCompact(false)">
          <el-icon :size="13"><EditPen /></el-icon>
          编辑文本
        </button>
        <p v-if="activeRecordId" class="cp-saved">已存入历史 #{{ activeRecordId }}</p>
      </section>

      <section v-else class="panel input-panel">
        <TextWorkbench
          v-model="text"
          v-model:title-value="title"
          :samples="samples"
          :schema="schema"
          v-model:language-value="language"
          :loading="loading"
          @run="runExtract"
          @file="onFile"
          @clear="onClear"
        />
      </section>

      <section
        id="result-panel"
        class="panel result-panel"
        :aria-busy="loading ? 'true' : 'false'"
        tabindex="-1"
      >
        <!-- 新结果落纸：朱红扫光与首页「接口重跑」回显同源。
             key 随结果版本变化，重跑时元素重建即重播，动画不会叠加。 -->
        <div v-if="result" :key="resultVersion" class="result-scan" aria-hidden="true"></div>
        <div class="panel-head">
          <div class="panel-title">
            抽取结果
            <small v-if="result">
              {{ result.stats.char_count }} 字 · {{ result.stats.sentence_count }} 句 ·
              {{ result.stats.elapsed_ms }} ms
            </small>
            <small v-else-if="loading">正在分析…</small>
            <small v-else>等待输入文本</small>
          </div>

          <div class="head-right">
            <div
              v-if="result"
              ref="segmentedRef"
              class="segmented"
              role="tablist"
              aria-label="结果视图切换"
              @keydown="onTabKeydown"
            >
              <span
                class="seg-indicator"
                :class="{ 'is-ready': indicatorReady }"
                :style="indicatorStyle"
                aria-hidden="true"
              ></span>
              <button
                v-for="t in TABS"
                :id="'tab-' + t.name"
                :key="t.name"
                class="seg-item"
                :class="{ 'is-active': tab === t.name }"
                role="tab"
                type="button"
                :aria-selected="tab === t.name ? 'true' : 'false'"
                aria-controls="result-panel"
                :tabindex="tab === t.name ? 0 : -1"
                @click="selectTab(t.name)"
              >
                {{ t.label }}
                <span v-if="t.count !== undefined" class="seg-count">{{ t.count }}</span>
              </button>
            </div>

            <button
              v-if="text.trim()"
              class="btn-quiet"
              type="button"
              title="逐步查看分句、分词、实体与关系决策，定位失手步骤"
              @click="traceOpen = true"
            >
              分步追踪
            </button>

            <el-dropdown
              v-if="result"
              trigger="click"
              placement="bottom-end"
              popper-class="export-menu"
              @command="onExport"
            >
              <button class="btn-icon" type="button" title="导出当前结果" aria-label="导出当前结果">
                <el-icon :size="14"><Download /></el-icon>
              </button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="csv">
                    <span class="exp-label">三元组 CSV</span>
                    <span class="exp-hint">Excel / Neo4j 可直接导入</span>
                  </el-dropdown-item>
                  <el-dropdown-item command="json">
                    <span class="exp-label">完整 JSON</span>
                    <span class="exp-hint">实体 + 三元组 + 原文</span>
                  </el-dropdown-item>
                  <el-dropdown-item command="md" divided>
                    <span class="exp-label">分析报告 Markdown</span>
                    <span class="exp-hint">含统计、实体表、三元组表</span>
                  </el-dropdown-item>
                  <el-dropdown-item command="graphml" divided>
                    <span class="exp-label">关系图谱 GraphML</span>
                    <span class="exp-hint">Gephi / yEd / NetworkX 可直接打开</span>
                  </el-dropdown-item>
                  <el-dropdown-item command="cypher">
                    <span class="exp-label">Neo4j Cypher</span>
                    <span class="exp-hint">MERGE 语句，粘进 Neo4j Browser 即可导入</span>
                  </el-dropdown-item>
                  <el-dropdown-item command="png" divided :disabled="tab !== 'graph'">
                    <span class="exp-label">关系图谱 PNG</span>
                    <span class="exp-hint">{{ tab === 'graph' ? '当前视图直接导出' : '切到图谱页可导出' }}</span>
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>

          <div v-if="loading" class="load-bar" role="progressbar" aria-label="正在抽取关系"></div>
        </div>

        <p class="sr-only" aria-live="polite">{{ liveMessage }}</p>

        <div v-if="loadError" class="error-strip" role="alert">
          <el-icon :size="13"><WarningFilled /></el-icon>
          <span>{{ loadError }}</span>
          <button class="btn-quiet error-retry" type="button" @click="runExtract()">重试</button>
        </div>

        <div v-else-if="result && !activeRecordId" class="preview-strip">
          <el-icon :size="13"><InfoFilled /></el-icon>
          <span>示例预览 · <b>尚未存入历史</b>，刷新页面不会产生重复记录</span>
          <span class="strip-spacer"></span>
          <button class="btn-quiet strip-btn" type="button" :disabled="loading" @click="saveCurrent">
            存入历史
          </button>
        </div>

        <div v-if="showAutoTrace" class="auto-trace" role="region" aria-label="异常输入分步追踪">
          <div class="auto-trace-head">
            <div class="auto-trace-title">
              <b>未识别出关系 · 分步追踪</b>
              <span>已自动展开到断点，点开各步可看中间结果</span>
            </div>
            <span v-if="autoTraceLoading" class="auto-trace-loading">正在追踪…</span>
            <button class="btn-quiet auto-trace-close" type="button" @click="autoTraceCollapsed = true">收起</button>
          </div>
          <p v-if="autoTraceError" class="auto-trace-error">{{ autoTraceError }}</p>
          <TraceReport
            v-else-if="autoTrace"
            :data="autoTrace"
            :show-source="false"
            default-open="errors"
          />
        </div>

        <div v-if="loading && !result" class="result-skeleton" role="status" aria-label="正在抽取">
          <div class="sk-line sk-title"></div>
          <div class="sk-line"></div>
          <div class="sk-line sk-short"></div>
          <div class="sk-grid">
            <div class="sk-card"></div>
            <div class="sk-card"></div>
            <div class="sk-card"></div>
          </div>
          <p class="sk-hint">正在分句、识别实体并匹配关系…</p>
        </div>

        <div
          v-if="result"
          :key="resultVersion"
          class="result-body"
          :class="{ 'is-stale': loading }"
          role="tabpanel"
          :aria-labelledby="'tab-' + tab"
        >
          <div
            v-if="result.alternatives && result.alternatives.length"
            class="alt-strip"
            role="group"
            aria-label="候选解读"
          >
            <div class="alt-strip-head">
              <span class="alt-title">候选解读 <b>{{ result.alternatives.length }}</b></span>
              <span class="alt-sub">{{ result.alternatives_note }}</span>
            </div>
            <div class="alt-cards">
              <div
                v-for="alt in result.alternatives"
                :key="alt.id"
                class="alt-card"
                :class="{ 'is-primary': alt.primary }"
              >
                <div class="alt-card-top">
                  <span class="alt-label">{{ alt.label }}</span>
                  <span class="alt-conf">{{ Math.round(alt.confidence * 100) }}%</span>
                  <span v-if="alt.primary" class="alt-flag">主结果</span>
                </div>
                <div class="alt-rels">
                  <span v-for="r in alt.relations" :key="r.id" class="alt-rel">
                    {{ r.head }} —{{ r.relation_label || r.relation }}→ {{ r.tail }}
                  </span>
                </div>
                <div class="alt-note">{{ alt.note }}</div>
              </div>
            </div>
          </div>
          <EntityAnnotator
            v-if="tab === 'entities'"
            :result="result"
            :schema="schema"
            :link="link"
            @edit-entities="entityFixOpen = true"
          />
          <TripleTable
            v-else-if="tab === 'triples'"
            :relations="editableRelations"
            :schema="schema"
            :entity-filter="entityFilter"
            :sentences="result.sentences || []"
            :record-id="activeRecordId"
            :dirty="dirty"
            :saving="saving"
            :can-undo="undoStack.length > 0"
            :can-redo="redoStack.length > 0"
            @locate="onLocate"
            @clear-filter="entityFilter = null"
            @update:relations="onRelationsChange"
            @save="saveCorrections"
            @snapshot="saveAsSnapshot"
            @undo="undo"
            @redo="redo"
          />
          <RelationGraph
            v-else-if="tab === 'graph'"
            ref="graphRef"
            :relations="result.relations || []"
            :schema="schema"
            @focus-entity="onGraphFocus"
          />
          <StatsOverview
            v-else
            :result="result"
            :stats="stats"
            :schema="schema"
            @locate="onLocate"
          />
        </div>

        <div v-else class="hero">
          <svg class="hero-art" viewBox="0 0 240 112" fill="none" aria-hidden="true">
            <defs>
              <radialGradient id="ha-glow" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stop-color="#ff6a3d" stop-opacity="0.55" />
                <stop offset="100%" stop-color="#ff6a3d" stop-opacity="0" />
              </radialGradient>
            </defs>
            <circle cx="106" cy="42" r="20" fill="url(#ha-glow)" />
            <path d="M52 58 L96 42 M100 48 L156 64" stroke="#2c4d85" stroke-width="1.6" stroke-linecap="round" />
            <path d="M52 58 L156 64" stroke="#5f86c9" stroke-width="1.6" stroke-linecap="round" stroke-dasharray="4 6" />
            <circle cx="44" cy="60" r="13" fill="#0b2247" stroke="#4a7ad0" stroke-width="1.5" />
            <circle cx="44" cy="60" r="4" fill="#9fc0ff" />
            <circle cx="106" cy="42" r="16" fill="#0b2247" stroke="#ff8a63" stroke-width="1.6" />
            <circle cx="106" cy="42" r="5" fill="#ff6a3d" />
            <circle cx="164" cy="68" r="11" fill="#0b2247" stroke="#4a7ad0" stroke-width="1.5" />
            <circle cx="164" cy="68" r="3.6" fill="#9fc0ff" />
            <rect x="85" y="60" width="44" height="21" rx="10" fill="#0e2a55" stroke="#2f538c" />
            <text x="107" y="74.5" text-anchor="middle" font-size="11" fill="#f3bf5c">收购</text>
          </svg>

          <h2>把一段文字放进来，看名字之间怎样连成线</h2>
          <p class="hero-sub">
            左侧贴上正文，或丢一个 .txt / .pdf / .docx 进来。人物、机构、地点、时间……八类实体在原文里逐一亮起，
            关系沿着句子连成线，每一条都系回它出生的那一句 —— 像指出星座，而不是替你编一个故事。
          </p>

          <div class="hero-steps">
            <div class="step">
              <div>
                <b>落笔</b>
                <p>粘贴新闻段落，或上传 .txt / .pdf / .docx（UTF-8 / GBK 均可）</p>
              </div>
            </div>
            <div class="step">
              <div>
                <b>连线</b>
                <p>分句、认实体，再按触发词与句式模板把关系两两配对</p>
              </div>
            </div>
            <div class="step">
              <div>
                <b>回看</b>
                <p>实体高亮、三元组、关系图谱、统计洞察，四个视图彼此指路</p>
              </div>
            </div>
          </div>
        </div>
      </section>
    </main>

    <footer class="footer">
      <a href="/" class="footer-home"><ArrowNib dir="left" :size="13" /> 返回首页</a>
    </footer>

    <HistoryDrawer v-model="historyOpen" @load="onLoadRecord" />
    <TraceDrawer v-model="traceOpen" :text="text" />
    <EntityFixDialog
      v-model="entityFixOpen"
      :entities="result?.entities || []"
      :record-id="activeRecordId"
      :schema="schema"
      @saved="onLoadRecord"
    />
    </div>
    </div>
  </Transition>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  ArrowRight,
  Clock,
  Download,
  EditPen,
  InfoFilled,
  WarningFilled,
} from '@element-plus/icons-vue'
import * as api from './api/client'
import {
  download,
  buildCsv,
  buildJson,
  buildMarkdown,
  buildGraphml,
  buildCypher,
  safeFilename,
} from './utils/export'
import { syncEntities as buildSyncedEntities } from './utils/entities'
import { needsElementReload } from './utils/entry'
import LandingPage from './components/LandingPage.vue'
import BrandMark from './components/BrandMark.vue'
import ArrowNib from './components/ArrowNib.vue'
import SpaceBackdrop from './components/SpaceBackdrop.vue'

// 首页是默认入口，保持同步渲染，避免首屏闪烁。工作台组件拆成异步 chunk：
// 访问 / 不下载表格、统计与 ECharts；打开 /app 或切到对应页签时才加载，
// 已解析过的组件定义由 Vue 缓存，不会重复请求。
const TextWorkbench = defineAsyncComponent(() => import('./components/TextWorkbench.vue'))
const EntityAnnotator = defineAsyncComponent(() => import('./components/EntityAnnotator.vue'))
const TripleTable = defineAsyncComponent(() => import('./components/TripleTable.vue'))
const RelationGraph = defineAsyncComponent(() => import('./components/RelationGraph.vue'))
const StatsOverview = defineAsyncComponent(() => import('./components/StatsOverview.vue'))
const TheoryPage = defineAsyncComponent(() => import('./components/TheoryPage.vue'))
const HistoryDrawer = defineAsyncComponent(() => import('./components/HistoryDrawer.vue'))
const EntityFixDialog = defineAsyncComponent(() => import('./components/EntityFixDialog.vue'))
const TraceDrawer = defineAsyncComponent(() => import('./components/TraceDrawer.vue'))
import TraceReport from './components/TraceReport.vue'
// /theory 是原理说明整页：流水线图与 19 类关系例句都不需要组件库，
// 首页与工作台不为它付体积成本，只在访问该路由时才下载对应 chunk。

/**
 * 站点有三个入口：/ 落地页、/app 工作台、/theory 原理说明，其余是品牌 404。
 * 后端 SPA catch-all 会把任意路径回落到 index.html，所以直接用 pathname 判断即可。
 * 兼容旧链接：/#entities 这类锚点仍然直达工作台对应页签。
 */
function resolvePage() {
  const p = location.pathname.replace(/\/+$/, '') || '/'
  if (p === '/' || p === '/index.html') {
    return /^#(entities|triples|graph|stats)$/.test(location.hash) ? 'app' : 'landing'
  }
  if (p === '/theory' || p.startsWith('/theory/')) return 'theory'
  if (p === '/app' || p.startsWith('/app/')) return 'app'
  return 'missing'
}
const page = ref(resolvePage())

/* ---------- 步入工作台的转场 ----------
   /app 首次进入必须整页加载（Element Plus 未注册），因此没法靠 Vue 的
   <Transition> 做交接：改为离开前把首页压暗、放大、虚化 300ms，落地后
   工作台从下方轻托上来，中间由 sessionStorage 的一次性标记衔接。 */
const HANDOFF_KEY = 're.handoff'
const arriving = ref(false)
let handoffTimer = 0
let handoffInFlight = false

function handoffTo(target) {
  if (handoffInFlight) return
  handoffInFlight = true
  try {
    sessionStorage.setItem(HANDOFF_KEY, '1')
  } catch {
    /* 隐私模式下 sessionStorage 不可用，仍继续跳转 */
  }
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  if (reduce) {
    location.assign(target)
    return
  }
  document.documentElement.classList.add('is-handoff')
  handoffTimer = window.setTimeout(() => location.assign(target), 300)
}

/* SPA 共用一个 index.html，标题与 robots 必须跟着路由走：工作台和 404
   不该被搜索引擎当内容页收录，静态试用页则应当可以索引。 */
const PAGE_META = {
  landing: {
    title: '文本关系抽取系统 · 把每一条关系追溯到原文',
    description: '中英双引擎的文本关系抽取系统。中文用词典与规则模板，英文用 spaCy 依存句法；8 类实体、28 类关系，每条三元组都附带证据句、触发词与置信度。全程本机处理，效果可用金标准集复现。',
    robots: 'index, follow',
  },
  theory: {
    title: '原理说明 · 文本关系抽取系统',
    description: '一段新闻怎样被读成一张星图：从分句、词典、触发词到句式模板，每一步都留下原文坐标。',
    robots: 'index, follow',
  },
  app: {
    title: '工作台 · 文本关系抽取系统',
    description: '贴一段中英文进来，让名字亮起、关系连成线；每一条三元组都能点回原文那一句。',
    robots: 'noindex, nofollow',
  },
  missing: {
    title: '页面不存在 · 文本关系抽取系统',
    description: '该地址没有对应的页面。',
    robots: 'noindex, nofollow',
  },
}

function applyPageMeta() {
  const meta = PAGE_META[page.value] || PAGE_META.missing
  document.title = meta.title
  for (const [attr, value] of [['description', meta.description], ['robots', meta.robots]]) {
    const el = document.querySelector(`meta[name="${attr}"]`)
    if (el) el.setAttribute('content', value)
  }
}

/* 工作台的 el-* 组件只在首次加载 /app 时注册（见 main.js 的 needsElementPlus）。
   从首页 / 原理页经站内切页进入 /app 时组件库尚未注册，必须整页加载一次，
   判定规则见 utils/entry.js 的 needsElementReload。 */
function onPopstate() {
  const next = resolvePage()
  if (next === 'app' && needsElementReload(location.pathname, window.__RE_EP_READY)) {
    handoffTo(location.pathname + location.search + location.hash)
    return
  }
  page.value = next
  applyPageMeta()
  window.scrollTo({ top: 0 })
}

/* 站内链接默认整页 reload，页面转场根本看不到，也会丢掉工作台里正在处理的状态。
   用事件委托在 document 层拦一次：只接管同源、普通左键、无修饰键的页面跳转。
   锚点（#）、新窗口、下载、mailto 等一律放行，交给浏览器原生行为。 */
function onDocumentLinkClick(event) {
  if (event.defaultPrevented || event.button !== 0) return
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  const anchor = event.target.closest?.('a[href]')
  if (!anchor || anchor.target === '_blank' || anchor.hasAttribute('download')) return
  if (anchor.origin !== location.origin) return
  if (!anchor.pathname && !anchor.hash) return
  // 纯锚点（如同页 #method）不切页，保留平滑滚动
  if (!anchor.pathname || anchor.pathname === location.pathname) return
  event.preventDefault()
  const target = anchor.pathname + anchor.search + anchor.hash
  if (needsElementReload(anchor.pathname, window.__RE_EP_READY)) {
    handoffTo(target)
    return
  }
  if (location.pathname + location.search + location.hash !== target) {
    history.pushState({}, '', target)
  }
  page.value = resolvePage()
  applyPageMeta()
  window.scrollTo({ top: 0 })
}

const SPLIT_KEY = 're.splitPref'

const text = ref('')
const title = ref('')
const language = ref('auto')
const useLlm = ref(true)
const result = ref(null)
const loading = ref(false)
const tab = ref('entities')
const schema = ref({ entity_types: [], relation_types: [] })
const samples = ref([])
const stats = ref({})
const historyOpen = ref(false)
const traceOpen = ref(false)
const autoTrace = ref(null)
const autoTraceLoading = ref(false)
const autoTraceError = ref('')
const autoTraceCollapsed = ref(false)
let traceSeq = 0
const showAutoTrace = computed(
  () => !!result.value && (result.value.relations?.length || 0) === 0 && !autoTraceCollapsed.value,
)
const activeRecordId = ref(null)
const graphRef = ref(null)
const entityFixOpen = ref(false)

/* ---------- 人工校正闭环 ----------
   表格编辑的是 editableRelations；savedRelations 是最近一次保存后的基线，
   两者对比得出 dirty。undo / redo 存整份快照（单篇最多几十条，保留 50 步）。 */
const editableRelations = ref([])
const savedRelations = ref([])
const undoStack = ref([])
const redoStack = ref([])
const saving = ref(false)

const relationSignature = (list) =>
  JSON.stringify(
    (list || []).map((r) => [
      r.id || '', r.head, r.head_type, r.relation, r.tail, r.tail_type,
      r.evidence || '', r.trigger || '', r.confidence, r.sentence_index ?? 0,
      r.rule_base || '',
    ]),
  )

const dirty = computed(
  () => relationSignature(editableRelations.value) !== relationSignature(savedRelations.value),
)

function syncResultRelations(next) {
  if (!result.value) return
  const synced = buildSyncedEntities({
    text: result.value.text || '',
    entities: result.value.entities || [],
    sentences: result.value.sentences || [],
    relations: next,
    entityTypes: schema.value.entity_types || [],
  })
  result.value = {
    ...result.value,
    relations: next,
    entities: synced.entities,
    entity_type_counts: synced.entityTypeCounts,
    stats: {
      ...result.value.stats,
      relation_count: next.length,
      entity_count: synced.entityCount,
      unique_entity_count: synced.uniqueEntityCount,
    },
  }
}

function onRelationsChange(next) {
  undoStack.value.push(editableRelations.value.map((r) => ({ ...r })))
  if (undoStack.value.length > 50) undoStack.value.shift()
  redoStack.value = []
  editableRelations.value = next
  syncResultRelations(next)
}

function undo() {
  if (!undoStack.value.length) return
  redoStack.value.push(editableRelations.value.map((r) => ({ ...r })))
  const previous = undoStack.value.pop()
  editableRelations.value = previous
  syncResultRelations(previous)
  liveMessage.value = '已撤销上一步校正'
}

function redo() {
  if (!redoStack.value.length) return
  undoStack.value.push(editableRelations.value.map((r) => ({ ...r })))
  const next = redoStack.value.pop()
  editableRelations.value = next
  syncResultRelations(next)
  liveMessage.value = '已重做校正'
}

/** 与基线比较，给保存后的提示一个可核对的数字。 */
function relationDiff(before, after) {
  const key = (r) => `${r.head}|${r.head_type}|${r.relation}|${r.tail}|${r.tail_type}`
  const b = new Set(before.map(key))
  const a = new Set(after.map(key))
  return {
    added: after.filter((r) => !b.has(key(r))).length,
    removed: before.filter((r) => !a.has(key(r))).length,
  }
}

async function persistCorrections(forceNew = false) {
  if (!result.value || saving.value) return
  saving.value = true
  try {
    const relations = editableRelations.value.map((r) => ({ ...r }))
    const diff = relationDiff(savedRelations.value, relations)
    let recordId = forceNew ? null : activeRecordId.value
    const payload = {
      ...result.value,
      relations,
      stats: { ...result.value.stats, relation_count: relations.length },
    }
    if (recordId) {
      await api.saveRelations(recordId, relations, result.value.entities || [])
    } else {
      const res = await api.saveSnapshot(
        payload,
        forceNew && title.value ? `${title.value}（校正副本）` : title.value,
      )
      recordId = res.record_id
      activeRecordId.value = recordId
    }
    savedRelations.value = relations.map((r) => ({ ...r }))
    await refreshStats()
    syncShareUrl()
    const summary = `已保存：新增 ${diff.added} 条 · 删除 ${diff.removed} 条`
    ElMessage.success(forceNew ? `已另存为记录 #${recordId}，${summary}` : `${summary} · 记录 #${recordId}`)
    liveMessage.value = summary
  } catch (err) {
    ElMessage.error(`保存失败：${err.message}`)
  } finally {
    saving.value = false
  }
}

function saveCorrections() {
  return persistCorrections(false)
}

function saveAsSnapshot() {
  return persistCorrections(true)
}

/* ---------- 可分享的结果深链 ----------
   ?record=<id> 指向历史记录，?q=<实体> 带三元组筛选，页签仍用 #hash。
   replaceState 一律构造完整 pathname + search + hash，避免切页签时把 query 抹掉。 */
function syncShareUrl() {
  if (page.value !== 'app') return
  const url = new URL(location.href)
  if (activeRecordId.value != null) url.searchParams.set('record', String(activeRecordId.value))
  else url.searchParams.delete('record')
  if (entityFilter.value?.name) url.searchParams.set('q', entityFilter.value.name)
  else url.searchParams.delete('q')
  history.replaceState(null, '', url.pathname + url.search + url.hash)
}

/* ---------- 动效编排 ----------
   抽取完成是一次性、有因果的事件：结果容器入场与朱红扫光同时启动，
   容器内部（表格行 / 句子行 / 下拉项）一律不 stagger，切页签也不重播入场。
   resultVersion 只在拿到新结果时递增；重跑时 key 变化让扫光元素重建即重播，
   不叠加、不残留 timer，能扛住连续点击「开始抽取」。 */
const resultVersion = ref(0)
const segmentedRef = ref(null)
const indicatorStyle = ref({ transform: 'translateX(0px) scaleX(0)' })
const indicatorReady = ref(false)

function updateIndicator() {
  const el = segmentedRef.value?.querySelector('.seg-item.is-active')
  if (!el) {
    indicatorReady.value = false
    return
  }
  const x = el.offsetLeft + 8
  const w = Math.max(24, el.offsetWidth - 16)
  // 基准宽 100px，宽度差用 scaleX 表达：整条指示条只动 transform，不触发重排
  indicatorStyle.value = { transform: `translateX(${x}px) scaleX(${w / 100})` }
  indicatorReady.value = true
}

/* 左栏收窄只由用户主动触发（Ctrl/⌘ + E 或摘要卡的展开/收起按钮）。
   2.8.0 起不再在结果出现时自动收起——那会把「文本输入」框藏起来，
   新用户进来只会看到结果，找不到该在哪里输入。 */
const compact = ref(false)
const splitPref = ref(localStorage.getItem(SPLIT_KEY) || 'full')

/* 窄屏（≤1120px）走单列，收窄没有意义且会留下空白行，直接禁用 */
const isNarrow = ref(false)
const compactActive = computed(() => compact.value && !isNarrow.value)

/* 【创新点 1】跨视图穿透：一次点击即定位到证据句 / 下钻到实体 */
const link = ref(null)
const entityFilter = ref(null)
const liveMessage = ref('')
const loadError = ref('')

const TAB_NAMES = ['entities', 'triples', 'graph', 'stats']

const TABS = computed(() => {
  const s = result.value?.stats
  return [
    { name: 'entities', label: '实体标注', count: s ? s.entity_count : undefined },
    { name: 'triples', label: '关系三元组', count: s ? s.relation_count : undefined },
    { name: 'graph', label: '关系图谱' },
    { name: 'stats', label: '统计洞察' },
  ]
})

function tabFromHash() {
  const hash = (location.hash || '').replace(/^#/, '')
  return TAB_NAMES.includes(hash) ? hash : null
}

watch(tab, (value) => {
  const url = new URL(location.href)
  // 只改 hash 的写法会把 ?record= / ?q= 一起抹掉，必须拼回完整 URL
  if (url.hash.replace(/^#/, '') !== value) url.hash = value
  history.replaceState(null, '', url.pathname + url.search + url.hash)
})

watch(entityFilter, () => syncShareUrl())

/* ---------- 视图切换（WAI-ARIA tabs：方向键 + Home/End） ---------- */
function selectTab(name) {
  tab.value = name
  if (name !== 'triples') entityFilter.value = null
}

function onTabKeydown(event) {
  const keys = ['ArrowRight', 'ArrowLeft', 'Home', 'End']
  if (!keys.includes(event.key)) return
  event.preventDefault()
  const names = TABS.value.map((t) => t.name)
  const at = names.indexOf(tab.value)
  let next = at
  if (event.key === 'ArrowRight') next = (at + 1) % names.length
  if (event.key === 'ArrowLeft') next = (at - 1 + names.length) % names.length
  if (event.key === 'Home') next = 0
  if (event.key === 'End') next = names.length - 1
  selectTab(names[next])
  nextTick(() => document.getElementById('tab-' + names[next])?.focus())
}

/* ---------- 左栏配比 ---------- */
function toggleCompact(next) {
  compact.value = typeof next === 'boolean' ? next : !compact.value
  splitPref.value = compact.value ? 'compact' : 'full'
  try {
    localStorage.setItem(SPLIT_KEY, splitPref.value)
  } catch {
    /* 隐私模式写入失败不影响主流程 */
  }
}

/* ---------- 联动 ---------- */
/** 定位到某个句子的证据：切到实体标注并高亮该句 */
function onLocate(sentenceIndex) {
  if (sentenceIndex === null || sentenceIndex === undefined) return
  tab.value = 'entities'
  link.value = { kind: 'sentence', value: sentenceIndex, ts: Date.now() }
  liveMessage.value = `已定位到第 ${sentenceIndex + 1} 句`
}

/** 图谱点节点：下钻为「含该实体的三元组」 */
function onGraphFocus(payload) {
  if (!payload) return
  entityFilter.value = payload
  tab.value = 'triples'
  liveMessage.value = `已筛选含「${payload.name}」的三元组`
}

async function refreshStats() {
  try {
    stats.value = await api.getStats()
  } catch {
    /* 统计失败不打断主流程 */
  }
}

/* ---------- 在途抽取的竞态控制 ----------
   连续重抽、上传与清空都可能让旧请求晚于新请求返回。每条请求领一个序号，
   只有序号仍是最新的一条才允许写结果；新请求发起时直接 abort 上一条。 */
let extractSeq = 0
let extractController = null

function cancelPendingExtract() {
  extractSeq += 1
  if (extractController) {
    extractController.abort()
    extractController = null
  }
}

function applyResult(payload, recordId = null) {
  resultVersion.value += 1
  result.value = payload
  activeRecordId.value = recordId
  entityFilter.value = null
  link.value = null
  // 每次换结果都重置校正栈：编辑历史不能跨文档沿用
  editableRelations.value = (payload.relations || []).map((r) => ({ ...r }))
  savedRelations.value = editableRelations.value.map((r) => ({ ...r }))
  undoStack.value = []
  redoStack.value = []
  syncResultRelations(editableRelations.value)
  if ((payload.relations || []).length === 0 && text.value.trim()) loadAutoTrace(text.value)
  else resetAutoTrace()
  refreshStats()
  syncShareUrl()
  nextTick(updateIndicator)
}

function resetAutoTrace() {
  traceSeq += 1
  autoTrace.value = null
  autoTraceLoading.value = false
  autoTraceError.value = ''
  autoTraceCollapsed.value = false
}

/** 异常输入（规则 / AI 都没抽出关系）时自动拉一次分步追踪，直接展示断点。 */
async function loadAutoTrace(sourceText) {
  const seq = ++traceSeq
  autoTrace.value = null
  autoTraceError.value = ''
  autoTraceCollapsed.value = false
  autoTraceLoading.value = true
  try {
    const data = await api.traceText(sourceText)
    if (seq !== traceSeq) return
    autoTrace.value = data
  } catch (err) {
    if (seq !== traceSeq) return
    autoTraceError.value = err?.message || '分步追踪失败'
  } finally {
    if (seq === traceSeq) autoTraceLoading.value = false
  }
}

/**
 * 执行抽取。save=false 时只在内存中预览，不写历史记录 —— 页面初始化
 * 自动加载示例走的就是这条路，避免每次刷新都往库里塞一条重复数据。
 */
async function runExtract({ save = true } = {}) {
  if (!text.value.trim()) {
    ElMessage.warning('请先输入或上传一段文本')
    return
  }
  cancelPendingExtract()
  resetAutoTrace()
  const seq = extractSeq
  const controller = new AbortController()
  extractController = controller
  loading.value = true
  loadError.value = ''
  liveMessage.value = '正在抽取，请稍候'
  try {
    const res = await api.extractText(text.value, title.value, save, {
      signal: controller.signal,
      language: language.value,
      useLlm: useLlm.value,
    })
    if (seq !== extractSeq) return
    applyResult(res.result, res.record_id)
    const usedLang = res.result.language === 'en' ? 'English' : '中文'
    const langHint = language.value === 'auto' ? `（自动识别：${usedLang}）` : ''
    liveMessage.value =
      `抽取完成：${res.result.stats.entity_count} 个实体，${res.result.stats.relation_count} 条关系` + langHint
    if (save) {
      ElMessage.success(
        `已存入历史 #${res.record_id}：${res.result.stats.entity_count} 个实体，${res.result.stats.relation_count} 条关系` + langHint,
      )
    }
  } catch (err) {
    // 主动取消或被更新的请求取代，都不该弹错误、也不该覆盖已有结果
    if (controller.signal.aborted || seq !== extractSeq) return
    loadError.value = err.message
    liveMessage.value = `抽取失败：${err.message}`
  } finally {
    if (seq === extractSeq) {
      loading.value = false
      extractController = null
    }
  }
}

/** 保存当前结果快照（含未保存的人工校正），而不是重新跑一遍抽取。 */
async function saveCurrent() {
  if (!result.value) return
  loading.value = true
  try {
    const res = await api.saveSnapshot(result.value, title.value, 'text')
    activeRecordId.value = res.record_id
    savedRelations.value = editableRelations.value.map((r) => ({ ...r }))
    await refreshStats()
    syncShareUrl()
    ElMessage.success(`已存入历史 #${res.record_id}`)
    liveMessage.value = `已存入历史 #${res.record_id}`
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    loading.value = false
  }
}

const EXPORT_MIME = {
  csv: 'text/csv;charset=utf-8',
  json: 'application/json;charset=utf-8',
  md: 'text/markdown;charset=utf-8',
  graphml: 'application/graphml+xml;charset=utf-8',
  cypher: 'text/plain;charset=utf-8',
}

const EXPORT_BUILDERS = {
  csv: buildCsv,
  json: buildJson,
  md: buildMarkdown,
  graphml: buildGraphml,
  cypher: buildCypher,
}

/** 导出当前结果：CSV / JSON / Markdown / GraphML / Cypher 由工具模块生成，PNG 取自图表实例。 */
async function onExport(kind) {
  const data = result.value
  if (!data) return
  const meta = { title: title.value || '未命名文本', recordId: activeRecordId.value }

  try {
    if (kind === 'png') {
      const url = graphRef.value?.snapshot?.()
      if (!url) {
        ElMessage.warning('图谱尚未渲染完成，稍后再试')
        return
      }
      const a = document.createElement('a')
      a.href = url
      a.download = safeFilename(`${meta.title}-关系图谱`, 'png')
      a.click()
      ElMessage.success('图谱已导出')
      return
    }
    const file = EXPORT_BUILDERS[kind](data, meta)
    download(file.filename, file.content, EXPORT_MIME[kind])
    ElMessage.success(`已导出 ${file.filename}`)
  } catch (err) {
    ElMessage.error(`导出失败：${err.message}`)
  }
}

async function onFile(file) {
  cancelPendingExtract()
  const seq = extractSeq
  const controller = new AbortController()
  extractController = controller
  loading.value = true
  loadError.value = ''
  try {
    const res = await api.extractFile(file, true, {
      signal: controller.signal,
      language: language.value,
      useLlm: useLlm.value,
    })
    if (seq !== extractSeq) return
    text.value = res.result.text
    title.value = file.name.replace(/\.[^.]+$/, '')
    applyResult(res.result, res.record_id)
    ElMessage.success(`${file.name} 解析完成：${res.result.stats.relation_count} 条关系`)
  } catch (err) {
    if (controller.signal.aborted || seq !== extractSeq) return
    loadError.value = err.message
    ElMessage.error(err.message)
  } finally {
    if (seq === extractSeq) {
      loading.value = false
      extractController = null
    }
  }
}

function onClear() {
  cancelPendingExtract()
  resetAutoTrace()
  loading.value = false
  result.value = null
  activeRecordId.value = null
  entityFilter.value = null
  link.value = null
  loadError.value = ''
  editableRelations.value = []
  savedRelations.value = []
  undoStack.value = []
  redoStack.value = []
  syncShareUrl()
}

/** 顶栏「新建输入」：无论当前处于收窄态还是已有结果，都回到干净的输入框。
 *  这里必须自己清 text / title——onClear() 原本是给 TextWorkbench.clear() 兜尾的，
 *  它假定子组件已经 emit 过 update:modelValue，直接调用不会清掉文本。 */
function startNewInput() {
  text.value = ''
  title.value = ''
  onClear()
  compact.value = false
  splitPref.value = 'full'
  try {
    localStorage.setItem(SPLIT_KEY, 'full')
  } catch {
    /* 隐私模式写入失败不影响主流程 */
  }
  nextTick(() => document.querySelector('.wb-textarea textarea')?.focus())
}

function onLoadRecord(record) {
  if (!record) {
    if (!result.value) activeRecordId.value = null
    return
  }
  const relations = (record.relations || []).map((r) => ({
    ...r,
    relation_color: '',
  }))
  const relationTypeCounts = {}
  for (const r of relations) relationTypeCounts[r.relation] = (relationTypeCounts[r.relation] || 0) + 1

  const sentenceMap = new Map()
  for (const r of relations) {
    if (!sentenceMap.has(r.sentence_index)) sentenceMap.set(r.sentence_index, r.evidence || '')
  }
  const sentences = [...sentenceMap.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([index, textValue]) => ({ index, text: textValue }))

  text.value = record.text || ''
  title.value = record.title || ''
  applyResult(
    {
      text: record.text,
      entities: record.entities || [],
      relations,
      entity_type_counts: record.entity_type_counts || {},
      relation_type_counts: relationTypeCounts,
      sentences,
      stats: {
        char_count: record.char_count,
        sentence_count: record.sentence_count,
        entity_count: record.entity_count,
        relation_count: record.relation_count,
        elapsed_ms: record.elapsed_ms,
      },
    },
    record.id,
  )
}

/* 页签切换、结果刷新、数量角标变化后，指示条按真实 DOM 位置对齐 */
watch([tab, result], () => nextTick(updateIndicator))

function onGlobalKeydown(event) {
  const mod = event.metaKey || event.ctrlKey
  if (!mod || event.key.toLowerCase() !== 'e') return
  if (!result.value) return
  event.preventDefault()
  toggleCompact()
}

let narrowMq = null
function onNarrowChange(event) {
  isNarrow.value = event.matches
}

let appReady = false
let appStarting = false
/* 工作台初始化必须是可重入的：SPA 转场进来时 App.vue 不会重新 mount。
   全局监听只装一次；业务数据只在首次进入工作台时拉取。 */
async function ensureAppReady() {
  if (page.value !== 'app' || appReady || appStarting) return
  appStarting = true
  const hashTab = tabFromHash()
  if (hashTab) tab.value = hashTab
  window.addEventListener('keydown', onGlobalKeydown)
  window.addEventListener('resize', updateIndicator)

  narrowMq = window.matchMedia('(max-width: 1120px)')
  isNarrow.value = narrowMq.matches
  narrowMq.addEventListener('change', onNarrowChange)
  try {
    const [sampleList, schemaData, statData] = await Promise.all([
      api.getSamples(),
      api.getSchema(),
      api.getStats(),
    ])
    samples.value = sampleList
    schema.value = schemaData
    stats.value = statData

    appReady = true
  } catch (err) {
    loadError.value = `后端未连通：${err.message}`
    ElMessage.error(`后端未连通：${err.message}`)
  } finally {
    appStarting = false
  }
}

/* 不管是首次直达、站内点击还是浏览器前进后退，进入工作台都在转场落定后再初始化。 */
watch(
  page,
  async () => {
    applyPageMeta()
    await nextTick()
    // 首页、原理页与 404 不触碰业务接口：后端没启动时也不该在这些页面弹错误
    await ensureAppReady()
  },
  { immediate: true },
)

onMounted(() => {
  if (arriving.value === false) {
    try {
      if (sessionStorage.getItem(HANDOFF_KEY)) {
        sessionStorage.removeItem(HANDOFF_KEY)
        arriving.value = true
        window.setTimeout(() => {
          arriving.value = false
        }, 900)
      }
    } catch {
      /* 忽略隐私模式异常 */
    }
  }

  applyPageMeta()
  window.addEventListener('popstate', onPopstate)
  document.addEventListener('click', onDocumentLinkClick)
})

onBeforeUnmount(() => {
  window.clearTimeout(handoffTimer)
  window.removeEventListener('popstate', onPopstate)
  document.removeEventListener('click', onDocumentLinkClick)
  window.removeEventListener('keydown', onGlobalKeydown)
  window.removeEventListener('resize', updateIndicator)
  narrowMq?.removeEventListener('change', onNarrowChange)
})
</script>

<style scoped>
/* Element Plus 在 Vue 3 下把 el-dialog / el-drawer 渲染成 .app 的自定义元素占位符。
   SPA 转场后这些占位符的懒渲染 slot 会被提前填充，作为 flex 子项把 .layout 挤成 0。
   真正浮层 teleport 到 body，不受这里影响：让占位符脱离 flex 流即可。 */
.app > :is(el-dialog, el-drawer),
.app > :is(.history-drawer, .trace-drawer, .batch-dialog, .ev-dialog, .an-dialog, .rl-dialog, .ef-dialog, .review-dialog) {
  position: absolute;
  width: 0;
  height: 0;
  overflow: hidden;
  pointer-events: none;
}

/* ---------- 站点级：品牌回首页、页脚返回、404 ---------- */
.appbar-brand {
  color: inherit;
  text-decoration: none;
  border-radius: var(--r);
}
.appbar-brand:hover .appbar-name { color: #f3bf5c; }

@media (max-width: 900px) {
  .appbar-sub { display: none; }
}

.footer {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 16px;
}
.footer-home { display: inline-flex; align-items: center; gap: 5px; color: var(--muted); text-decoration: none; transition: color var(--dur-color) var(--ease); }
.footer-home:hover .arrow-nib--left { transform: translateX(-4px); }
.footer-home:hover { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }

.missing {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 16px;
  max-width: 720px;
  margin: 0 auto;
  padding: 48px 24px;
  background: transparent;
  color: var(--brand-ink);
}
.missing-code {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 104px;
  line-height: 1;
  font-weight: 500;
  letter-spacing: 0.04em;
  background: linear-gradient(120deg, #9fc0ff 0%, #f3bf5c 55%, #ff6a3d 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
  filter: drop-shadow(0 0 26px rgba(255, 106, 61, 0.28));
}
.missing-title { font-size: 30px; line-height: 1.3; font-weight: 500; margin: 0; letter-spacing: 0.02em; font-family: var(--font-serif); color: var(--ink); }
.missing-note { font-size: 16px; line-height: 1.8; color: var(--brand-ink-2); margin: 0; max-width: 520px; }
.missing-links { display: flex; gap: 12px; margin-top: 12px; flex-wrap: wrap; }
.missing-links a {
  padding: 10px 20px;
  font-size: 14px;
  font-weight: 500;
  text-decoration: none;
  border-radius: var(--r-pill);
  color: var(--ink);
  border: 1px solid var(--line-strong);
  background: rgba(148, 180, 255, 0.08);
  transition: border-color var(--dur-color) var(--ease), color var(--dur-color) var(--ease), box-shadow var(--dur-color) var(--ease);
}
.missing-links a:first-child {
  color: #1a0c06;
  font-weight: 600;
  border-color: transparent;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  box-shadow: 0 12px 30px -14px rgba(255, 106, 61, 0.8);
}
.missing-links a:hover { border-color: rgba(243, 191, 92, 0.55); box-shadow: 0 0 20px -6px rgba(243, 191, 92, 0.4); }

.head-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

.result-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  padding: 12px 16px 16px;
  overflow: hidden;
}

/* ---------- 异常输入自动展开的分步追踪 ---------- */
.auto-trace {
  flex: none;
  margin: 10px 16px 0;
  padding: 10px 12px;
  max-height: 300px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--r);
  background: var(--surface-2);
}
.auto-trace-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.auto-trace-title {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
  flex: 1;
}
.auto-trace-title b { font-size: 12px; color: var(--accent); }
.auto-trace-title span { font-size: 11px; color: var(--muted); }
.auto-trace-loading { font-size: 11px; color: var(--muted); flex: none; }
.auto-trace-close { flex: none; }
.auto-trace-error { margin: 0; font-size: 12px; color: var(--danger); }

/* ---------- 候选解读（代词歧义）：多结果并列 + 置信度 ---------- */
.alt-strip {
  flex: none;
  margin-bottom: 10px;
}
.alt-strip-head {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 6px;
}
.alt-title {
  font-size: 12px;
  letter-spacing: 0.04em;
  color: var(--ink-2);
}
.alt-title b {
  color: var(--accent);
}
.alt-sub {
  font-size: 11px;
  color: var(--muted);
}
.alt-cards {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.alt-card {
  flex: 1 1 260px;
  min-width: 220px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(148, 180, 255, 0.05);
}
.alt-card.is-primary {
  border-color: rgba(255, 106, 61, 0.4);
  background: rgba(255, 106, 61, 0.08);
  box-shadow: inset 0 0 0 1px rgba(255, 106, 61, 0.12);
}
.alt-card-top {
  display: flex;
  align-items: center;
  gap: 6px;
}
.alt-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink);
}
.alt-conf {
  margin-left: auto;
  font-size: 12px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--accent);
}
.alt-flag {
  padding: 1px 6px;
  border-radius: 999px;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  color: #1a0c06;
  font-size: 10px;
  font-weight: 600;
}
.alt-rels {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  margin-top: 4px;
}
.alt-rel {
  padding: 2px 6px;
  border-radius: 6px;
  background: rgba(148, 180, 255, 0.1);
  color: var(--ink-2);
  font-size: 11px;
}
.alt-note {
  margin-top: 4px;
  font-size: 10.5px;
  color: var(--muted);
}

/* ---------- 加载 / 错误 / 预览条 ---------- */
.error-strip {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  font-size: 12px;
  color: var(--danger);
  background: var(--brand-red-soft);
}

.error-strip span {
  flex: 1;
  min-width: 0;
}

.error-retry {
  height: 24px;
  padding: 0 12px;
  font-size: 12px;
}

.strip-btn {
  height: 24px;
  padding: 0 12px;
  font-size: 12px;
  color: var(--ink);
  background: rgba(243, 191, 92, 0.14);
  border: 1px solid rgba(243, 191, 92, 0.35);
}
.strip-btn:hover {
  background: rgba(243, 191, 92, 0.24);
  color: #1a0c06;
}

/* ---------- 收窄后的摘要条【创新点 2】 ---------- */
.compact-panel {
  align-self: start;
  gap: 0;
  padding: 12px 16px 16px;
  overflow: auto;
}

.cp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.cp-label {
  font-size: 12px;
  letter-spacing: 0.8px;
  text-transform: uppercase;
  color: var(--muted);
}

.cp-toggle {
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  padding: 0;
  color: var(--muted);
  background: transparent;
  border: none;
  border-radius: var(--r-xs);
  cursor: pointer;
  transition: background var(--dur-color) var(--ease), color var(--dur-color) var(--ease);
}

.cp-toggle:hover {
  background: var(--surface-3);
  color: var(--ink);
}

.cp-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.5;
  color: var(--ink);
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.cp-meta {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1px;
  margin: 12px 0 12px;
  background: var(--line);
  border-radius: var(--r-sm);
  overflow: hidden;
}

.cp-meta > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  background: var(--surface-2);
}

.cp-meta dt {
  font-size: 12px;
  color: var(--muted);
}

.cp-meta dd {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}


.cp-edit {
  width: 100%;
  justify-content: center;
  margin-bottom: 8px;
}

.cp-saved {
  margin: 4px 0 0;
  font-size: 12px;
  text-align: center;
  color: var(--muted);
}

/* ---------- 空状态 ---------- */
.hero {
  flex: 1;
  min-height: 0;
  overflow: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 32px 32px 40px;
}

.hero-art {
  width: 240px;
  height: 112px;
  margin-bottom: 20px;
}

.hero h2 {
  margin: 0;
  font-family: var(--font-serif);
  font-size: 23px;
  font-weight: 500;
  line-height: 1.4;
  color: var(--ink);
  letter-spacing: 0.03em;
  text-shadow: 0 0 36px rgba(74, 134, 255, 0.25);
}

.hero-sub {
  margin: 14px 0 0;
  max-width: 560px;
  font-size: 15px;
  line-height: 1.85;
  color: var(--ink-2);
}

.hero-sub b {
  color: var(--ink);
  font-weight: 600;
}

.hero-steps {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-top: 26px;
  width: 100%;
  max-width: 660px;
}

.step {
  display: flex;
  gap: 12px;
  text-align: left;
  padding: 12px 16px;
  border-radius: var(--r);
  background: var(--tone-1);
}

.step b {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}

.step p {
  margin: 5px 0 0;
  font-size: 13px;
  line-height: 1.65;
  color: var(--ink-2);
}

@media (max-width: 1120px) {
  .result-panel {
    min-height: 560px;
  }
}

@media (max-width: 860px) {
  .panel-head {
    flex-wrap: wrap;
  }
  .hero {
    padding: 24px 16px 32px;
  }
}

@media (max-width: 720px) {
  /* 四个页签加导出按钮在 390px 下有 500+px，独占一行并允许横向滚动，
     不让结果栏把整页撑宽。指示条仍按 offsetLeft 在滚动容器内定位。 */
  .head-right {
    flex-wrap: wrap;
    width: 100%;
  }
  .segmented {
    max-width: 100%;
    overflow-x: auto;
    overflow-y: hidden;
  }
  .seg-item {
    min-height: 44px;
  }
}
</style>
