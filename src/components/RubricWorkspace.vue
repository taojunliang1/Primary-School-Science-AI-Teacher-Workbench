<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { MagicStick, Reading } from '@element-plus/icons-vue'
import ReportDiagnosisWorkspace from './ReportDiagnosisWorkspace.vue'

const props = defineProps({ getToken: { type: Function, required: true } })
const emit = defineEmits(['open-prep'])
const http = axios.create({ baseURL: '/api/v1/prep/lessons', timeout: 95000 })
const lessons = ref([]), selected = ref(null), saved = ref(null), draft = ref(null)
const busy = ref(''), problem = ref(''), ready = ref(false)
const diagnosisRef = ref(null), diagnosisBusy = ref(false)
const lesson = computed(() => lessons.value.find(l => l.id === selected.value))
const fields = [
  ['dimension','评价维度',100], ['evidence','本课原文依据',180], ['meets','达到目标时能观察到',180],
  ['developing','仍需支持时能观察到',180], ['followUp','教师可以这样追问',180],
]
let running
function start(label) {
  running?.abort()
  const controller = new AbortController()
  running = controller
  busy.value = label
  problem.value = ''
  const token = props.getToken()
  return { config: {signal:controller.signal, headers:{Authorization:'Bearer ' + token}},
    valid: () => running === controller && !controller.signal.aborted && token === props.getToken() }
}
async function perform(label, action) {
  const request = start(label)
  try { await action(request) }
  catch(e) {
    if (request.valid()) {
      const detail = e.response?.data?.detail
      problem.value = typeof detail === 'string' ? detail : '操作未完成，请核对输入和网络后重试。'
    }
  } finally { if(request.valid()) busy.value = '' }
}
async function reload(skipDiscard = false) {
  if (skipDiscard !== true && !(await discard())) return
  ready.value = false; saved.value = null; draft.value = null
  await perform('载入', async ({config, valid}) => {
    const list = (await http.get('', config)).data
    if (!valid()) return
    lessons.value = list
    if (!list.some(l => l.id === selected.value)) selected.value = list[0]?.id ?? null
    if (selected.value) {
      const data = (await http.get('/' + selected.value + '/rubric', config)).data
      if(valid()) saved.value = data
    }
    if (valid()) ready.value = true
  })
}
async function discard() {
  if (diagnosisRef.value && !(await diagnosisRef.value.canLeave())) return false
  if (!draft.value) return true
  try { await ElMessageBox.confirm('当前量表草稿尚未保存，要放弃这份草稿吗？','放弃草稿',{type:'warning'}); return true }
  catch { return false }
}
async function selectLesson(id) {
  if (!(await discard())) return
  draft.value = null; selected.value = id; await reload(true)
}
async function generate() {
  if (!(await discard())) return
  await perform('起草', async ({config,valid}) => {
    const data = (await http.post('/' + selected.value + '/rubric/draft', null, config)).data
    if(valid()) draft.value = data
  })
}
async function confirm() {
  await perform('保存', async ({config,valid}) => {
    const data = (await http.put('/' + selected.value + '/rubric',
      {...draft.value, revision:saved.value.revision}, config)).data
    if(valid()) { saved.value = data; draft.value = null; ElMessage.success('已保存到本课的评价量表') }
  })
}
const complete = computed(() => draft.value?.criteria.every(row => fields.every(([k]) => row[k]?.trim())))
function edit() { draft.value = {basis:saved.value.basis, criteria:saved.value.criteria.map(r => ({...r}))} }
onMounted(reload)
onBeforeUnmount(() => { running?.abort() })
defineExpose({ canLeave: discard })
</script>

