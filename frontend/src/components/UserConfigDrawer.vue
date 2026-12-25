<template>
  <el-drawer
    :model-value="modelValue"
    :size="drawerSize"
    direction="rtl"
    :with-header="true"
    class="uc-drawer"
    @update:model-value="(v) => emit('update:modelValue', v)"
    @open="load"
  >
    <template #header>
      <div class="uc-head">
        <span class="uc-title">领域配置</span>
        <span class="uc-sub">添加用户词与自定义关系，让通用文本也能抽取</span>
      </div>
    </template>

    <div v-loading="loading" class="uc-body">
      <p v-if="error" class="uc-error">{{ error }}</p>
      <p v-if="notice" class="uc-notice">{{ notice }}</p>

      <section class="uc-section">
        <div class="uc-section-head">
          <div>
            <h3>快速体验</h3>
            <p>导入示例词与「喜爱」关系，并填入「猪猪侠爱吃棒棒糖」立即抽取</p>
          </div>
          <button class="uc-sample" type="button" :disabled="saving" @click="importSample">
            导入示例并体验
          </button>
        </div>
      </section>

      <section class="uc-section">
        <div class="uc-section-head">
          <div>
            <h3>用户词典</h3>
            <p>词条会同步注入分词器，2–32 字，不收通用动词与普通名词</p>
          </div>
          <button class="uc-add" type="button" @click="addTerm">+ 添加词条</button>
        </div>
        <div v-if="!config.custom_terms.length" class="uc-empty">暂无用户词，使用内置词包与构词规则</div>
        <div v-for="(term, i) in config.custom_terms" :key="'t' + i" class="uc-row">
          <input
            v-model="term.text"
            class="uc-input uc-term-text"
            type="text"
            placeholder="词条，如 猪猪侠"
            :aria-label="`第 ${i + 1} 个词条`"
          />
          <select v-model="term.type" class="uc-input uc-term-type" :aria-label="`第 ${i + 1} 个词条类型`">
            <option v-for="(meta, key) in ENTITY_TYPES" :key="key" :value="key">{{ meta.label }}</option>
          </select>
          <button class="uc-remove" type="button" :aria-label="`删除词条 ${term.text}`" @click="config.custom_terms.splice(i, 1)">删除</button>
        </div>
      </section>

      <section class="uc-section">
        <div class="uc-section-head">
          <div>
            <h3>自定义关系</h3>
            <p>定义关系类型、头尾实体类型与触发词，与内置 28 类平等参与抽取</p>
          </div>
          <button class="uc-add" type="button" @click="addRelation">+ 添加关系</button>
        </div>
        <div v-if="!config.custom_relations.length" class="uc-empty">暂无自定义关系，仅使用内置 28 类</div>
        <div v-for="(rel, i) in config.custom_relations" :key="'r' + i" class="uc-rel-card">
          <div class="uc-row">
            <input v-model="rel.key" class="uc-input uc-rel-key" type="text" placeholder="key，如 like" :aria-label="`第 ${i + 1} 个关系 key`" />
            <input v-model="rel.label" class="uc-input uc-rel-label" type="text" placeholder="名称，如 喜爱" :aria-label="`第 ${i + 1} 个关系名称`" />
            <button class="uc-remove" type="button" :aria-label="`删除关系 ${rel.label || rel.key}`" @click="config.custom_relations.splice(i, 1)">删除</button>
          </div>
          <div class="uc-types">
            <span class="uc-type-label">头实体</span>
            <label v-for="(meta, key) in ENTITY_TYPES" :key="'h' + key" class="uc-check">
              <input v-model="rel.head_types" type="checkbox" :value="key" /> {{ meta.label }}
            </label>
          </div>
          <div class="uc-types">
            <span class="uc-type-label">尾实体</span>
            <label v-for="(meta, key) in ENTITY_TYPES" :key="'t' + key" class="uc-check">
              <input v-model="rel.tail_types" type="checkbox" :value="key" /> {{ meta.label }}
            </label>
          </div>
          <div class="uc-row">
            <input
              :value="(rel.triggers || []).join('、')"
              class="uc-input"
              type="text"
              placeholder="触发词，用顿号或逗号分隔，如 爱吃、喜欢"
              :aria-label="`第 ${i + 1} 个关系触发词`"
              @input="rel.triggers = splitTriggers($event.target.value)"
            />
          </div>
        </div>
      </section>

      <section class="uc-section">
        <div class="uc-section-head">
          <div>
            <h3>内置领域包</h3>
            <p>各包平权、可自由叠加，不设主域</p>
          </div>
          <label class="uc-check uc-all-packs">
            <input v-model="allPacks" type="checkbox" /> 全部启用
          </label>
        </div>
        <div v-if="!allPacks" class="uc-packs">
          <label v-for="pack in packs" :key="pack.name" class="uc-check uc-pack">
            <input v-model="selectedPacks" type="checkbox" :value="pack.name" />
            {{ pack.name }}
            <em>{{ packTotal(pack) }} 词</em>
          </label>
        </div>
      </section>
    </div>

    <template #footer>
      <div class="uc-footer">
        <button class="uc-reset" type="button" :disabled="saving" @click="resetDefault">
          {{ resetArmed ? '再次点击确认清空' : '恢复默认' }}
        </button>
        <button class="uc-save" type="button" :disabled="saving || loading" @click="save">
          {{ saving ? '保存中…' : '保存并生效' }}
        </button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { getDomainPacks, getUserConfig, saveUserConfig } from '../api/client'

