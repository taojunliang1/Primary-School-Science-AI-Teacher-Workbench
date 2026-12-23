<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessageBox } from 'element-plus'
import { ArrowRight, Clock, Collection, EditPen, RefreshRight } from '@element-plus/icons-vue'
import { showTime, useDraftGuard, useWorkspaceIO } from '../data/workspaceApi'
import FamilyMistakes from './FamilyMistakes.vue'
import FamilyQuiz from './FamilyQuiz.vue'

const props = defineProps({
  mode: { type: String, required: true },
  studentId: { type: Number, required: true },
  getToken: { type: Function, required: true },
  analysis: Object,
})
const emit = defineEmits(['update:mode', 'open-original'])
const { request, run, busy, error } = useWorkspaceIO(props.getToken)
const endpoint = `/practice/students/${props.studentId}`
const notebook = ref(null)
const notebookOpened = ref(false)
const overview = ref(null)
const pointId = ref('')
const type = ref('')
const count = ref(3)
const choiceNote = ref('')
const selectedResult = ref(null)
const historyMode = ref('history')
const solving = ref(false)
const answers = ref({})
const container = ref(null)
const pending = computed(() => overview.value?.pending)
const points = computed(() => overview.value?.knowledgePoints || [])
const priorities = computed(() => new Set(props.analysis?.knowledgePoints.filter(k => k.weakStudents).map(k => k.id)))
const available = computed(() => points.value.filter(p => p.available > 0)
  .sort((a, b) => Number(priorities.value.has(b.id)) - Number(priorities.value.has(a.id))))
const selected = computed(() => available.value.find(p => p.id === pointId.value))
const types = computed(() => selected.value?.types?.filter(t => t.available > 0) || [])
const inventory = computed(() => type.value ? types.value.find(t => t.questionType === type.value) : selected.value)
const maxCount = computed(() => Math.min(inventory.value?.available || 0, 10))
const inQuiz = computed(() => !!(solving.value && pending.value))
const dirty = computed(() => !!Object.keys(answers.value).length)
// Sessions arrive newest first. A later correct answer removes the old mistake.
const retries = computed(() => {
  const seen = new Set(), mistakes = []
  for (const round of overview.value?.history ?? []) {
    for (const question of round.questions) {
      if (seen.has(question.id)) continue
      seen.add(question.id)
      if (question.answerIndex !== question.selectedIndex) mistakes.push({ round, question })
    }
  }
  return mistakes
})
const canPractice = round => available.value.some(point => point.id === round.knowledgePointId)
const canLeave = useDraftGuard(() => dirty.value || !!busy.value && busy.value !== '载入练习记录')
defineExpose({ canLeave, refresh })

