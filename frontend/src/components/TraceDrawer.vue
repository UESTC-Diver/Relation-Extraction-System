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
      <TraceReport v-if="data" :data="data" />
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
import { ref } from 'vue'
import { traceText } from '../api/client'
import TraceReport from './TraceReport.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  text: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])

const loading = ref(false)
const error = ref('')
const data = ref(null)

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
.td-footer { display: flex; justify-content: flex-end; }
.td-rerun { font: inherit; font-size: 13px; padding: 6px 14px; border: 1px solid var(--line-strong); border-radius: var(--r); background: var(--surface); color: var(--ink); cursor: pointer; }
.td-rerun:hover:not(:disabled) { background: var(--tone-2); }
.td-rerun:disabled { opacity: .5; cursor: default; }
</style>
