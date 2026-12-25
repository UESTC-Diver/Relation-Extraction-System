<template>
  <el-drawer
    :model-value="modelValue"
    size="600px"
    direction="rtl"
    :with-header="true"
    class="trace-drawer"
    @update:model-value="(v) => emit('update:modelValue', v)"
    @open="run"
  >
    <template #header>
      <div class="td-head">
        <span class="td-title">分步追踪</span>
        <span class="td-sub">逐级查看中间结果，定位失手的那一步</span>
      </div>
    </template>

    <div v-loading="loading" class="td-body">
      <p v-if="error" class="td-error">{{ error }}</p>

      <template v-if="data">
        <div class="td-source">
          <div class="td-source-label">输入文本</div>
          <p>{{ data.text }}</p>
          <div class="td-packs">
            活动领域包：{{ (data.active_packs || []).join('、') || '无' }}
            <span class="td-sep">·</span>
            最终 {{ data.result?.relations?.length || 0 }} 条三元组
          </div>
        </div>

        <div class="td-steps">
          <section
            v-for="stage in data.stages"
            :key="stage.key"
            class="td-step"
            :class="`is-${stage.status}`"
          >
            <button class="td-step-head" type="button" @click="toggle(stage.key)">
              <span class="td-status">{{ statusText(stage.status) }}</span>
              <span class="td-step-title">{{ stage.title }}</span>
              <span class="td-step-summary">{{ stage.summary }}</span>
              <span class="td-caret" aria-hidden="true">{{ opened[stage.key] ? '−' : '+' }}</span>
            </button>
            <div v-if="opened[stage.key]" class="td-step-body">
              <p v-if="stage.note" class="td-note">{{ stage.note }}</p>
              <div v-if="stage.key === 'tokens'" class="td-tokens">
                <span v-for="(t, i) in stage.data" :key="i" class="td-token">
                  {{ t.text }}<em>/{{ t.flag }}</em>
                </span>
              </div>
              <div v-else-if="stage.key === 'entities'" class="td-groups">
                <div v-for="(list, label) in stage.data.candidates" :key="label" class="td-group">
                  <span class="td-group-label">{{ label }}</span>
                  <span v-if="!list.length" class="td-empty">—</span>
                  <span v-for="(e, i) in list" :key="i" class="td-chip">
                    {{ e.text }}<em>{{ e.type }}</em>
                  </span>
                </div>
                <div class="td-group">
                  <span class="td-group-label">最终保留</span>
                  <span v-if="!stage.data.accepted.length" class="td-empty">无</span>
                  <span v-for="(e, i) in stage.data.accepted" :key="i" class="td-chip is-kept">
                    {{ e.text }}<em>{{ e.type }}</em>
                  </span>
                </div>
              </div>
              <div v-else-if="stage.key === 'dedupe'" class="td-triples">
                <div v-if="!stage.data.final.length" class="td-empty">无输出</div>
                <div v-for="(r, i) in stage.data.final" :key="i" class="td-triple">
                  {{ r.head }} <span>—{{ r.relation }}→</span> {{ r.tail }}
                  <em>{{ r.trigger }} · {{ r.confidence }}</em>
                </div>
              </div>
              <div v-else-if="Array.isArray(stage.data) && stage.data.length" class="td-triples">
                <div v-for="(r, i) in stage.data" :key="i" class="td-triple">
                  <template v-if="r.head">
                    {{ r.head }} <span>—{{ r.relation }}→</span> {{ r.tail }}
                    <em>{{ r.trigger }}</em>
                  </template>
                  <template v-else>
                    {{ r.text }} → {{ (r.resolved || []).join(' / ') || '无回指' }}
                  </template>
                </div>
              </div>
              <div v-else class="td-empty">无命中</div>
            </div>
          </section>
        </div>
      </template>
    </div>

    <template #footer>
      <div class="td-footer">
        <button class="td-rerun" type="button" :disabled="loading || !text.trim()" @click="run">
          重新追踪
        </button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { traceText } from '../api/client'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  text: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const loading = ref(false)
const error = ref('')
const data = ref(null)
const opened = reactive({
  sentences: false,
  tokens: true,
  entities: true,
  pronouns: false,
  templates: false,
  triggers: true,
  dedupe: true,
})