function selectType(value) {
  choiceNote.value = ''
  type.value = value
  count.value = Math.min(3, maxCount.value)
}
function selectPoint(id, preferred = '') {
  pointId.value = id
  const matched = types.value.some(t => t.questionType === preferred)
  selectType(matched ? preferred : '')
  if (preferred && !matched) choiceNote.value = `“${preferred}”还没有可练的题，已为你选中同一知识点的全部题型。`
}
async function fetchOverview() {
  const record = await request('get', endpoint)
  if (record.pending?.id !== pending.value?.id) {
    answers.value = {}
    solving.value = false
  }
  overview.value = record
  if (!selected.value) selectPoint(available.value[0]?.id || '')
  else if (!inventory.value) selectType('')
  else count.value = Math.min(count.value || 3, maxCount.value)
}
function load() {
  return run('载入练习记录', fetchOverview)
}
async function refresh() {
  if (busy.value) return
  if (props.mode === 'mistakes') await notebook.value?.refresh()
  if (props.mode === 'mistakes' && dirty.value) return
  if (!dirty.value || await canLeave()) await load()
}
watch(() => props.mode, value => {
  if (value === 'mistakes') notebookOpened.value = true
  if (value !== 'homework' && !overview.value) void load()
}, { immediate: true })
async function focusTop() {
  await nextTick()
  container.value?.scrollIntoView({ block: 'start' })
}
function openPractice(id, preferredType) {
  emit('update:mode', 'practice')
  if (id) selectPoint(id, preferredType)
  backToBank()
}
function backToBank() {
  selectedResult.value = null
  solving.value = false
  void focusTop()
}
function openRound(round) {
  selectedResult.value = round || null
  solving.value = !round
  void focusTop()
}
async function start() {
  if (busy.value || !selected.value || !count.value) return
  if (pending.value) {
    try {
      await ElMessageBox.confirm('重新抽题会替换这轮未提交的练习，已选的答案也会清空。', '开始新一轮练习？',
        { confirmButtonText: '重新抽题', cancelButtonText: '保留原练习', type: 'warning' })
    } catch { return }
  }
  await run('正在随机抽题', async () => {
    overview.value.pending = await request('post', endpoint + '/sessions', {
      knowledgePointId: pointId.value, questionType: type.value || null, count: count.value,
    })
    answers.value = {}
    openRound()
  })
}
async function submit() {
  if (!pending.value || busy.value) return
  const round = pending.value
  const chosen = round.questions.map(q => ({ id: q.id, selectedIndex: answers.value[q.id] }))
  if (chosen.some(entry => !Number.isInteger(entry.selectedIndex))) return
  await run('正在批阅练习', async () => {
    const result = await request('post', `${endpoint}/sessions/${round.id}/submit`, { answers: chosen })
    answers.value = {}
    overview.value.pending = null
    overview.value.history.unshift(result)
    overview.value.history.length = Math.min(30, overview.value.history.length)
    openRound(result)
    await fetchOverview()
  })
}
</script>

