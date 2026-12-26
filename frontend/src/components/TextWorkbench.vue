<template>
  <div class="workbench">
    <div class="wb-head">
      <div class="panel-title">
        <span class="wb-title-label">文本输入</span>
        <small>贴一段文字，或递进来一个 .txt / .pdf / .docx</small>
      </div>
      <div class="wb-head-right">
        <span class="wb-count" :class="{ 'is-warn': charCount > 18000, 'is-typing': typing }">
          {{ charCount }}<i>/20000</i>
        </span>
        <button
          class="wb-clear"
          type="button"
          :disabled="!charCount"
          @click="clear"
        >清空</button>
      </div>
    </div>

    <div class="wb-samples">
      <span class="wb-label">试试</span>
      <button
        v-for="s in visibleSamples"
        :key="s.id"
        class="sample-chip"
        :class="{ 'is-active': activeSample === s.id }"
        type="button"
        :title="s.title"
        :aria-pressed="activeSample === s.id ? 'true' : 'false'"
        @click="applySample(s)"
      >
        {{ s.title }}
      </button>
    </div>

    <div class="wb-lang">
      <span class="wb-label">语言</span>
      <div class="wb-lang-switch" role="group" aria-label="选择抽取语言">
        <button
          v-for="opt in langOptions"
          :key="opt.value"
          class="wb-lang-btn"
          :class="{ 'is-active': languageValue === opt.value }"
          type="button"
          :aria-pressed="languageValue === opt.value ? 'true' : 'false'"
          @click="emit('update:languageValue', opt.value)"
        >{{ opt.label }}</button>
      </div>
      <span class="wb-lang-note">{{ languageNote }}</span>
    </div>

    <el-input
      v-model="text"
      class="wb-textarea"
      :class="{ 'is-typing': typing }"
      type="textarea"
      :rows="11"
      resize="none"
      maxlength="20000"
      aria-label="待分析的文本"
      placeholder="例如：9月5日，腾讯控股宣布以每股58美元的价格收购搜狗公司全部流通股，交易总金额约为35亿美元。搜狗公司成立于2004年，总部位于北京，创始人为王小川……"
      @input="bumpTyping"
      @keydown.ctrl.enter="submit"
      @keydown.meta.enter="submit"
    />

    <div class="wb-foot">
      <el-input
        v-model="title"
        class="wb-title"
        size="small"
        placeholder="记录标题（可选，默认截取正文）"
        aria-label="记录标题"
        clearable
      />

      <div class="wb-actions">
        <el-upload :auto-upload="false" :show-file-list="false" :on-change="onFile" accept=".txt,.md,.text,.pdf,.docx">
          <el-button class="wb-upload" :icon="Upload">上传</el-button>
        </el-upload>
        <el-button
          type="primary"
          class="wb-run"
          :icon="MagicStick"
          :loading="loading"
          @click="submit"
        >
          {{ loading ? '分析中…' : '开始抽取' }}
        </el-button>
      </div>
      <p class="wb-hint">Ctrl / ⌘ + Enter 快速抽取</p>
    </div>

    <el-collapse v-model="opened" class="wb-ability">
      <el-collapse-item name="ability">
        <template #title>
          <span class="wb-ability-title">
            <el-icon :size="12"><InfoFilled /></el-icon>
            识别能力 · {{ schema.entity_types?.length || 0 }} 类实体 / {{ schema.relation_types?.length || 0 }} 类关系
          </span>
        </template>
        <div class="ability-block">
          <div class="ability-label">实体类型</div>
          <div class="ability-tags">
            <span
              v-for="t in schema.entity_types || []"
              :key="t.key"
              class="ability-tag"
              :style="{ color: t.color, borderColor: t.color + '3d', background: t.color + '0f' }"
            >
              {{ t.label }}
            </span>
          </div>
        </div>
        <div class="ability-block">
          <div class="ability-label">关系类型</div>
          <div class="ability-tags">
            <span
              v-for="r in schema.relation_types || []"
              :key="r.key"
              class="ability-tag"
              :style="{ color: r.color, borderColor: r.color + '3d', background: r.color + '0f' }"
              :title="r.description"
            >
              {{ r.label }}
            </span>
          </div>
        </div>
        <p class="ability-note">
          {{ abilityNote }}
        </p>
      </el-collapse-item>
    </el-collapse>

  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { InfoFilled, MagicStick, Upload } from '@element-plus/icons-vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  titleValue: { type: String, default: '' },
  samples: { type: Array, default: () => [] },
  schema: { type: Object, default: () => ({}) },
  languageValue: { type: String, default: 'auto' },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits([
  'update:modelValue', 'update:titleValue',
  'update:languageValue', 'run', 'file', 'clear',
])