const statusText = (s) => ({ ok: '正常', warn: '提示', error: '断点' }[s] || s)
const toggle = (key) => { opened[key] = !opened[key] }

async function run() {
  if (!props.text.trim()) {
    data.value = null
    error.value = '请先在左侧输入文本'
    return
  }
  loading.value = true
  error.value = ''
  try {
    data.value = await traceText(props.text)
  } catch (err) {
    error.value = err?.message || '追踪失败'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.td-head { display: flex; align-items: baseline; gap: 10px; }
.td-title { font-size: 16px; font-weight: 600; color: var(--ink); }
.td-sub { font-size: 12px; color: var(--muted); }
.td-body { padding: 0 6px 12px; }
.td-error { font-size: 13px; color: var(--danger); background: var(--red-soft); padding: 8px 10px; border-radius: var(--r); }
.td-source { background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--r); padding: 12px 14px; margin-bottom: 16px; }
.td-source-label { font-size: 11px; letter-spacing: .08em; color: var(--muted); margin-bottom: 6px; }
.td-source p { margin: 0 0 8px; font-size: 13px; line-height: 1.7; color: var(--ink); }
.td-packs { font-size: 11px; color: var(--muted); }
.td-sep { margin: 0 6px; }
.td-steps { display: flex; flex-direction: column; gap: 8px; }
.td-step { border: 1px solid var(--line); border-radius: var(--r); background: var(--surface); }
.td-step.is-error { border-color: var(--red); }
.td-step.is-warn { border-color: var(--warn); }
.td-step-head { display: flex; align-items: center; gap: 8px; width: 100%; padding: 10px 12px; background: none; border: 0; text-align: left; cursor: pointer; font: inherit; }
.td-status { font-size: 11px; padding: 2px 6px; border-radius: var(--r-pill); background: var(--tone-2); color: var(--muted); flex: none; }
.td-step.is-ok .td-status { color: var(--ok); background: #e7f3ec; }
.td-step.is-warn .td-status { color: var(--warn); background: #fbf0e1; }
.td-step.is-error .td-status { color: var(--danger); background: var(--red-soft); }
.td-step-title { font-size: 13px; font-weight: 600; color: var(--ink); flex: none; }
.td-step-summary { font-size: 12px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.td-caret { font-size: 14px; color: var(--muted); flex: none; }
.td-step-body { padding: 0 12px 12px; border-top: 1px solid var(--line); }
.td-note { font-size: 12px; line-height: 1.7; color: var(--muted); margin: 10px 0; }
.td-tokens { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 10px; }
.td-token { font-size: 12px; padding: 3px 7px; background: var(--tone-2); border-radius: var(--r); color: var(--ink); }
.td-token em { font-style: normal; color: var(--muted); margin-left: 2px; font-size: 11px; }
.td-groups { display: flex; flex-direction: column; gap: 6px; margin-top: 10px; }
.td-group { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.td-group-label { font-size: 11px; color: var(--muted); width: 68px; flex: none; }
.td-chip { font-size: 12px; padding: 2px 6px; background: var(--tone-2); border-radius: var(--r); color: var(--ink); }
.td-chip.is-kept { background: var(--red-soft); color: var(--danger); }
.td-chip em { font-style: normal; font-size: 10px; opacity: .7; margin-left: 4px; }
.td-triples { display: flex; flex-direction: column; gap: 5px; margin-top: 10px; }
.td-triple { font-size: 12px; color: var(--ink); }
.td-triple span { color: var(--accent); }
.td-triple em { font-style: normal; color: var(--muted); margin-left: 8px; font-size: 11px; }
.td-empty { font-size: 12px; color: var(--faint); }
.td-footer { display: flex; justify-content: flex-end; }
.td-rerun { font: inherit; font-size: 13px; padding: 6px 14px; border: 1px solid var(--line-strong); border-radius: var(--r); background: var(--surface); color: var(--ink); cursor: pointer; }
.td-rerun:hover:not(:disabled) { background: var(--tone-2); }
.td-rerun:disabled { opacity: .5; cursor: default; }
</style>
