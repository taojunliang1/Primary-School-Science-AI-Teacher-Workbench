<script setup>
import { computed, ref, watch } from 'vue'
import ChatArtifact from './ChatArtifact.vue'
import HistorySlidePreview from './HistorySlidePreview.vue'
import { apiMessage } from '../data/todoApi'

const props = defineProps({
  lessonId: { type: Number, required: true },
  revision: { type: Number, required: true },
  currentDeck: { type: Object, required: true },
  artifactId: String,
  getToken: { type: Function, required: true },
  request: { type: Function, required: true },
  dirty: Boolean,
  restoring: Boolean,
  restoreError: String,
})
const emit = defineEmits(['close', 'restore', 'reload'])
const base = computed(() => '/lessons/' + props.lessonId + '/versions')
const versions = ref([])
const selected = ref(null)
const detail = ref(null)
const page = ref(1)
const listLoading = ref(false)
const listError = ref('')
const detailError = ref('')
const refresh = ref(0)
const retryDetail = ref(0)
const visible = ref(true)
const stale = computed(() => versions.value.length && versions.value[0].revision !== props.revision)
const selectedVersion = computed(() => versions.value.find(v => v.revision === selected.value))
const maxPage = computed(() => Math.max(detail.value?.deck.slides.length ?? 0, props.currentDeck.slides.length))
const chosenSlide = computed(() => detail.value?.deck.slides[page.value - 1])
const currentSlide = computed(() => props.currentDeck.slides[page.value - 1])
// Ignore object key order: the DB and renderer may serialize the same slide differently.
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical)
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(k => [k, canonical(value[k])]))
  return value
}
const same = (a, b) => JSON.stringify(canonical(a)) === JSON.stringify(canonical(b))
const differentPages = computed(() => Array.from({ length: maxPage.value }, (_, i) => i + 1)
  .filter(n => !same(detail.value?.deck.slides[n - 1], props.currentDeck.slides[n - 1])))
const names = {title:'标题', subtitle:'副标题', layout:'版式', image:'配图', bullets:'投影要点', items:'内容分项', diagram:'图解', takeaway:'课堂小结', note:'教师讲稿', value:'重点数值'}
const changedFields = computed(() => [...new Set([...Object.keys(chosenSlide.value || {}), ...Object.keys(currentSlide.value || {})])]
  .filter(k => !same(chosenSlide.value?.[k], currentSlide.value?.[k])).map(k => names[k] || k))
const formatDate = s => s && !isNaN(Date.parse(s)) ? new Date(s).toLocaleString('zh-CN', {hour12:false}) : ''