const langOptions = [
  { value: 'auto', label: '自动识别' },
  { value: 'zh', label: '中文' },
  { value: 'en', label: 'English' },
]
const languageNote = computed(() =>
  props.languageValue === 'auto'
    ? '看汉字与拉丁字母的比例自动挑引擎，结果会写明用了哪一种'
    : props.languageValue === 'en'
      ? '英文走 spaCy：认实体、拆句法，需模型在场'
      : '中文走自研词典与触发词，不靠任何模型',
)

// 英文示例内置：后端 /api/samples 只提供中文样例，英文模式用本地一组。
const enSamples = [
  {
    id: 'en-acquire', title: '科技公司收购',
    content: 'Apple acquired Sogou Inc. in 2021. Alphabet Inc. acquired Fitbit in 2020. Microsoft acquired GitHub in 2018.',
  },
  {
    id: 'en-people', title: '人物与任职',
    content: 'Jack Ma founded Alibaba in 1999. Sundar Pichai is the CEO of Google. Alibaba is headquartered in Hangzhou.',
  },
  {
    id: 'en-invest', title: '投资交易',
    content: 'Tencent invested in Epic Games. Google invested in Anthropic in 2023.',
  },
]
const visibleSamples = computed(() =>
  props.languageValue === 'en'
    ? enSamples
    : props.languageValue === 'auto'
      ? [...(props.samples || []), ...enSamples]
      : (props.samples || []),
)

const abilityNote = computed(() =>
  props.languageValue === 'auto'
    ? '自动识别看汉字与拉丁字母的占比（阈值 0.15），不调模型，结果可复现；判定细节随结果一起返回。也可以手动切到中文或 English 覆盖。'
    : props.languageValue === 'en'
      ? '英文借 spaCy 的 en_core_web_sm：NER 认实体，依存句法以动词为锚找主谓宾，再映射到与中文相同的 28 类关系。现成工具省了词典维护，代价是模型必须在场。'
      : '一条离线的流水线：词典 + 词法规则 + jieba 词性。先分句，再凭机构与地名后缀、人物上下文、职位线索认出实体，最后用触发词锚定句式模板。不依赖 BERT 一类模型，结果确定，也说得清。',
)

const opened = ref([])
const activeSample = ref('')

/* 键入时输入框亮一圈橘色呼吸光，停手 480ms 后缓缓退回，让打字有落笔感 */
const typing = ref(false)
let typingTimer = 0
function bumpTyping() {
  typing.value = true
  window.clearTimeout(typingTimer)
  typingTimer = window.setTimeout(() => {
    typing.value = false
  }, 480)
}
onBeforeUnmount(() => window.clearTimeout(typingTimer))

const text = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const title = computed({
  get: () => props.titleValue,
  set: (v) => emit('update:titleValue', v),
})

const charCount = computed(() => (props.modelValue || '').length)

function applySample(sample) {
  activeSample.value = sample.id
  emit('update:modelValue', sample.content)
  emit('update:titleValue', sample.title)
  emit('run')
}

function onFile(uploadFile) {
  const file = uploadFile?.raw
  if (!file) return
  const isText = /\.(txt|md|text|pdf|docx)$/i.test(file.name)
  if (!isText) {
    ElMessage.error('仅支持 .txt / .md / .text / .pdf / .docx 文件')
    return
  }
  if (file.size > 2 * 1024 * 1024) {
    ElMessage.error('文件不能超过 2 MB')
    return
  }
  emit('file', file)
}