<template>
  <main class="rubric-work">
    <header class="rubric-hero"><el-icon :size="28"><Reading /></el-icon><div><small>AI 教研与学情</small><h1>实验评价量表</h1>
      <p>从教学目标形成量表，用实验记录单证据改进下一节课。</p></div></header>
    <section class="rubric-card"><div class="rubric-toolbar"><div><label for="rubric-lesson">选择备课包</label>
      <el-select id="rubric-lesson" aria-label="选择备课包" :model-value="selected" @change="selectLesson" :disabled="!!busy || diagnosisBusy" placeholder="请选择备课包">
        <el-option v-for="l in lessons" :key="l.id" :label="l.title+' · '+l.grade+' · '+l.semester" :value="l.id"/>
      </el-select></div>
      <el-button :disabled="!!busy || diagnosisBusy" @click="reload">重新载入</el-button>
      <el-button type="primary" :icon="MagicStick" :loading="busy==='起草'" :disabled="!ready || !lesson || !!busy || diagnosisBusy || !(lesson.objectives?.trim() || lesson.materials?.trim())" @click="generate">AI 起草量表</el-button>
    </div>
    <div v-if="lesson" class="rubric-context"><b>{{ lesson.title }}</b><p>教学目标：{{ lesson.objectives || '尚未填写' }}</p>
      <details v-if="lesson.materials"><summary>查看参考资料</summary><p>{{ lesson.materials }}</p></details>
      <span v-if="!lesson.objectives && !lesson.materials">请先在备课中心补充本课目标或资料。</span></div>
    <el-alert v-if="problem" :title="problem" type="error" show-icon :closable="false"/>
    <div v-if="busy" role="status">{{ busy }}中…</div>
    <div v-if="ready && !lessons.length"><p>尚无备课包。先保存一个课题和教学目标，再回来起草量表。</p><el-button @click="emit('open-prep')">进入 AI 备课中心</el-button></div>
    </section>
    <section v-if="saved?.criteria?.length || draft" class="rubric-card">
      <div class="rubric-toolbar"><h2>{{ draft ? '教师核对草稿' : '已确认的评价量表' }}</h2>
        <el-tag :type="draft ? 'warning':'success'">{{ draft ? '尚未入库' : '第 '+saved.revision+' 版' }}</el-tag></div>
      <el-alert v-if="!draft && saved.basis !== saved.currentBasis" title="本课资料已更新，请重新起草并核对。" type="warning" :closable="false"/>
      <p v-if="draft">请逐项核对原文依据、达成表现及追问。确认保存后才会替换本课原量表。</p>
      <div class="rubric-grid"><article v-for="(row,i) in (draft || saved).criteria" :key="i"><small>评价维度 {{ i+1 }}</small>
        <div v-for="[key,label,limit] in fields" :key="key"><label :for="'criterion-'+i+'-'+key">{{ label }}</label>
          <el-input v-if="draft" :id="'criterion-'+i+'-'+key" v-model="row[key]" :disabled="!!busy" :maxlength="limit" type="textarea" :autosize="{minRows:1,maxRows:4}"/>
          <p v-else>{{ row[key] }}</p></div></article></div>
      <div class="rubric-actions" v-if="draft"><el-button :disabled="!!busy" @click="draft=null">舍弃草稿</el-button>
        <el-button type="primary" :loading="busy==='保存'" :disabled="!complete || !!busy" @click="confirm">核对无误，确认保存</el-button></div>
      <el-button v-else :disabled="!!busy || diagnosisBusy || saved.basis!==saved.currentBasis" @click="edit">编辑已确认量表</el-button>
    </section>
    <section v-else-if="ready && lesson" class="rubric-card"><h2>这节课要观察什么？</h2>
      <p>点击「AI 起草量表」，从本课原文出发，查看 3–4 个评价维度。这里仅准备评价标准，不涉及学生个人资料。</p></section>
    <ReportDiagnosisWorkspace v-if="ready && lesson" ref="diagnosisRef" :key="lesson.id" :lesson="lesson" :rubric="saved" :rubric-editing="!!draft || !!busy" :get-token="getToken" @busy-change="diagnosisBusy=$event" @open-prep="emit('open-prep')"/>
  </main>
</template>

<style scoped>
.rubric-work{max-width:1320px;margin:auto;padding:clamp(12px,2vw,28px);display:grid;gap:16px;color:var(--el-text-color-primary)}
.rubric-hero{display:flex;align-items:center;gap:16px;padding:24px;border-radius:8px;background:linear-gradient(115deg,#534369,#77628b);color:white}
.rubric-hero h1,.rubric-card h2{margin:5px 0}.rubric-hero p{margin:6px 0}
.rubric-card{display:grid;gap:14px;padding:20px;background:var(--el-bg-color);border:1px solid var(--el-border-color-light);border-radius:8px}
.rubric-toolbar,.rubric-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.rubric-toolbar .el-select{width:min(370px,70vw)}
.rubric-work label{display:block;font-size:13px;font-weight:600;margin:8px 0 4px}.rubric-context,.rubric-grid article{background:var(--el-fill-color-lighter);border-radius:6px;padding:14px}
.rubric-context p,.rubric-grid p{white-space:pre-wrap;overflow-wrap:anywhere;margin:5px 0}.rubric-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:12px}
.rubric-card>p{margin:0}.rubric-grid small{color:#675080;font-weight:600}.rubric-actions{justify-content:flex-end}
</style>
