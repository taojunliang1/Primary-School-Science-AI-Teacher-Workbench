<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessageBox } from 'element-plus'
import { Delete, EditPen, MagicStick, Refresh } from '@element-plus/icons-vue'
import { useDraftGuard, useWorkspaceIO } from '../data/workspaceApi'
import { describeDraftError } from '../data/teachingDesk'

const props=defineProps({getToken:Function, classId:Number, bank:Object, initialPoint:String, source:Object, canWrite:Boolean})
const emit=defineEmits(['update','open'])
const {request,run,busy,notice,error}=useWorkspaceIO(props.getToken)
const root='/practice/classes/'+props.classId
const types=['实验设计','数据分析','解释现象','观察记录','概念辨析','科学应用']
const pointId=ref(props.initialPoint||props.bank.knowledgePoints[0]?.id||'')
const point=computed(()=>props.bank.knowledgePoints.find(k=>k.id===pointId.value))
const stats=computed(()=>props.bank.stats.find(s=>s.knowledgePointId===pointId.value))
const source=ref(props.source), count=ref(3), type=ref(source.value?.questionType||'')
const drafts=ref([]), checked=ref(false), history=ref(false), page=ref(1)
const questions=computed(()=>props.bank.questions.filter(q=>q.knowledgePointId===pointId.value && (!type.value||q.questionType===type.value) && (history.value||q.active)))
const problem=computed(()=>describeDraftError(drafts.value))
const canLeave=useDraftGuard(()=>!!drafts.value.length||!!busy.value)
defineExpose({canLeave})
watch(drafts,()=>{checked.value=false},{deep:true,flush:'sync'})
watch([type,pointId,history],()=>{page.value=1})
function resetSource() {source.value=null; type.value=''; notice.value='';error.value=''}
function choosePoint(id) {
  pointId.value=id
  if(!source.value?.knowledgePointIds.includes(id))resetSource()
}
function addManual(){
  drafts.value.push({prompt:'',options:['','','',''],answerIndex:null,explanation:'',questionType:type.value||'科学应用'})
}
function generate(){
  const payload={knowledgePointId:pointId.value,count:count.value,questionType:type.value||undefined}
  if(source.value)Object.assign(payload,{assignmentId:source.value.assignmentId,questionId:source.value.questionId})
  run('AI 正在设计不同情境的同类题',async()=>{
    const result=await request('post',root+'/generate',payload)
    drafts.value=result.questions
    const summary=result.questions.length<payload.count
      ? '本次请求 '+payload.count+' 题，仅 '+result.questions.length+' 题通过初筛。'
      : '草稿已生成。'
    notice.value=summary+'请逐题核对科学性、题型、选项和解析。'
  })
}
async function discard(){
  if(!await canLeave())return
  drafts.value=[];error.value='';notice.value=''
}
function publish(){
  if(problem.value||!checked.value)return
  run('保存题目',async()=>{
    const n=drafts.value.length
    const result=await request('post',root+'/bank',{knowledgePointId:pointId.value,questions:drafts.value,confirmed:true})
    emit('update',result)
    drafts.value=[];history.value=false;page.value=1;resetSource()
    notice.value='已入库 '+n+' 题。学生可从家庭入口的「同类练习」按知识点和题型抽题。'
  })
}
function refresh(){run('刷新题库',async()=>{emit('update',await request('get',root+'/bank'));page.value=1})}
async function retire(q){
  try{await ElMessageBox.confirm('下架后将不再抽取这道题。包含它的未交卷练习需要重新抽题，已交卷记录保留。','下架题目',{confirmButtonText:'确认下架',cancelButtonText:'取消'})}
  catch{return}
  run('更新题库',async()=>{
    emit('update',await request('delete',root+'/bank/'+q.id))
    page.value=1;notice.value='题目已下架，历史答题记录保留。'
  })
}
</script>
<template>
  <div class="md-stack">
    <section v-if="!point" class="md-panel md-empty">
      <h2>先为班级作业设置知识点</h2>
      <p>发布作业后，就能根据教师原题生成变式题，也可以手动录入习题。</p>
      <el-button type="primary" @click="emit('open','school')">查看班级作业</el-button>
    </section>
    <template v-else>
      <section class="md-panel">
        <header class="md-title"><h2>班级同类题库</h2><el-button :icon="Refresh" :disabled="!!busy||!!drafts.length" @click="refresh">刷新题库</el-button></header>
        <div class="md-bar">
          <el-select :model-value="pointId" aria-label="出题知识点" :disabled="!!busy||!!drafts.length" filterable @change="choosePoint">
            <el-option v-for="k in bank.knowledgePoints" :key="k.id" :value="k.id" :label="k.label+' · '+k.available+' 题'"/>
          </el-select>
          <el-select v-model="type" aria-label="练习题型" placeholder="全部题型" clearable :disabled="!!source||!!busy||!!drafts.length">
            <el-option v-for="t in types" :key="t" :value="t" :label="t"/>
          </el-select>
          <template v-if="canWrite&&!drafts.length">
            <el-input-number v-model="count" aria-label="生成题量" :min="1" :max="5" :precision="0" :disabled="!!busy"/>
            <el-button type="primary" :icon="MagicStick" :loading="busy.startsWith('AI')" :disabled="!!busy||!count" @click="generate">AI 生成同类题</el-button>
            <el-button :icon="EditPen" :disabled="!!busy" @click="addManual">手动录题</el-button>
          </template>
        </div>
        <p v-if="source" class="md-source"><b>参照错题</b>　{{source.prompt}} <button v-if="!drafts.length" :disabled="!!busy" class="md-link" @click="resetSource">取消指定原题</button></p>
        <p class="md-caption" v-if="canWrite">DeepSeek 根据教师原题、年级、知识点和题型生成 1–5 道单选题，无需学生原答。未指定原题时优先参考本班错题。</p>
        <div class="md-meta"><b>本知识点</b><span>{{point.available}} 题可练</span><span>{{stats?.students||0}} 人参与</span><span>累计作答 {{point.attempts}} 题次</span><span v-if="point.attempts">答对 {{point.correct}} 题次 · 正确率 {{Math.round(point.correct/point.attempts*100)}}%</span></div>
      </section>
      <el-alert v-if="error" type="error" :title="error" :closable="false"/>
      <el-alert v-if="notice" type="success" :title="notice" @close="notice=''"/>
      <p v-if="busy" role="status" class="md-progress"><i/>{{busy}}…</p>
      <section v-if="drafts.length" class="md-panel">
        <header class="md-title"><h2>待审核草稿 · {{drafts.length}} 题</h2><el-button :disabled="!!busy" @click="discard">放弃草稿</el-button></header>
        <article v-for="(q,i) in drafts" :key="i" class="md-editor">
          <div class="md-title"><h3>第 {{i+1}} 题</h3>
            <el-select v-model="q.questionType" :disabled="!!busy" aria-label="核对题型"><el-option v-for="t in types" :key="t" :value="t" :label="t"/></el-select>
            <el-button v-if="drafts.length>1" :icon="Delete" text type="danger" :disabled="!!busy" @click="drafts.splice(i,1)">移除</el-button>
          </div>
          <el-input v-model="q.prompt" type="textarea" :disabled="!!busy" placeholder="输入完整题干" aria-label="题干" :autosize="{minRows:2,maxRows:6}" maxlength="1200"/>
          <div class="md-opt-grid">
            <label v-for="(_,j) in q.options" :key="j"><span>{{'ABCD'[j]}}</span><el-input v-model="q.options[j]" type="textarea" :autosize="{minRows:1,maxRows:5}" :disabled="!!busy" :placeholder="'选项 '+'ABCD'[j]" :aria-label="'选项 '+'ABCD'[j]" maxlength="300"/></label>
          </div>
          <div class="md-meta"><b>正确答案</b><el-radio-group v-model="q.answerIndex" :disabled="!!busy" aria-label="正确答案"><el-radio-button v-for="(l,j) in ['A','B','C','D']" :key="l" :value="j">{{l}}</el-radio-button></el-radio-group></div>
          <el-input v-model="q.explanation" type="textarea" :disabled="!!busy" placeholder="说明判断依据，并解释一个容易混淆的选项" aria-label="题目解析" :autosize="{minRows:2,maxRows:6}" maxlength="1000"/>
        </article>
        <p v-if="problem" class="md-caption">{{problem}}</p>
        <div class="md-actions">
          <el-button v-if="drafts.length<10" :disabled="!!busy" @click="addManual">再加一题</el-button>
          <el-checkbox v-model="checked" :disabled="!!busy||!!problem">已核对题型、题干、答案及解析</el-checkbox>
          <el-button type="primary" :disabled="!!busy||!!problem||!checked" @click="publish">确认入库，供本班练习</el-button>
        </div>
      </section>
      <section v-else class="md-panel">
        <header class="md-title"><h2>练习题目 <small>{{questions.length}}</small></h2><el-checkbox v-model="history" :disabled="!!busy">显示已下架</el-checkbox></header>
        <p class="md-caption">学生在家庭入口按知识点随机抽取 1–10 题。优先抽取未做题，再复习上次答错的题。交卷后可查看解析。</p>
        <p v-if="!questions.length">当前筛选范围还没有题目。{{canWrite?'可切换题型、生成同类题或手动录入。':'请等待教师审核入库。'}}</p>
        <article v-for="q in questions.slice((page-1)*8,page*8)" :key="q.id" class="md-entry">
          <div class="md-meta"><b>{{q.questionType}}</b><span>{{q.active?'可练习':'已下架'}}</span><span>{{q.attempts?'答对 '+q.correct+' / '+q.attempts+' 题次':'尚未作答'}}</span>
            <button v-if="q.active&&canWrite" class="md-link end" :disabled="!!busy" @click="retire(q)">下架</button>
          </div>
          <h3>{{q.prompt}}</h3>
          <div class="md-opt-grid"><span v-for="(o,j) in q.options" :key="j" :class="{right:j===q.answerIndex}">{{'ABCD'[j]}}. {{o}}</span></div>
          <details><summary>答案与解析</summary><p>{{'ABCD'[q.answerIndex]}} · {{q.explanation}}</p></details>
        </article>
        <el-pagination v-if="questions.length>8" v-model:current-page="page" layout="prev,pager,next" :pager-count="5" :total="questions.length" :page-size="8"/>
      </section>
    </template>
  </div>
</template>