function clear() {
  activeSample.value = ''
  emit('update:modelValue', '')
  emit('update:titleValue', '')
  emit('clear')
}

function submit() {
  if (props.loading) return
  if (!props.modelValue.trim()) {
    ElMessage.warning('请先输入或上传一段文本')
    return
  }
  emit('run')
}
</script>

<style scoped>
.workbench {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 11px 14px 10px;
  overflow: hidden;
}

.wb-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 22px;
  min-width: 0;
}

/* 左栏宽度由栅格分配，不等于视口宽度：标题不参与收缩，说明文字单独截断。
   否则中栏一窄，「文本输入」会被压成两行。 */
.wb-head .wb-title-label {
  flex: none;
  white-space: nowrap;
}

.wb-head .panel-title small {
  flex: 1 1 auto;
  min-width: 0;
}

.wb-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}

.wb-count {
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.2px;
  transition: color 0.22s var(--ease);
}

.wb-count i {
  font-style: normal;
  color: var(--muted);
}

.wb-count.is-warn {
  color: var(--warn);
}

.wb-count.is-typing {
  color: #ffb38f;
}

/* 清空移到标题行：不再紧贴主按钮，降低误点概率 */
.wb-clear {
  height: 22px;
  padding: 0 7px;
  font-family: inherit;
  font-size: 12px;
  color: var(--muted);
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--r-xs);
  cursor: pointer;
  transition: color var(--dur-press) var(--ease), background var(--dur-press) var(--ease), border-color var(--dur-press) var(--ease);
}

.wb-clear:active:not(:disabled) {
  transform: scale(0.93);
}

.wb-clear:hover:not(:disabled) {
  color: var(--danger);
  background: var(--brand-red-soft);
  border-color: rgba(255, 106, 61, 0.4);
}

.wb-clear:disabled {
  color: var(--faint);
  cursor: default;
}

/* ---------- 示例芯片 ---------- */
.sample-chip {
  height: 28px;
  padding: 0 12px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--ink-2);
  background: rgba(148, 180, 255, 0.07);
  border: 1px solid var(--line);
  border-radius: 999px;
  cursor: pointer;
  white-space: nowrap;
  transition: color var(--dur-color) var(--ease), border-color var(--dur-color) var(--ease), background var(--dur-color) var(--ease), box-shadow var(--dur-color) var(--ease), transform 0.16s var(--ease);
  -webkit-tap-highlight-color: transparent;
}
.sample-chip:active {
  transform: scale(0.94);
  transition-duration: 0.07s;
}
.sample-chip:hover {
  color: #f6d79a;
  border-color: rgba(243, 191, 92, 0.45);
  background: rgba(243, 191, 92, 0.1);
}
.sample-chip.is-active {
  color: #f8dcab;
  border-color: rgba(243, 191, 92, 0.6);
  background: rgba(243, 191, 92, 0.16);
  box-shadow: 0 0 16px -6px rgba(243, 191, 92, 0.55);
}

/* ---------- 示例 ---------- */
.wb-samples {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--line);
}

.wb-label {
  flex: none;
  font-size: 12.5px;
  color: var(--muted);
  margin-right: 3px;
}