watch([base, refresh, () => props.revision], async (_, __, onCleanup) => {
  const c = new AbortController()
  onCleanup(() => c.abort())
  listLoading.value = true
  versions.value = []
  selected.value = null
  listError.value = ''
  try {
    const list = await props.request('get', base.value, undefined, c.signal)
    if (c.signal.aborted) return
    versions.value = list
    selected.value = (list.find(v => v.revision !== props.revision) ?? list[0])?.revision ?? null
  } catch(e) {
    if (!c.signal.aborted) listError.value = apiMessage(e)
  } finally {
    if (!c.signal.aborted) listLoading.value = false
  }
}, { immediate: true })
watch([base, selected, retryDetail], async ([url, n], _, onCleanup) => {
  detail.value = null
  detailError.value = ''
  if (!n) return
  const c = new AbortController()
  onCleanup(() => c.abort())
  try {
    const result = await props.request('get', url + '/' + n, undefined, c.signal)
    if (c.signal.aborted) return
    detail.value = result
    page.value = differentPages.value[0] || 1
  } catch(e) {
    if (!c.signal.aborted) detailError.value = apiMessage(e)
  }
}, { immediate: true })
</script>
<template>
  <el-drawer v-model="visible" title="课件历史版本" size="min(880px, 100vw)" append-to-body
    :show-close="!restoring" :close-on-click-modal="!restoring" :close-on-press-escape="!restoring" @closed="emit('close')">
    <div class="history">
      <p class="intro">选择一次保存记录，与当前已保存的 v{{ revision }} 逐页比较。</p>
      <p v-if="listLoading" role="status">正在读取保存记录…</p>
      <div v-else-if="listError" role="alert">{{ listError }} <el-button text @click="refresh++">重新读取</el-button></div>
      <p v-else-if="!versions.length">还没有可查看的版本记录。</p>
      <template v-else>
        <label for="courseware-version">保存记录（共 {{ versions.length }} 条）</label>
        <el-select id="courseware-version" v-model="selected" aria-label="选择课件历史版本" :disabled="restoring">
          <el-option v-for="v in versions" :key="v.revision" :value="v.revision"
            :label="'v' + v.revision + (v.revision === revision ? ' · 当前' : '') + ' · ' + v.summary" />
        </el-select>
        <small v-if="selectedVersion">{{ formatDate(selectedVersion.createdAt) }} · {{ selectedVersion.slideCount }} 页</small>
        <el-alert v-if="stale" type="warning" title="服务器已有更新，请重新载入当前课件后再恢复。" :closable="false" />
        <el-button v-if="stale" @click="emit('reload')">载入服务器版本</el-button>
        <div v-if="detailError" role="alert">{{ detailError }} <el-button text @click="retryDetail++">重试读取该版本</el-button></div>
        <p v-else-if="!detail" role="status">正在读取版本详情…</p>
        <template v-else>
          <p v-if="selected !== revision" class="comparison-summary">同页码比较 · {{ differentPages.length ? '有差异的页：' + differentPages.join('、') : '各页内容相同' }}
            <span v-if="detail.deck.title !== currentDeck.title"> · 课件标题不同</span>
            <span v-if="detail.deck.theme !== currentDeck.theme"> · 配色不同</span>
          </p>
          <label>对照页码 <el-input-number v-model="page" size="small" :min="1" :max="maxPage" :value-on-clear="1" aria-label="对照页码" /> / {{ maxPage }}</label>
          <div class="previews">
            <HistorySlidePreview :label="'所选 v' + selected" :get-token="getToken" :artifact-id="detail.artifact.id" :page="page" :exists="!!chosenSlide" />
            <HistorySlidePreview v-if="selected !== revision" :label="'当前 v' + revision" :get-token="getToken" :artifact-id="artifactId" :page="page" :exists="!!currentSlide" />
          </div>
          <template v-if="selected !== revision">
            <p v-if="chosenSlide && currentSlide" class="intro">{{ changedFields.length ? '本页差异：' + changedFields.join('、') : '本页内容相同。' }}</p>
            <div v-if="chosenSlide?.note !== currentSlide?.note" class="notes">
              <div><strong>所选版本讲稿</strong><p>{{ chosenSlide?.note || '无讲稿' }}</p></div>
              <div><strong>当前版本讲稿</strong><p>{{ currentSlide?.note || '无讲稿' }}</p></div>
            </div>
          </template>
          <ChatArtifact :key="detail.artifact.id" :artifact="detail.artifact" :get-token="getToken" />
          <p v-if="dirty" class="intro">当前课件有未保存修改。请先关闭历史版本并保存，再进行恢复。</p>
          <el-alert v-if="restoreError" type="error" :title="restoreError" :closable="false" role="alert" />
          <el-button v-if="restoreError && !stale" text :disabled="restoring" @click="refresh++">刷新保存记录</el-button>
          <el-button type="primary" :loading="restoring" :disabled="dirty || selected === revision || !!stale" @click="emit('restore', selected)">恢复为新版本</el-button>
        </template>
      </template>
    </div>
  </el-drawer>
</template>
<style scoped>
.history { display: grid; gap: 14px; align-content: start; color: var(--el-text-color-regular); }
.history > .el-button { justify-self: start; margin-left: 0; }
.intro, .comparison-summary, .notes p { margin: 0; line-height: 1.65; }
.history small, .intro { color: var(--el-text-color-secondary); }
.comparison-summary { background: var(--el-color-primary-light-9); padding: 8px 12px; border-radius: 6px; }
.previews, .notes { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 260px), 1fr)); gap: 12px; }
.notes p { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px; }
</style>