<template>
  <div v-show="mode !== 'homework'" class="family-practice" ref="container">
    <el-alert v-if="error" type="error" :title="error" show-icon :closable="false" />
    <p v-if="busy" role="status" class="collab-progress">{{ busy }}…</p>
    <FamilyMistakes v-if="notebookOpened" v-show="mode==='mistakes'" ref="notebook"
      :student-id="studentId" :get-token="getToken" :points="points"
      @practice="openPractice" @open-original="item => emit('open-original', item)" />
    <section v-if="overview" v-show="mode==='practice'" class="practice-layout">
      <FamilyQuiz v-if="inQuiz || selectedResult" :key="(selectedResult || pending).id"
        :round="selectedResult || pending" :busy="!!busy" :answers="answers"
        @answer="(id, index) => answers[id] = index" @submit="submit" @back="backToBank" />
      <div v-else class="practice-bank">
        <div v-if="pending" class="pending-round">
          <div><strong>有一轮练习还没完成</strong>
            <p>{{ pending.label }} · 已答 {{ Object.keys(answers).length }} / {{ pending.total }} 题</p>
            <small>请在 {{ showTime(pending.expiresAt) }} 前交卷</small></div>
          <el-button type="primary" :disabled="!!busy" @click="openRound()">继续练习</el-button>
        </div>
        <div class="collab-card">
          <div class="bank-header">
            <h2><el-icon><EditPen /></el-icon>同类练习</h2>
            <el-button text :icon="Collection" @click="emit('update:mode','mistakes')">查看错题本</el-button>
          </div>
          <template v-if="available.length">
            <p class="bank-intro">每轮从老师审核过的题目中随机抽取，优先练新题，再复习上次答错的题。每轮最多 10 题。家长陪练时请让孩子作答，交卷后计入当前孩子的记录。</p>
            <h3>选择知识点</h3>
            <div class="point-options">
              <button v-for="p in available" :key="p.id" type="button" :disabled="!!busy"
                :aria-pressed="pointId===p.id" @click="selectPoint(p.id)">
                <strong>{{ p.label }}</strong>
                <span v-if="priorities.has(p.id)">建议巩固</span>
                <small>可练 {{ p.available }} 题{{ p.attempts ? ' · 累计答对 '+p.correct+' / '+p.attempts+' 题' : '' }}</small>
              </button>
            </div>
            <template v-if="selected">
              <h3>选择题型</h3>
              <div class="type-options">
                <button type="button" :disabled="!!busy" :aria-pressed="!type" @click="selectType('')">全部题型</button>
                <button v-for="item in types" :key="item.questionType" type="button" :disabled="!!busy"
                  :aria-pressed="type===item.questionType" @click="selectType(item.questionType)">
                  {{ item.questionType }} · {{ item.available }} 题
                </button>
              </div>
              <p v-if="choiceNote" class="collab-muted">{{ choiceNote }}</p>
              <div class="bank-actions">
                <div class="count-control">
                  <label>本轮题数</label>
                  <el-input-number v-model="count" aria-label="本轮题数" :min="1" :max="maxCount" :disabled="!!busy" step-strictly />
                </div>
                <el-button type="primary" size="large" :icon="RefreshRight" :loading="busy==='正在随机抽题'"
                  :disabled="!!busy || !count" @click="start">{{ pending?'重新抽题':'随机抽题' }}</el-button>
              </div>
            </template>
          </template>
          <div v-else class="practice-empty">
            <el-icon><Collection /></el-icon>
            <strong>老师还没有发布练习题</strong>
            <p>可以先去错题本看老师的建议，等练习发布后再来试试。</p>
          </div>
        </div>
      </div>
      <aside class="collab-card practice-history">
        <div class="bank-header"><h2><el-icon><Clock /></el-icon>练习记录</h2><small>最近 30 轮</small></div>
        <p v-if="!overview.history.length" class="bank-intro">交卷后，可在这里回看答题结果。</p>
        <div v-else class="history-filter" aria-label="练习记录分类">
          <button type="button" :aria-pressed="historyMode==='history'" @click="historyMode='history'">全部记录</button>
          <button type="button" :aria-pressed="historyMode==='retry'" @click="historyMode='retry'">练习错题 · {{ retries.length }}</button>
        </div>
        <div v-if="historyMode==='history' && overview.history.length" class="history-track">
          <button v-for="round in overview.history" :key="round.id" type="button" :aria-pressed="selectedResult?.id===round.id"
            :disabled="!!busy" @click="openRound(round)">
            <span>{{ round.label }}<small v-if="round.questionType"> · {{ round.questionType }}</small></span>
            <b>{{ round.correct }} / {{ round.total }} <el-icon><ArrowRight /></el-icon></b>
            <time :datetime="round.submittedAt">{{ showTime(round.submittedAt) }}</time>
          </button>
        </div>
        <template v-else-if="historyMode==='retry'">
          <p class="retry-caption">{{ retries.length ? '按每道题最近一次作答整理，答对后会移出清单。' : '最近的练习没有待复习的错题。' }}</p>
          <div class="retry-list">
            <article v-for="{round, question} in retries" :key="question.id">
              <small>{{ round.label }} · {{ question.questionType }}</small>
              <p>{{ question.prompt }}</p>
              <span>我的答案 · {{ question.options[question.selectedIndex] }}</span>
              <span>正确答案 · {{ question.options[question.answerIndex] }}</span>
              <details><summary>查看解析</summary><p>{{ question.explanation }}</p></details>
              <el-button v-if="canPractice(round)" size="small" :disabled="!!busy" @click="openPractice(round.knowledgePointId,question.questionType)">再练同类题</el-button>
            </article>
          </div>
        </template>
      </aside>
    </section>
  </div>
</template>

