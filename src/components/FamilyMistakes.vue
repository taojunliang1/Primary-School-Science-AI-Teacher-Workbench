<script setup>
import { computed, onMounted, ref } from 'vue'
import { ArrowLeft, ArrowRight, Calendar, CircleCheck, Collection, EditPen, Reading } from '@element-plus/icons-vue'
import { showTime, useWorkspaceIO } from '../data/workspaceApi'

const props = defineProps({
  studentId: { type: Number, required: true },
  getToken: { type: Function, required: true },
  points: { type: Array, default: () => [] },
})
const emit = defineEmits(['practice', 'open-original'])
const { request, run, busy, error } = useWorkspaceIO(props.getToken)
const periods = [{ id: 'week', label: '周报' }, { id: 'month', label: '月报' }, { id: 'all', label: '全部' }]
const report = ref(null)
const period = ref('week')
const offset = ref(0)
const filter = ref('')
const shown = ref(8)
const topics = computed(() => report.value?.knowledgePoints.filter(point => point.count > 0) ?? [])
const selected = computed(() => topics.value.find(point => point.id === filter.value))
const visible = computed(() => {
  const entries = report.value?.items ?? []
  return filter.value ? entries.filter(item => item.knowledgePointIds.includes(filter.value)) : entries
})
const interval = computed(() => {
  if (!report.value?.start) return '全部已发布反馈'
  const { start, end } = report.value
  return start.replaceAll('-', '.') + ' – ' + end.slice(start.slice(0, 4) === end.slice(0, 4) ? 5 : 0).replaceAll('-', '.')
})
const pointLabel = id => topics.value.find(point => point.id === id)?.label
  || props.points.find(point => point.id === id)?.label || '相关知识点'
const hasQuestions = id => props.points.some(point => point.id === id && point.available > 0)
const practiceTopics = item => item.knowledgePointIds.filter(hasQuestions)

function selectPoint(id) {
  filter.value = id
  shown.value = 8
}
function load(nextPeriod = period.value, nextOffset = offset.value) {
  return run('正在整理错题记录', async () => {
    const next = await request('get', `/school/students/${props.studentId}/mistakes`, null, {
      params: { period: nextPeriod, offset: nextOffset },
    })
    report.value = next
    if (nextPeriod !== period.value || nextOffset !== offset.value || !selected.value) selectPoint('')
    period.value = nextPeriod
    offset.value = nextOffset
  })
}
defineExpose({ refresh: () => load() })
onMounted(() => load())
</script>

