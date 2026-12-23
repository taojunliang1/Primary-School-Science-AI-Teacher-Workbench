<script setup>
import { computed, onMounted, ref } from 'vue'
import { ArrowLeft, ArrowRight, Calendar, Collection, EditPen, MagicStick, Refresh, Search, TrendCharts } from '@element-plus/icons-vue'
import { classPreference, mistakeTabs, topicForQuery } from '../data/teachingDesk'
import { showTime, useDraftGuard, useWorkspaceIO } from '../data/workspaceApi'
import PracticeBank from './PracticeBank.vue'
import '../mistake-workspace.css'

const props = defineProps({accountId:Number, getToken:Function, initial:Object})
const emit = defineEmits(['open','prep'])
const {request,busy,error,notice,run} = useWorkspaceIO(props.getToken)
const initial = props.initial || {}
const preferred = { ...classPreference(props.accountId), ...initial }
const tab = ref(initial.tab || 'book'), spaces = ref([]), classes = ref([]), students = ref([])
const spaceId = ref(preferred.spaceId), classId = ref(preferred.classId)
const studentId = ref(null), assignmentId = ref(null), pointId = ref(''), assignments = ref([])
const period = ref(initial.period || (tab.value === 'report' ? 'week' : 'all')), offset = ref(initial.offset || 0)
const report = ref(null), archive = ref([]), archived = ref(null), bank = ref(null), bankPanel = ref(null)
const source = ref(null), bankPoint = ref(''), search = ref(''), type = ref(''), page = ref(1)
const canWrite = computed(() => ['owner','editor'].includes(spaces.value.find(s=>s.id===spaceId.value)?.role))
const activeClass = computed(() => classes.value.find(c=>c.id===classId.value))
const path = computed(() => '/school/classes/' + classId.value + '/mistakes')
const query = computed(() => ({
  period:period.value,offset:offset.value,studentId:studentId.value||undefined,
  knowledgePointId:pointId.value||undefined,assignmentId:assignmentId.value||undefined,
}))
const typeOptions = computed(() => [...new Set(report.value?.items.map(i=>i.questionType))])
const matches = computed(() => (report.value?.items || []).filter(i => (!type.value || i.questionType===type.value) &&
  [i.studentName,i.assignmentTitle,i.prompt,i.evidenceQuote,...i.knowledgePoints.map(k=>k.label)].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
const visible = computed(() => matches.value.slice((page.value-1)*8,page.value*8))
const title = computed(() => period.value==='all'?'全部记录':period.value==='week'?'错题周报':'错题月报')
const dateRange = computed(() => report.value?.start ? report.value.start+' 至 '+report.value.end : '全部时间')
const bookOnly = computed(() => tab.value === 'book')
const label = id => bank.value?.knowledgePoints.find(p=>p.id===id)?.label || '知识点'
const guard = useDraftGuard(()=>!!busy.value)
async function canLeave() { return bankPanel.value ? bankPanel.value.canLeave() : guard() }
defineExpose({canLeave})

async function readReport() {
  report.value = null
  search.value = ''; type.value = ''; page.value = 1
  archived.value = null; archive.value = []
  const options = {params:query.value}
  const [data,history] = await Promise.all([
    request('get', path.value, null, options),
    period.value==='all'?[]:request('get',path.value+'/archives',null,{params:{period:period.value}}),
  ])
  report.value = data; archive.value = history
}
async function loadClass(fromDesk=false) {
  report.value=null; bank.value=null; students.value=[]; assignments.value=[]; source.value=null
  studentId.value=null; assignmentId.value=null; pointId.value=''; bankPoint.value=''
  if(!classId.value)return
  classPreference(props.accountId,{spaceId:spaceId.value,classId:classId.value})
  const root='/school/classes/'+classId.value
  const [people,tasks,library] = await Promise.all([
    request('get', root+'/students'), request('get',root+'/assignments'), request('get','/practice/classes/'+classId.value+'/bank')
  ])
  students.value=people; assignments.value=tasks.filter(t=>t.status==='published'); bank.value=library
  if(fromDesk && initial.query){
    const point=topicForQuery(initial.query, library.knowledgePoints)
    bankPoint.value=point
    if(tab.value!=='bank'){
      pointId.value=point
      studentId.value=[...people].sort((a,b)=>b.name.length-a.name.length).find(s=>initial.query.includes(s.name))?.id || null
    }
    notice.value='已打开「'+activeClass.value.name+'」的'+(tab.value==='bank'?'同类题库':title.value)+'，请核对当前筛选范围。'
  }
  await readReport()
}
async function loadSpace(fromDesk=false) {
  classes.value=[]; report.value=null; bank.value=null
  if(!spaceId.value)return
  classes.value=await request('get','/school/workspaces/'+spaceId.value+'/classes')
  const named=fromDesk&&initial.query ? classes.value.find(c=>initial.query.includes(c.name)) : null
  classId.value=(named || classes.value.find(c=>c.id===classId.value) || classes.value[0])?.id
  await loadClass(fromDesk)
}
function load() {
  run('载入班级与错题',async()=>{
    spaces.value=await request('get','/collaboration/workspaces')
    spaceId.value=(spaces.value.find(s=>s.id===spaceId.value)||spaces.value[0])?.id
    await loadSpace(true)
  })
}
async function changeScope(level,id) {
  if(busy.value || !await canLeave())return
  if(level==='space'){spaceId.value=id;classId.value=null;await run('载入教研空间',()=>loadSpace())}
  else {classId.value=id;await run('载入班级',()=>loadClass())}
}
async function selectTab(next, point='', item=null) {
  if(next===tab.value || busy.value || !await canLeave())return
  tab.value=next; notice.value='';error.value=''
  if(next==='bank'){source.value=item;bankPoint.value=point||pointId.value||report.value?.knowledgePoints[0]?.id||''}
  if(next==='report'&&period.value==='all') setFilter('period','week')
}
function setFilter(field,value) {
  if(busy.value)return
  const refs = {period,offset,studentId,assignmentId,pointId}
  refs[field].value=value
  if(field==='period') offset.value=0
  run('汇总已发布的作业反馈',readReport)
}
function analyze() {
  if(!canWrite.value||!report.value?.totals.count)return
  run('AI 正在整理错因与讲评建议',async()=>{
    const data=await request('post',path.value+'/ai',{basis:report.value.basis},{params:query.value})
    report.value.ai=data
    notice.value='AI 已整理本次筛选范围的建议。请结合学生的实际回答核对。'
  })
}
function plan() {
  const r=report.value, points=r.knowledgePoints
  const notes=r.ai?.topics.map(t=>[label(t.knowledgePointId),t.possibleCause,t.action,t.check].join('\n')) || r.advice
  const subjectIds=new Set(r.items.map(i=>i.subjectId))
  emit('prep',{title:points[0].label+' · 错题讲评', grade:activeClass.value.grade,
    subjectId:subjectIds.size===1?r.items[0].subjectId:undefined,
    objectives:'围绕'+points.slice(0,3).map(p=>p.label).join('、')+'复习。请学生解释判断依据，并完成一个新情境的迁移练习。',
    materials:[dateRange.value+' · 需巩固 '+r.totals.count+' 题次',r.ai?.summary,...notes].filter(Boolean).join('\n\n')})
}
onMounted(load)
</script>

<template>
  <main class="mistake-desk">
    <header class="md-head">
      <div><h1><el-icon><Collection/></el-icon>AI 错题与练习</h1><p>从教师已发布的作业反馈中，找到下一节课需要讲清的问题。</p></div>
      <div v-if="spaces.length" class="md-choices">
        <el-select aria-label="错题教研空间" :model-value="spaceId" :disabled="!!busy" @change="changeScope('space',$event)">
          <el-option v-for="s in spaces" :key="s.id" :label="s.name" :value="s.id"/>
        </el-select>
        <el-select v-if="classes.length" aria-label="错题班级" :model-value="classId" :disabled="!!busy" @change="changeScope('class',$event)">
          <el-option v-for="c in classes" :key="c.id" :label="c.name" :value="c.id"/>
        </el-select>
      </div>
    </header>
    <nav class="md-tabs" aria-label="错题与练习功能">
      <button v-for="(t,i) in mistakeTabs" :key="t.id" :class="{current:tab===t.id}" :disabled="!!busy" :aria-current="tab===t.id?'page':undefined" @click="selectTab(t.id)"><el-icon><component :is="[Collection,TrendCharts,EditPen][i]"/></el-icon>{{t.label}}</button>
      <span v-if="spaceId&&!canWrite">只读成员</span>
    </nav>
    <el-alert v-if="notice" :title="notice" type="success" @close="notice=''"/>
    <el-alert v-if="error" type="error" :closable="false"><template #title>{{error}} <el-button text @click="report ? run('刷新错题',readReport) : load()">重新读取</el-button></template></el-alert>
    <div v-if="busy" class="md-progress" role="status"><i/>{{busy}}…</div>
    <section v-if="!busy&&!error&&!activeClass" class="md-panel md-empty">
      <el-icon><Collection/></el-icon>
      <h2>{{spaces.length?'先建立一个教学班级':'先加入教师协作空间'}}</h2>
      <p>班级作业发布反馈后，系统会按题型与知识点整理错题。也可以先为已发布作业准备同类练习。</p>
      <el-button type="primary" @click="emit('open',spaces.length?'school':'collaboration')">{{spaces.length?'管理班级与作业':'创建或加入空间'}}</el-button>
    </section>
    <PracticeBank v-if="tab==='bank' && bank && activeClass" :key="activeClass.id" ref="bankPanel"
      :get-token="getToken" :class-id="classId" :bank="bank" :can-write="canWrite"
      :initial-point="bankPoint" :source="source" @update="bank=$event" @open="emit('open',$event)"/>
    <template v-else-if="activeClass && tab!=='bank'">
      <section class="md-bar">
        <div class="md-period">
          <button v-for="(text,id) in {all:'全部',week:'按周',month:'按月'}" :key="id" :class="{chosen:period===id}" :disabled="!!busy" @click="setFilter('period',id)">{{text}}</button>
        </div>
        <div v-if="period!=='all'" class="md-date">
          <button aria-label="上一期" :disabled="!!busy||offset<=-120" @click="setFilter('offset',offset-1)"><el-icon><ArrowLeft/></el-icon></button>
          <span>{{ report ? dateRange : '正在读取周期…' }}</span>
          <button aria-label="下一期" :disabled="!!busy||offset>=0" @click="setFilter('offset',offset+1)"><el-icon><ArrowRight/></el-icon></button>
          <button v-if="offset" :disabled="!!busy" @click="setFilter('offset',0)">本{{period==='week'?'周':'月'}}</button>
        </div>
        <el-select aria-label="按学生筛选" :model-value="studentId" placeholder="全部学生" filterable clearable :disabled="!!busy" @change="setFilter('studentId',$event)">
          <el-option v-for="s in students" :key="s.id" :value="s.id" :label="s.name"/>
        </el-select>
        <el-select aria-label="按知识点筛选" :model-value="pointId" placeholder="全部知识点" filterable clearable :disabled="!!busy" @change="setFilter('pointId',$event)">
          <el-option v-for="k in bank?.knowledgePoints" :key="k.id" :value="k.id" :label="k.label"/>
        </el-select>
        <el-select aria-label="按作业筛选" :model-value="assignmentId" placeholder="全部作业" filterable clearable :disabled="!!busy" @change="setFilter('assignmentId',$event)">
          <el-option v-for="a in assignments" :key="a.id" :value="a.id" :label="a.title"/>
        </el-select>
        <el-button aria-label="刷新错题" :icon="Refresh" circle :disabled="!!busy" @click="run('刷新错题',readReport)"/>
      </section>
      <template v-if="report">
        <section class="md-totals" aria-label="错题汇总">
          <div v-for="(v,k) in {需巩固题次:report.totals.count,需要纠正:report.totals.incorrect,部分掌握:report.totals.partial,涉及学生:report.totals.students,涉及知识点:report.knowledgePoints.length}" :key="k"><span>{{k}}</span><strong>{{v}}</strong></div>
        </section>
        <div class="md-columns">
          <div class="md-stack">
            <section v-if="bookOnly" class="md-panel">
              <header class="md-title"><h2>错题明细 <small>{{matches.length}}</small></h2>
                <el-input v-model="search" :prefix-icon="Search" placeholder="搜索题目、学生或原答" aria-label="搜索错题" clearable @input="page=1"/>
              </header>
              <div v-if="typeOptions.length" class="md-types">
                <button v-for="t in ['',...typeOptions]" :key="t" :class="{chosen:t===type}" @click="type=t;page=1">{{t||'全部题型'}}</button>
              </div>
              <p v-if="!matches.length" class="md-caption">{{report.items.length?'没有匹配的错题，请调整题型或关键词。':report.advice[0]}}</p>
              <article v-for="item in visible" :key="item.feedbackId+'-'+item.questionId" class="md-entry">
                <div class="md-meta"><span :class="item.status">{{item.status==='partial'?'部分掌握':'需要纠正'}}</span><b>{{item.studentName}}</b><span>{{item.assignmentTitle}}</span><time>{{showTime(item.createdAt)}}</time></div>
                <h3>{{item.prompt}}</h3>
                <div class="md-evidence"><p><b>作答摘录</b>{{item.evidenceQuote}}</p><p><b>教师建议</b>{{item.suggestion}}</p></div>
                <div class="md-meta"><span>{{item.questionType}}</span><button v-for="k in item.knowledgePoints" :key="k.id" class="md-link" :disabled="!!busy" @click="setFilter('pointId',k.id)">{{k.label}}</button>
                  <button v-if="canWrite" class="md-link end" :disabled="!!busy" @click="selectTab('bank',pointId||item.knowledgePointIds[0],item)">出同类题 <el-icon><ArrowRight/></el-icon></button>
                </div>
              </article>
              <el-pagination v-if="matches.length>8" v-model:current-page="page" layout="prev,pager,next" :pager-count="5" :total="matches.length" :page-size="8"/>
              <el-button v-if="!report.items.length" @click="emit('open','school')">查看班级作业</el-button>
            </section>
            <section v-else class="md-panel">
              <header class="md-title"><h2>{{title}} · 知识点分布</h2><small>{{report.totals.reviewed}} 个可判断题次</small></header>
              <p class="md-caption">按已发布反馈统计。每道题可关联多个知识点，总题次已去重。证据不足、待批改和未交作业不计入。</p>
              <div v-for="k in report.knowledgePoints" :key="k.id" class="md-topic">
                <header class="md-title"><h3>{{k.label}}</h3><small>{{k.students}} 人 · {{k.count}} 题次</small></header>
                <div class="md-track" :aria-label="'需要纠正 '+k.incorrect+'，部分掌握 '+k.partial"><i :style="{width:100*k.incorrect/report.totals.count+'%'}"/><i :style="{width:100*k.partial/report.totals.count+'%'}"/></div>
                <div class="md-meta"><span v-for="t in k.questionTypes" :key="t.label">{{t.label}} {{t.count}}</span><button class="md-link end" :disabled="!!busy" @click="selectTab('bank',k.id)">同类题库 <el-icon><ArrowRight/></el-icon></button></div>
                <p>{{k.advice}}</p>
              </div>
              <div v-if="report.knowledgePoints.length" class="md-meta"><span class="incorrect">需要纠正</span><span class="partial">部分掌握</span><button class="md-link end" @click="selectTab('book')">查看错题明细</button></div>
              <p v-else class="md-caption">{{report.advice[0]}}</p>
            </section>
            <section v-if="!bookOnly&&period!=='all'" class="md-panel">
              <header class="md-title"><h2><el-icon><Calendar/></el-icon>班级{{period==='week'?'周':'月'}}报存档</h2></header>
              <p class="md-caption">按北京时间自动归档已结束且有可判断题次的周期。以下为全班记录，不受上方学生、作业和知识点筛选影响。</p>
              <p v-if="!archive.length">暂无已归档报告。</p>
              <el-select v-else :model-value="archived?.start" placeholder="选择往期班级报告" aria-label="选择往期班级报告" @change="archived=archive.find(a=>a.start===$event)">
                <el-option v-for="a in archive" :key="a.start" :label="a.start+' 至 '+a.end+' · '+a.totals.count+' 题次需巩固'" :value="a.start"/>
              </el-select>
              <div v-if="archived"><p>共核对 {{archived.totals.reviewed}} 题次，涉及 {{archived.totals.students}} 名需巩固的学生。</p><p v-for="a in archived.advice" :key="a">{{a}}</p></div>
            </section>
          </div>
          <aside class="md-stack">
            <section class="md-panel md-ai">
              <header class="md-title"><h2><el-icon><MagicStick/></el-icon>AI 讲评助手</h2></header>
              <p class="md-caption">按筛选范围分析前 6 个高频知识点。只发送标签与汇总统计，不发送姓名、作答原文或照片。</p>
              <el-button v-if="canWrite" type="primary" :icon="MagicStick" :disabled="!!busy||!report.totals.count" :loading="busy.startsWith('AI')" @click="analyze">{{report.ai?'重新分析':'AI 整理错因与建议'}}</el-button>
              <template v-if="report.ai">
                <h3>本期观察</h3><p>{{report.ai.summary}}</p>
                <details v-for="(t,i) in report.ai.topics" :key="t.knowledgePointId" :open="i===0">
                  <summary>{{label(t.knowledgePointId)}}</summary>
                  <p><b>待核实的错因</b>{{t.possibleCause}}</p>
                  <p><b>课堂讲评</b>{{t.action}}</p>
                  <p><b>检验追问</b>{{t.check}}</p>
                  <button class="md-link" @click="selectTab('bank',t.knowledgePointId)">去备同类题 <el-icon><ArrowRight/></el-icon></button>
                </details>
                <small>生成于 {{showTime(report.ai.createdAt)}} · 请结合原答核实</small>
              </template>
              <template v-else><h3>基础复习建议</h3><p v-for="a in report.advice" :key="a">{{a}}</p></template>
              <el-button v-if="report.totals.count" plain :disabled="!!busy" @click="plan">带入讲评备课包</el-button>
            </section>
            <section v-if="bookOnly && report.knowledgePoints.length" class="md-panel">
              <header class="md-title"><h2>高频知识点</h2><button class="md-link" @click="selectTab('report')">周期报告</button></header>
              <button v-for="k in report.knowledgePoints.slice(0,5)" :key="k.id" class="md-rank" :disabled="!!busy" @click="setFilter('pointId',k.id)">
                <span>{{k.label}}</span><b>{{k.count}} 题次</b><div class="md-track"><i :style="{width:100*k.count/report.totals.count+'%'}"/></div>
              </button>
            </section>
            <p class="md-caption">统计以所选时段末的最近一次提交及其最新发布反馈为准。题型根据原题文字初步归类。搜索框和题型标签只筛选明细。</p>
          </aside>
        </div>
      </template>
    </template>
  </main>
</template>