<style scoped>
.family-practice, .practice-layout, .practice-bank { display: grid; grid-template-columns: minmax(0,1fr); gap: 16px; min-width: 0; align-items: start; overflow-wrap: anywhere; }
.family-practice { scroll-margin-top: 104px; }
.practice-layout { grid-template-columns: minmax(0, 1fr) minmax(288px, 28%); }
.bank-header, .bank-header h2, .pending-round, .bank-actions, .count-control, .type-options { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.pending-round, .bank-actions, .bank-header { justify-content: space-between; }
.bank-header h2 { margin: 0; font-size: 19px; }
.bank-header small, .history-track small, .history-track time { color: #677975; font-size: 12px; font-weight: 400; }
.bank-header .el-button { color: #086953; }
.bank-intro, .practice-empty p, .pending-round p { margin: 12px 0; font-size: 14px; color: #61736e; line-height: 1.7; }
.pending-round { background: #f1fffa; border: 1px solid #b8e2d6; padding: 18px 22px; border-radius: 8px; color: #115a4b; }
.pending-round p { margin: 6px 0; }
.practice-bank h3 { font-size: 15px; color: #26463f; margin: 25px 0 12px; }
.point-options { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(100%,232px),1fr)); gap: 10px; max-height: 360px; overflow: auto; }
.point-options button, .type-options button, .history-track button { color: #31433f; border: 1px solid #dfe8e5; background: #fff; border-radius: 8px; text-align: left; font-size: 14px; }
.point-options button { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: 8px; align-items: center; padding: 15px; }
.point-options span { font-size: 11px; color: #965f10; padding: 3px 7px; background: #fff4da; border-radius: 4px; }
.point-options small { grid-column: 1/-1; font-size: 12px; color: #5c736c; }
.type-options button { padding: 9px 13px; }
.practice-layout button[aria-pressed=true], .point-options button:hover, .type-options button:hover, .history-track button:hover { background: #effbf6; border-color: #16a088; color: #056955; }
.bank-actions { border-top: 1px solid #e5eeeb; margin-top: 26px; padding-top: 20px; }
.bank-actions .el-button { min-width: 146px; }
.count-control { font-size: 14px; }
.count-control .el-input-number { width: 129px; }
.practice-empty { padding: 40px 10px; text-align: center; display: grid; justify-items: center; gap: 12px; }
.practice-empty .el-icon { color: #008368; font-size: 28px; }
.history-track { display: grid; gap: 8px; margin-top: 18px; max-height: 555px; overflow: auto; }
.history-track button { display: grid; grid-template-columns: minmax(0,1fr) auto; gap: 8px; padding: 14px 12px; align-items: center; }
.history-track b { display: inline-flex; align-items: center; gap: 4px; color: #056955; font-variant-numeric: tabular-nums; }
.history-track time { grid-column: 1/-1; }
.history-filter { display: flex; margin-top: 16px; border-bottom: 1px solid #e4edea; }
.history-filter button { flex: 1; background: transparent; border: 0; border-bottom: 2px solid transparent; padding: 8px 2px; color: #63766f; font-size: 13px; }
.history-filter button[aria-pressed=true] { background: #fff; color: #086953; border-color: #07826c; font-weight: 600; }
.retry-caption, .retry-list small { font-size: 12px; line-height: 1.65; color: #61736e; }
.retry-list { max-height: 500px; overflow-y: auto; }
.retry-list article { display: grid; gap: 8px; padding: 14px 0; font-size: 13px; line-height: 1.55; }
.retry-list article + article { border-top: 1px solid #e4edea; }
.retry-list summary { cursor: pointer; color: #086953; }
.retry-list p { margin: 0; white-space: pre-wrap; }
.retry-list article > p { font-weight: 600; font-size: 14px; }
.retry-list details p { background: #f6faf9; margin-top: 6px; padding: 10px; border-radius: 6px; }
.retry-list .el-button { justify-self: start; }
@media(max-width:860px) {
  .practice-layout { grid-template-columns: minmax(0,1fr); }
  .history-track { max-height: 324px; }
}
@media(max-width:540px) {
  .bank-header h2 { font-size: 17px; }
  .pending-round { padding: 15px; }
  .bank-actions .el-button { width: 100%; }
  .point-options button { padding: 12px; }
  .type-options button { padding: 8px 10px; }
  .type-options { gap: 6px; }
}
</style>