<template>
  <section class="family-notebook">
    <div class="collab-card notebook-summary">
      <div class="notebook-heading">
        <h2><el-icon><Collection /></el-icon>我的错题本</h2>
        <div v-if="period !== 'all'" class="period-choice">
          <button type="button" :disabled="!!busy || offset <= -120" :aria-label="period==='week'?'上一周':'上一月'" @click="load(period, offset - 1)">
            <el-icon><ArrowLeft /></el-icon>
          </button>
          <span>{{ interval }}</span>
          <button type="button" :disabled="!!busy || offset >= 0" :aria-label="period==='week'?'下一周':'下一月'" @click="load(period, offset + 1)">
            <el-icon><ArrowRight /></el-icon>
          </button>
        </div>
        <div class="period-filters">
          <button v-for="item in periods" :key="item.id" type="button" :aria-pressed="period === item.id"
            :disabled="!!busy" @click="load(item.id, 0)">{{ item.label }}</button>
        </div>
      </div>
      <el-alert v-if="error" type="error" :title="error" :closable="false" show-icon />
      <p v-if="busy" role="status" class="collab-progress">{{ busy }}…</p>
      <template v-if="report">
        <div class="notebook-counts">
          <div><span>待巩固题目</span><strong>{{ report.totals.count }}</strong></div>
          <div><span>需要纠正</span><strong>{{ report.totals.incorrect }}</strong></div>
          <div><span>部分掌握</span><strong>{{ report.totals.partial }}</strong></div>
          <div><span>涉及知识点</span><strong>{{ topics.length }}</strong></div>
        </div>
        <p class="notebook-note"><el-icon><Calendar /></el-icon>按教师发布反馈的时间汇总。未批改和证据不足的题目不计入错题。</p>
      </template>
    </div>
    <div v-if="report?.items.length" class="notebook-grid">
      <aside class="collab-card topic-summary">
        <h3>按知识点复习</h3>
        <div class="topic-list">
          <button type="button" :aria-pressed="!filter" @click="selectPoint('')">
            <span>全部错题</span><b>{{ report.totals.count }}</b>
          </button>
          <button v-for="point in topics" :key="point.id" type="button" :aria-pressed="point.id === filter"
            @click="selectPoint(point.id)">
            <span>{{ point.label }}</span><b>{{ point.count }} 题</b>
            <i aria-hidden="true"><i :style="{width: (point.count / report.totals.count * 100) + '%'}"></i></i>
          </button>
        </div>
        <div v-if="selected?.advice || report.advice.length" class="notebook-hint">
          <strong><el-icon><Reading /></el-icon>复习建议</strong>
          <p v-if="selected?.advice">{{ selected.advice }}</p>
          <template v-else><p v-for="tip in report.advice" :key="tip">{{ tip }}</p></template>
        </div>
      </aside>
      <div class="notebook-items">
        <h3>{{ selected?.label || '逐题回顾' }} <small>{{ visible.length }} 题</small></h3>
        <article v-for="item in visible.slice(0, shown)" :key="item.feedbackId + '-' + item.questionId" class="collab-card mistake-card">
          <div class="mistake-meta">
            <span class="mistake-status" :class="{partial:item.status==='partial'}">{{ item.status==='partial'?'部分掌握':'需要纠正' }}</span>
            <span>{{ item.assignmentTitle }}</span>
            <time :datetime="item.createdAt">{{ showTime(item.createdAt) }}</time>
          </div>
          <h4>{{ item.prompt }}</h4>
          <div class="notebook-labels">
            <span v-if="item.questionType">{{ item.questionType }}</span>
            <span v-for="pointId in item.knowledgePointIds" :key="pointId">{{ pointLabel(pointId) }}</span>
          </div>
          <dl>
            <template v-if="item.evidenceQuote"><dt>作答摘录</dt><dd>{{ item.evidenceQuote }}</dd></template>
            <dt>老师建议</dt><dd>{{ item.suggestion }}</dd>
          </dl>
          <div class="mistake-actions">
            <button class="original-link" type="button" @click="emit('open-original',item)">查看原作业 <el-icon><ArrowRight /></el-icon></button>
            <el-button v-if="practiceTopics(item).length===1" :icon="EditPen" type="primary" @click="emit('practice',practiceTopics(item)[0],item.questionType)">练同类题</el-button>
            <el-dropdown v-else-if="practiceTopics(item).length>1" trigger="click" @command="id=>emit('practice',id,item.questionType)">
              <el-button :icon="EditPen" type="primary">选择知识点练习</el-button>
              <template #dropdown><el-dropdown-menu>
                <el-dropdown-item v-for="id in practiceTopics(item)" :key="id" :command="id">{{ pointLabel(id) }}</el-dropdown-item>
              </el-dropdown-menu></template>
            </el-dropdown>
            <small v-else class="collab-muted">暂无同类练习</small>
          </div>
        </article>
        <el-button v-if="shown < visible.length" @click="shown+=8">查看更多错题</el-button>
      </div>
    </div>
    <div v-else-if="report && !busy" class="collab-card notebook-empty">
      <el-icon><CircleCheck /></el-icon>
      <strong>这段时间还没有待巩固的题目</strong>
      <p>可以切换到其他时间段，或从老师发布的题库中挑选练习。</p>
      <el-button @click="emit('practice', '')">去同类练习</el-button>
    </div>
  </section>
</template>