/* 语言切换：两个小按钮，窄屏可整行折行 */
.wb-lang {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  padding: 7px 0 9px;
}
.wb-lang-switch {
  flex: none;
  display: inline-flex;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-sm);
  overflow: hidden;
}
.wb-lang-btn {
  height: 28px;
  padding: 0 13px;
  font-family: inherit;
  font-size: 12.5px;
  color: var(--muted);
  background: var(--surface-2);
  border: 0;
  cursor: pointer;
  transition: background var(--dur-press) var(--ease), color var(--dur-press) var(--ease);
}
.wb-lang-btn + .wb-lang-btn { border-left: 1px solid var(--line-strong); }
.wb-lang-btn:active {
  transform: scale(0.96);
  filter: brightness(0.92);
}
.wb-lang-btn:hover { color: var(--ink); }
.wb-lang-btn.is-active {
  color: #1a0c06;
  background: linear-gradient(120deg, #ff7a45, #f3bf5c);
  font-weight: 600;
}
.wb-lang-note {
  min-width: 0;
  font-size: 11.5px;
  color: var(--muted);
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

/* ---------- 输入区 ---------- */
.wb-textarea {
  flex: 1 1 auto;
  min-height: 150px;
  display: flex;
}

.wb-textarea :deep(.el-textarea__inner) {
  height: 100%;
  padding: 13px 14px;
  font-family: inherit;
  font-size: 14.5px;
  line-height: 1.95;
  letter-spacing: 0.01em;
  color: var(--ink);
  background: var(--surface);
  border-radius: var(--r-sm);
  box-shadow: 0 0 0 1px var(--line) inset;
  resize: none;
}

.wb-textarea :deep(.el-textarea__inner::placeholder) {
  color: var(--muted);
  font-size: 13.5px;
  line-height: 1.95;
}

/* 正在输入：内圈橘线 + 外圈柔光呼吸；停手后由 .is-typing 移除，自然回落 */
.wb-textarea.is-typing :deep(.el-textarea__inner) {
  background: rgba(8, 22, 48, 0.92);
  box-shadow: inset 0 0 0 1px rgba(255, 106, 61, 0.62), 0 0 0 3px rgba(255, 106, 61, 0.09),
    0 0 34px -10px rgba(255, 106, 61, 0.55);
}

.wb-textarea :deep(.el-textarea__inner:focus::placeholder) {
  opacity: 0.55;
  transition: opacity 0.2s ease;
}

.wb-textarea :deep(.el-textarea__inner::placeholder) {
  transition: opacity 0.2s ease;
}

/* ---------- 标题 + 操作：吸附在面板底部 ---------- */
.wb-foot {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: auto;
  padding-top: 2px;
}

.wb-title :deep(.el-input__wrapper) {
  border-radius: var(--r-sm);
  padding: 1px 10px;
}

.wb-title :deep(.el-input__inner) {
  font-size: 13px;
}

.wb-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.wb-actions :deep(.el-button) {
  height: 34px;
  padding: 0 13px;
  font-size: 13px;
}

.wb-actions :deep(.el-upload) {
  flex: none;
}

/* 主操作占满剩余宽度：整块都是热区，不会点空 */
.wb-run {
  flex: 1;
}

.wb-hint {
  margin: -2px 0 0;
  font-size: 11.5px;
  color: var(--muted);
  text-align: right;
}

/* ---------- 能力面板 ---------- */
.wb-ability {
  flex: none;
  border-top: 1px solid var(--line);
  border-bottom: none;
}

.wb-ability :deep(.el-collapse-item__header) {
  height: 32px;
  border-bottom: none;
  font-size: 12.5px;
  color: var(--muted);
  background: transparent;
}

.wb-ability :deep(.el-collapse-item__wrap) {
  border-bottom: none;
  background: transparent;
}

.wb-ability :deep(.el-collapse-item__content) {
  padding-bottom: 8px;
  max-height: 220px;
  overflow: auto;
}

.wb-ability-title {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.ability-block {
  margin-bottom: 9px;
}

.ability-label {
  font-size: 11.5px;
  color: var(--muted);
  letter-spacing: 0.8px;
  margin-bottom: 5px;
  text-transform: uppercase;
}

.ability-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.ability-tag {
  font-size: 12px;
  line-height: 1.65;
  padding: 1px 8px;
  border-radius: var(--r-xs);
  border: 1px solid transparent;
  cursor: default;
}

.ability-note {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.75;
  color: var(--muted);
}

/* 触摸目标：移动端把高频小控件提到 44px，桌面密集布局保持原样。
   时长与曲线仍由 :root 的 --dur-* / --ease 统一提供。 */
@media (max-width: 720px) {
  .wb-clear { min-height: 44px; padding: 0 8px; }
  .sample-chip { min-height: 44px; padding: 8px 12px; }
  .wb-upload { min-height: 44px; }
  /* 控件变高后头部要保住标题不折行：隐藏次要提示、标题单行 */
  .wb-head .panel-title { white-space: nowrap; }
  .wb-head .panel-title small { display: none; }
}
</style>
