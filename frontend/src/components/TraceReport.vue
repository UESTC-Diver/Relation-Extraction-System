<template>
  <div class="tr-report">
    <div v-if="showSource && data" class="tr-source">
      <div class="tr-source-label">输入文本</div>
      <p>{{ data.text }}</p>
      <div class="tr-meta">最终 {{ data.result?.relations?.length || 0 }} 条三元组</div>
    </div>

    <div v-if="data" class="tr-steps">
      <section
        v-for="stage in data.stages"
        :key="stage.key"
        class="tr-step"
        :class="`is-${stage.status}`"
      >
        <button class="tr-step-head" type="button" @click="toggle(stage.key)">
          <span class="tr-status">{{ statusText(stage.status) }}</span>
          <span class="tr-step-title">{{ stage.title }}</span>
          <span class="tr-step-summary">{{ stage.summary }}</span>
          <span class="tr-caret" aria-hidden="true">{{ isOpen(stage.key) ? '−' : '+' }}</span>
        </button>
        <div v-if="isOpen(stage.key)" class="tr-step-body">
          <p v-if="stage.note" class="tr-note">{{ stage.note }}</p>
          <div v-if="stage.key === 'tokens'" class="tr-tokens">
            <span v-for="(t, i) in stage.data" :key="i" class="tr-token">
              {{ t.text }}<em>/{{ t.flag }}</em>
            </span>
          </div>
          <div v-else-if="stage.key === 'entities'" class="tr-groups">
            <div v-for="(list, label) in stage.data.candidates" :key="label" class="tr-group">
              <span class="tr-group-label">{{ label }}</span>
              <span v-if="!list.length" class="tr-empty">—</span>
              <span v-for="(e, i) in list" :key="i" class="tr-chip">
                {{ e.text }}<em>{{ e.type }}</em>
              </span>
            </div>
            <div class="tr-group">
              <span class="tr-group-label">最终保留</span>
              <span v-if="!stage.data.accepted.length" class="tr-empty">无</span>
              <span v-for="(e, i) in stage.data.accepted" :key="i" class="tr-chip is-kept">
                {{ e.text }}<em>{{ e.type }}</em>
              </span>
            </div>
          </div>
          <div v-else-if="stage.key === 'dedupe'" class="tr-triples">
            <div v-if="!stage.data.final.length" class="tr-empty">无输出</div>
            <div v-for="(r, i) in stage.data.final" :key="i" class="tr-triple">
              {{ r.head }} <span>—{{ r.relation }}→</span> {{ r.tail }}
              <em>{{ r.trigger }} · {{ r.confidence }}</em>
            </div>
          </div>
          <div v-else-if="Array.isArray(stage.data) && stage.data.length" class="tr-triples">
            <div v-for="(r, i) in stage.data" :key="i" class="tr-triple">
              <template v-if="r.head">
                {{ r.head }} <span>—{{ r.relation }}→</span> {{ r.tail }}
                <em>{{ r.trigger }}</em>
              </template>
              <template v-else>
                {{ r.text }} → {{ (r.resolved || []).join(' / ') || '无回指' }}
              </template>
            </div>
          </div>
          <div v-else class="tr-empty">无命中</div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { reactive, watch } from 'vue'

const props = defineProps({
  data: { type: Object, default: null },
  showSource: { type: Boolean, default: true },
  defaultOpen: { type: String, default: 'default' },
})

const DEFAULT_OPEN = ['tokens', 'entities', 'triggers', 'dedupe']
const opened = reactive({})

function resetOpened() {
  for (const key of Object.keys(opened)) delete opened[key]
  const stages = props.data?.stages || []
  if (props.defaultOpen === 'errors') {
    const failed = stages.filter((s) => s.status === 'error')
    const targets = failed.length ? failed : stages.filter((s) => s.status === 'warn')
    for (const s of targets) opened[s.key] = true
    if (!targets.length && stages.length) opened[stages[stages.length - 1].key] = true
    return
  }
  for (const key of DEFAULT_OPEN) opened[key] = true
}

watch(() => props.data, resetOpened, { immediate: true })

const statusText = (s) => ({ ok: '正常', warn: '提示', error: '断点' }[s] || s)
const isOpen = (key) => !!opened[key]
const toggle = (key) => { opened[key] = !opened[key] }
</script>

<style scoped>
.tr-source { background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--r); padding: 10px 12px; margin-bottom: 12px; }
.tr-source-label { font-size: 11px; letter-spacing: .08em; color: var(--muted); margin-bottom: 5px; }
.tr-source p { margin: 0 0 6px; font-size: 13px; line-height: 1.7; color: var(--ink); }
.tr-meta { font-size: 11px; color: var(--muted); }
.tr-steps { display: flex; flex-direction: column; gap: 8px; }
.tr-step { border: 1px solid var(--line); border-radius: var(--r); background: var(--surface); }
.tr-step.is-error { border-color: var(--red); }
.tr-step.is-warn { border-color: var(--warn); }
.tr-step-head { display: flex; align-items: center; gap: 8px; width: 100%; padding: 9px 11px; background: none; border: 0; text-align: left; cursor: pointer; font: inherit; }
.tr-status { font-size: 11px; padding: 2px 6px; border-radius: var(--r-pill); background: var(--tone-2); color: var(--muted); flex: none; }
.tr-step.is-ok .tr-status { color: var(--ok); background: rgba(56, 214, 176, 0.14); }
.tr-step.is-warn .tr-status { color: var(--warn); background: rgba(243, 191, 92, 0.14); }
.tr-step.is-error .tr-status { color: var(--danger); background: var(--red-soft); }
.tr-step-title { font-size: 13px; font-weight: 600; color: var(--ink); flex: none; }
.tr-step-summary { font-size: 12px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
.tr-caret { font-size: 14px; color: var(--muted); flex: none; }
.tr-step-body { padding: 0 11px 11px; border-top: 1px solid var(--line); }
.tr-note { font-size: 12px; line-height: 1.7; color: var(--muted); margin: 9px 0; }
.tr-tokens { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 9px; }
.tr-token { font-size: 12px; padding: 3px 7px; background: var(--tone-2); border-radius: var(--r); color: var(--ink); }
.tr-token em { font-style: normal; color: var(--muted); margin-left: 2px; font-size: 11px; }
.tr-groups { display: flex; flex-direction: column; gap: 6px; margin-top: 9px; }
.tr-group { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.tr-group-label { font-size: 11px; color: var(--muted); width: 68px; flex: none; }
.tr-chip { font-size: 12px; padding: 2px 6px; background: var(--tone-2); border-radius: var(--r); color: var(--ink); }
.tr-chip.is-kept { background: var(--red-soft); color: var(--danger); }
.tr-chip em { font-style: normal; font-size: 10px; opacity: .7; margin-left: 4px; }
.tr-triples { display: flex; flex-direction: column; gap: 5px; margin-top: 9px; }
.tr-triple { font-size: 12px; color: var(--ink); }
.tr-triple span { color: var(--accent); }
.tr-triple em { font-style: normal; color: var(--muted); margin-left: 8px; font-size: 11px; }
.tr-empty { font-size: 12px; color: var(--faint); }
</style>