<style scoped>
.family-notebook, .notebook-items { display: grid; gap: 16px; min-width: 0; align-content: start; overflow-wrap: anywhere; }
.notebook-summary { display: grid; gap: 18px; }
.notebook-heading, .notebook-heading h2, .period-choice, .period-filters, .notebook-note,
.mistake-meta, .mistake-actions, .original-link, .notebook-hint strong, .notebook-labels {
  display: flex; align-items: center; gap: 9px; flex-wrap: wrap;
}
.notebook-heading, .mistake-actions { justify-content: space-between; }
.notebook-heading h2, .notebook-items h3, .topic-summary h3, .notebook-note { margin: 0; }
.period-choice { font-size: 14px; gap: 6px; font-variant-numeric: tabular-nums; }
.period-choice button, .period-filters button, .topic-list button, .original-link { border: 0; color: inherit; background: transparent; }
.period-choice button { padding: 7px; display: inline-flex; border-radius: 6px; }
.period-choice button:not(:disabled):hover { background: #eaf8f3; }
.period-choice button:disabled, .period-filters button:disabled { opacity: .38; cursor: default; }
.period-filters { background: #f1f5f6; border-radius: 7px; gap: 0; padding: 3px; }
.period-filters button { padding: 7px 14px; font-size: 13px; border-radius: 5px; }
.period-filters button[aria-pressed=true] { color: #086953; background: #fff; box-shadow: 0 1px 4px #16403416; font-weight: 600; }
.notebook-counts { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); background: #f6faf9; border-radius: 8px; padding-block: 15px; }
.notebook-counts div { padding-inline: clamp(16px, 3vw, 44px); display: grid; gap: 4px; }
.notebook-counts div + div { border-left: 1px solid #deebe6; }
.notebook-counts span, .notebook-note, .mistake-meta, .notebook-items small { color: #657674; font-size: 13px; font-weight: 400; }
.notebook-counts strong { font-size: 26px; color: #18423a; }
.notebook-counts div:first-child strong { color: #07826c; }
.notebook-note { line-height: 1.6; flex-wrap: nowrap; margin-top: -4px; }
.notebook-grid { display: grid; gap: 18px; grid-template-columns: minmax(246px, 27%) minmax(0, 1fr); align-items: start; }
.topic-list { display: grid; gap: 4px; margin-top: 13px; max-height: 410px; overflow-y: auto; }
.topic-list button { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 8px; align-items: center; padding: 12px; border-radius: 7px; text-align: left; font-size: 14px; }
.topic-list b { font-size: 13px; font-weight: 500; }
.topic-list button[aria-pressed=true], .topic-list button:hover { background: #eaf8f3; color: #056955; }
.topic-list button > i { background: #e8eeec; height: 4px; grid-column: 1 / -1; border-radius: 10px; }
.topic-list i i { display: block; height: 100%; background: #55b8a0; border-radius: inherit; }
.notebook-hint { margin-top: 16px; border-top: 1px solid #e6ecea; padding-top: 18px; color: #465957; font-size: 14px; line-height: 1.75; }
.notebook-hint strong { color: #086953; }
.notebook-hint p { margin: 8px 0 0; }
.notebook-items h3, .topic-summary h3 { font-size: 17px; color: #183f37; line-height: 1.5; }
.notebook-items h3 small { margin-left: 4px; }
.mistake-meta { gap: 10px; font-size: 12px; }
.mistake-meta time { margin-left: auto; }
.mistake-status, .notebook-labels span { padding: 4px 8px; font-size: 12px; border-radius: 5px; background: #fff1ec; color: #ac482b; }
.mistake-status.partial { background: #fff6dc; color: #8a5a0b; }
.mistake-card h4 { font-size: 17px; color: #1a3332; line-height: 1.7; margin: 14px 0 8px; white-space: pre-wrap; }
.notebook-labels span { background: #eef5ff; color: #366192; }
.mistake-card dl { display: grid; grid-template-columns: auto 1fr; gap: 8px 15px; margin: 16px 0; padding: 14px; background: #f7faf9; border-radius: 7px; font-size: 14px; line-height: 1.7; }
.mistake-card dt { color: #627470; }
.mistake-card dd { white-space: pre-wrap; margin: 0; }
.original-link { font-size: 14px; color: #086953; padding: 6px 0; gap: 4px; }
.notebook-empty { padding: 44px 18px; display: grid; gap: 12px; justify-items: center; text-align: center; }
.notebook-empty .el-icon { color: #0b8c72; font-size: 32px; }
.notebook-empty p { margin: 0 0 6px; font-size: 14px; color: #637471; line-height: 1.7; }
@media(max-width: 800px) {
  .notebook-grid { grid-template-columns: minmax(0,1fr); }
  .topic-list { display: flex; flex-wrap: wrap; max-height: 145px; }
  .topic-list button { padding: 8px 10px; border: 1px solid #e0ebe7; }
  .topic-list button > i { display: none; }
  .notebook-heading { row-gap: 15px; }
  .period-choice { order: 3; justify-content: center; width: 100%; }
}
@media(max-width: 540px) {
  .notebook-summary { gap: 12px; }
  .notebook-heading h2 { font-size: 17px; gap: 6px; }
  .period-filters button { padding-inline: 9px; }
  .notebook-counts div { padding-inline: 2px; text-align: center; }
  .notebook-counts span { font-size: 11px; }
  .notebook-counts strong { font-size: 21px; }
  .notebook-note { font-size: 12px; }
  .mistake-meta time { margin: 0; }
  .mistake-card dl { grid-template-columns: minmax(0,1fr); gap: 3px; }
  .mistake-card dt:not(:first-child) { margin-top: 5px; }
}
</style>
