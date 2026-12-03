import test from 'node:test'
import assert from 'node:assert/strict'
import { reactive } from 'vue'
import { blankAssignment, assignmentProblem, reviewDraft, reviewProblem, classKnowledgePoints, reuseKnowledgePoint } from '../src/data/schoolForms.js'
import { familyRoute, familyRole, teacherSessionKey, familySessionKey, persistRoleSession } from '../src/data/workspaceApi.js'
test('family routing is resolved independently and session keys cannot overlap',()=>{
 assert.equal(familyRoute('#join?code=private'),true);assert.equal(familyRoute('#family'),true)
 assert.equal(familyRoute('#school'),false);assert.equal(familyRole('teacher'),false)
 assert.equal(familyRole('parent'),true);assert.notEqual(teacherSessionKey,familySessionKey)
})

test('adopting or restoring an identity removes the opposite role session in the current tab',()=>{
 const data=new Map([[teacherSessionKey,'old-teacher'],[familySessionKey,'old-family']])
 const storage={removeItem:key=>data.delete(key),setItem:(key,value)=>data.set(key,value)}
 persistRoleSession('parent','parent-session',storage)
 assert.equal(data.has(teacherSessionKey),false);assert.equal(data.get(familySessionKey),'parent-session')
 persistRoleSession('teacher','teacher-session',storage)
 assert.equal(data.has(familySessionKey),false);assert.equal(data.get(teacherSessionKey),'teacher-session')
 assert.throws(()=>persistRoleSession('unsupported','token',storage),/不受支持/)
 assert.equal(data.get(teacherSessionKey),'teacher-session')
})
test('assignments reject missing reference answers and dangling knowledge points',()=>{
 const a=blankAssignment();assert.match(assignmentProblem(a),/标题/)
 a.title='空气';a.knowledgePoints[0].label='空气占据空间';a.questions[0].prompt='解释纸巾未湿';a.questions[0].referenceAnswer='空气占据杯内空间';assert.equal(assignmentProblem(a),'')
 a.questions[0].knowledgePointIds=['removed'];assert.match(assignmentProblem(a),/已移除/)
 a.knowledgePoints.push({...a.knowledgePoints[0]});assert.match(assignmentProblem(a),/不能重复/)
})

test('different assignments start with independent concept IDs and matching question references',()=>{
 const a=blankAssignment(),b=blankAssignment()
 assert.notEqual(a.knowledgePoints[0].id,b.knowledgePoints[0].id)
 assert.match(a.knowledgePoints[0].id,/^[A-Za-z0-9_-]{1,48}$/)
 assert.deepEqual(a.questions[0].knowledgePointIds,[a.knowledgePoints[0].id])
})

test('reusing a classroom concept replaces an empty point and preserves all question references',()=>{
 const form=blankAssignment(),oldId=form.knowledgePoints[0].id,existing={id:'air-space',label:'空气占据空间'}
 form.questions.push({id:'q2',knowledgePointIds:[oldId,'air-space']})
 assert.equal(reuseKnowledgePoint(form,existing),true)
 assert.equal(form.knowledgePoints.length,1)
 assert.notEqual(form.knowledgePoints[0],existing)
 for(const q of form.questions)assert.deepEqual(q.knowledgePointIds,['air-space'])
 assert.equal(reuseKnowledgePoint(form,existing),false)
})

test('classroom concepts deduplicate by ID and reuse never overwrites a different named concept',()=>{
 const points=classKnowledgePoints([{knowledgePoints:[{id:'air',label:'空气'},{id:'water',label:'水'}]},{knowledgePoints:[{id:'air',label:'空气'}]}])
 assert.deepEqual(points.map(p=>p.id),['air','water'])
 const form=blankAssignment();form.knowledgePoints[0].label='电路'
 const originalId=form.knowledgePoints[0].id
 assert.equal(reuseKnowledgePoint(form,points[0]),true)
 assert.equal(form.knowledgePoints[0].label,'电路')
 assert.deepEqual(form.questions[0].knowledgePointIds,[originalId])
 assert.equal(form.knowledgePoints[1].id,'air')
})
test('manual review starts with insufficient evidence instead of invented correct answers',()=>{
 const r=reviewDraft({images:[{index:1}],review:null},blankAssignment())
 assert.equal(r.results[0].status,'insufficient');assert.equal(r.transcripts[0].legibility,'unreadable')
 assert.equal(r.results[0].evidenceQuote,'');assert.match(reviewProblem(r),/综合反馈/)
})
const complete=()=>({transcripts:[{imageIndex:1,text:'纸巾干燥',legibility:'clear'}],results:[{questionId:'q1',status:'correct',source:'image',imageIndex:1,evidenceQuote:'纸巾干燥',location:'第一行',suggestion:'补画杯内空气位置'}],summary:'有观察证据',nextSteps:['比较倾斜杯子的现象']})
test('published feedback requires matching source quote and readable located image evidence',()=>{
 const r=complete();assert.equal(reviewProblem(r),'')
 r.results[0].evidenceQuote='纸巾湿了';assert.match(reviewProblem(r),/逐字/)
 r.results[0].evidenceQuote='纸巾干燥';r.transcripts[0].legibility='unreadable';assert.match(reviewProblem(r),/无法辨认/)
 r.results[0].status='insufficient';assert.equal(reviewProblem(r),'')
})
test('text evidence cannot accidentally cite a different image transcript',()=>{
 const r=complete();r.results[0].source='text';r.results[0].imageIndex=null;assert.match(reviewProblem(r,'水进入了杯子'),/逐字/)
 assert.equal(reviewProblem(r,'我的记录：纸巾干燥'),'')
})
test('review draft clones Vue reactive feedback without changing persisted content',()=>{
 const original=reactive({images:[],review:{content:complete()}}),draft=reviewDraft(original,blankAssignment())
 draft.results[0].suggestion='新建议';assert.equal(original.review.content.results[0].suggestion,'补画杯内空气位置')
})
