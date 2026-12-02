import test from 'node:test'
import assert from 'node:assert/strict'
import { reactive } from 'vue'
import { diagnosisDraft, evidenceProblem, diagnosisError } from '../src/data/diagnosisApi.js'

const record = () => ({
  id: 5, revision: 2, rubricRevision: 1, basis: 'a'.repeat(64), studentAlias: '第3小组',
  transcripts: [{imageIndex:1,text:'断开支路甲，支路乙灯泡仍亮。',legibility:'clear'}],
  results: [{criterionIndex:0,status:'meets',imageIndex:1,evidenceQuote:'支路乙灯泡仍亮',location:'第2行',suggestion:'解释为何乙仍有完整回路。'}],
  summary:'记录能支持独立支路的判断。',nextSteps:['画出闭合回路。'],
  images:[{url:'/private/image'}],status:'draft',stale:false,
})

test('confirmation drafts only include editable payload and do not mutate saved evidence',()=>{
  const saved=reactive(record()),draft=diagnosisDraft(saved)
  assert.equal(draft.id,undefined)
  assert.equal(draft.images,undefined)
  assert.equal(draft.status,undefined)
  draft.transcripts[0].text='教师核对后的转录'
  assert.equal(saved.transcripts[0].text,'断开支路甲，支路乙灯泡仍亮。')
})

test('positive judgment must cite exact matching evidence from the selected readable image',()=>{
  const draft=diagnosisDraft(record())
  assert.equal(evidenceProblem(draft),'')
  draft.results[0].evidenceQuote='甲乙灯泡都不亮'
  assert.match(evidenceProblem(draft),/原文/)
  draft.results[0].evidenceQuote='支路乙灯泡仍亮'
  draft.results[0].imageIndex=2
  assert.match(evidenceProblem(draft),/对应图片/)
  draft.results[0].imageIndex=1
  draft.transcripts[0].legibility='unreadable'
  assert.match(evidenceProblem(draft),/无法可靠识读/)
})

test('insufficient evidence can be saved without fabricated quote but with actionable follow-up',()=>{
  const draft=diagnosisDraft(record())
  Object.assign(draft.results[0],{status:'insufficient',imageIndex:null,evidenceQuote:'',location:'',suggestion:'补拍能读清数据的照片。'})
  assert.equal(evidenceProblem(draft),'')
  draft.results[0].suggestion=''
  assert.match(evidenceProblem(draft),/补充/)
})

test('PNG download JSON error blob is presented as the actual server error',async()=>{
  assert.equal(await diagnosisError({response:{data:new Blob([JSON.stringify({detail:'量表已更新，请重新诊断'})])}}),'量表已更新，请重新诊断')
  assert.match(await diagnosisError({code:'ECONNABORTED'}),/刷新历史记录/)
})