const ENTITY_TYPES = {
  PERSON: { label: '人物' },
  ORG: { label: '组织机构' },
  LOC: { label: '地理位置' },
  TIME: { label: '时间' },
  MONEY: { label: '金额' },
  PRODUCT: { label: '产品技术' },
  CONCEPT: { label: '概念' },
  ATTR: { label: '属性' },
}

const SAMPLE = {
  domain_packs: null,
  custom_terms: [
    { text: '猪猪侠', type: 'PERSON' },
    { text: '棒棒糖', type: 'PRODUCT' },
  ],
  custom_triggers: {},
  custom_relations: [
    {
      key: 'like',
      label: '喜爱',
      head_types: ['PERSON'],
      tail_types: ['PRODUCT'],
      triggers: ['爱吃', '喜欢', '喜爱'],
      description: '示例：人物对产品的喜爱关系',
    },
  ],
  domain_pack_data: {},
}

const EMPTY = {
  domain_packs: null,
  custom_terms: [],
  custom_triggers: {},
  custom_relations: [],
  domain_pack_data: {},
}

defineProps({
  modelValue: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue', 'saved', 'sample'])

const clone = (obj) => JSON.parse(JSON.stringify(obj))
const config = reactive(clone(EMPTY))
const packs = ref([])
const allPacks = ref(true)
const selectedPacks = ref([])
const drawerSize = ref(`${Math.min(600, window.innerWidth)}px`)
const onResize = () => { drawerSize.value = `${Math.min(600, window.innerWidth)}px` }
onMounted(() => window.addEventListener('resize', onResize))
onBeforeUnmount(() => window.removeEventListener('resize', onResize))

const loading = ref(false)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const resetArmed = ref(false)

const packTotal = (pack) => Object.values(pack.counts || {}).reduce((a, b) => a + b, 0)
const splitTriggers = (value) => value.split(/[,，、\s]+/).map((s) => s.trim()).filter(Boolean)

function applyConfig(raw) {
  Object.assign(config, clone(EMPTY), raw || {})
  config.custom_terms = (config.custom_terms || []).map((t) => ({ text: t.text, type: t.type }))
  config.custom_relations = (config.custom_relations || []).map((r) => ({
    key: r.key,
    label: r.label,
    head_types: [...(r.head_types || [])],
    tail_types: [...(r.tail_types || [])],
    triggers: [...(r.triggers || [])],
    description: r.description || '用户自定义关系类型',
  }))
  allPacks.value = config.domain_packs == null
  selectedPacks.value = config.domain_packs ? [...config.domain_packs] : packs.value.map((p) => p.name)
}

async function load() {
  loading.value = true
  error.value = ''
  notice.value = ''
  resetArmed.value = false
  try {
    const [cfg, catalog] = await Promise.all([getUserConfig(), getDomainPacks()])
    packs.value = catalog.packs || []
    applyConfig(cfg)
  } catch (err) {
    error.value = err?.message || '读取配置失败'
  } finally {
    loading.value = false
  }
}

async function importSample() {
  applyConfig(SAMPLE)
  error.value = ''
  notice.value = '已填入示例配置，正在保存并体验'
  await save({ silent: true })
  if (!error.value) emit('sample', '猪猪侠爱吃棒棒糖')
}

function addTerm() {
  config.custom_terms.push({ text: '', type: 'PERSON' })
}

function addRelation() {
  config.custom_relations.push({
    key: '', label: '', head_types: ['PERSON'], tail_types: ['PRODUCT'], triggers: [],
    description: '用户自定义关系类型',
  })
}

function payload() {
  return {
    ...clone(config),
    domain_packs: allPacks.value ? null : [...selectedPacks.value],
  }
}

async function save({ silent = false } = {}) {
  saving.value = true
  error.value = ''
  if (!silent) notice.value = ''
  resetArmed.value = false
  try {
    const saved = await saveUserConfig(payload())
    applyConfig(saved)
    notice.value = '配置已生效，正在重新抽取当前文本'
    if (!silent) emit('saved')
  } catch (err) {
    error.value = err?.message || '保存失败'
  } finally {
    saving.value = false
  }
}

async function resetDefault() {
  if (!resetArmed.value) {
    resetArmed.value = true
    return
  }
  saving.value = true
  error.value = ''
  try {
    const saved = await saveUserConfig(clone(EMPTY))
    applyConfig(saved)
    notice.value = '已恢复默认配置'
    emit('saved')
  } catch (err) {
    error.value = err?.message || '恢复默认失败'
  } finally {
    saving.value = false
    resetArmed.value = false
  }
}
</script>

<style scoped>
.uc-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
.uc-title { font-size: 16px; font-weight: 600; color: var(--ink); white-space: nowrap; flex: none; }
.uc-sub { font-size: 12px; color: var(--muted); }
.uc-body { padding: 0 6px 12px; }
.uc-error { font-size: 13px; color: var(--danger); background: var(--red-soft); padding: 8px 10px; border-radius: var(--r); }
.uc-notice { font-size: 13px; color: var(--ok); background: #e7f3ec; padding: 8px 10px; border-radius: var(--r); }
.uc-section { padding: 14px 0; border-top: 1px solid var(--line); }
.uc-section:first-child { border-top: 0; }
.uc-section-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
.uc-section-head h3 { margin: 0 0 3px; font-size: 13px; font-weight: 600; color: var(--ink); }
.uc-section-head p { margin: 0; font-size: 11px; line-height: 1.6; color: var(--muted); }
.uc-empty { font-size: 12px; color: var(--faint); padding: 6px 0; }
.uc-add, .uc-sample, .uc-remove, .uc-reset, .uc-save { font: inherit; cursor: pointer; border-radius: var(--r); }
.uc-add { font-size: 12px; padding: 4px 10px; flex: none; border: 1px solid var(--line-strong); background: var(--surface); color: var(--ink); }
.uc-add:hover { background: var(--tone-2); }
.uc-sample { font-size: 12px; padding: 5px 12px; flex: none; border: 1px solid var(--accent); background: var(--red-soft); color: var(--danger); }
.uc-sample:hover:not(:disabled) { background: var(--tone-3); }
.uc-row { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.uc-input { font: inherit; font-size: 12px; color: var(--ink); background: var(--surface); border: 1px solid var(--line-strong); border-radius: var(--r); padding: 6px 8px; min-width: 0; flex: 1; }
.uc-input:focus { outline: 2px solid var(--red-soft); outline-offset: 1px; border-color: var(--accent); }
.uc-term-text { flex: 2; }
.uc-term-type { flex: 1; }
.uc-rel-key { flex: 1; }
.uc-rel-label { flex: 1; }
.uc-remove { font-size: 12px; padding: 5px 8px; flex: none; border: 1px solid var(--line); background: none; color: var(--muted); }
.uc-remove:hover { color: var(--danger); border-color: var(--red); }
.uc-rel-card { background: var(--surface-2); border-radius: var(--r); padding: 10px 12px; margin-bottom: 10px; }
.uc-types { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin-bottom: 8px; }
.uc-type-label { font-size: 11px; color: var(--muted); width: 42px; flex: none; }
.uc-check { font-size: 12px; color: var(--ink-2); display: inline-flex; align-items: center; gap: 4px; cursor: pointer; }
.uc-all-packs { flex: none; }
.uc-packs { display: flex; flex-wrap: wrap; gap: 8px 16px; }
.uc-pack em { font-style: normal; font-size: 11px; color: var(--muted); }
.uc-footer { display: flex; justify-content: space-between; align-items: center; }
.uc-reset { font-size: 12px; padding: 6px 12px; border: 1px solid var(--line-strong); background: var(--surface); color: var(--muted); }
.uc-reset:hover:not(:disabled) { color: var(--danger); border-color: var(--red); }
.uc-save { font-size: 13px; padding: 7px 18px; border: 1px solid var(--accent); background: var(--accent); color: #fffdf6; }
.uc-save:hover:not(:disabled) { background: var(--brand-hover); border-color: var(--brand-hover); }
.uc-save:disabled { opacity: .55; cursor: default; }
</style>
