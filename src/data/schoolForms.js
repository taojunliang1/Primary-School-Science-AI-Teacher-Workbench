export const reviewStatuses = [{value:'correct',label:'证据支持正确'},{value:'partial',label:'部分掌握'},{value:'incorrect',label:'需要纠正'},{value:'insufficient',label:'证据不足'}]
export function reviewDraft(submission, assignment) {
  return JSON.parse(JSON.stringify(submission.review?.content || {
    transcripts:(submission.images||[]).map(i=>({imageIndex:i.index,text:'',legibility:'unreadable'})),
    results:assignment.questions.map(q=>({questionId:q.id,status:'insufficient',source:'none',imageIndex:null,evidenceQuote:'',location:'',suggestion:''})),
    summary:'',nextSteps:[''],
  }))
}
export function reviewProblem(form, submittedText='') {
  if(!form?.summary?.trim()||!form.nextSteps?.length||form.nextSteps.some(s=>!s.trim()))return '请填写综合反馈和下一步学习行动。'
  for(const row of form.results||[]){
    if(!row.suggestion?.trim())return '请为每道题填写具体的学习建议。'
    const transcript=form.transcripts.find(t=>t.imageIndex===row.imageIndex)
    if(row.source==='image'&&!transcript)return '请选择对应的证据图片。'
    if(row.source!=='image'&&row.imageIndex!=null)return '文字或无证据来源不能关联图片编号。'
    if(row.source==='none'&&row.evidenceQuote)return '无可靠证据时请清空引用，并选择证据不足。'
    const source=row.source==='text'?submittedText:row.source==='image'?transcript?.text:''
    if(row.evidenceQuote&&(!source||!source.includes(row.evidenceQuote)))return '证据必须逐字引用所选文字或图片转录。'
    if(row.status!=='insufficient'&&(!row.evidenceQuote?.trim()||row.source==='none'||row.evidenceQuote.includes('[无法辨认]')))return '正确、部分掌握或需要纠正的判断必须有可核对的原文证据。'
    if(row.status!=='insufficient'&&row.source==='image'&&(!row.location?.trim()||!transcript||transcript.legibility==='unreadable'))return '无法辨认的照片不能作为结论依据，请选择证据不足。'
  }
  return ''
}
export function newKnowledgePoint(label='') {
 const bytes=new Uint8Array(16)
 globalThis.crypto.getRandomValues(bytes)
 return {id:'kp_'+Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join(''),label}
}
export function classKnowledgePoints(assignments) {
 const points=new Map()
 for(const assignment of assignments||[])for(const point of assignment.knowledgePoints||[]){
  if(point.id&&point.label?.trim()&&!points.has(point.id))points.set(point.id,{id:point.id,label:point.label})
 }
 return [...points.values()]
}
export function reuseKnowledgePoint(form,point) {
 if(!point?.id||!point.label?.trim()||form.knowledgePoints.some(k=>k.id===point.id))return false
 const empty=form.knowledgePoints.find(k=>!k.label.trim())
 if(empty){
  const oldId=empty.id
  Object.assign(empty,{id:point.id,label:point.label})
  for(const question of form.questions)question.knowledgePointIds=[...new Set(question.knowledgePointIds.map(id=>id===oldId?point.id:id))]
 }else{
  if(form.knowledgePoints.length>=20)return false
  form.knowledgePoints.push({id:point.id,label:point.label})
 }
 return true
}
export function blankAssignment() {
 const point=newKnowledgePoint()
 return {title:'',instructions:'',subjectId:'primary-science',dueAt:null,knowledgePoints:[point],questions:[{id:'q1',prompt:'',referenceAnswer:'',knowledgePointIds:[point.id]}]}
}
export function assignmentProblem(form){
 if(!form.title?.trim())return '请填写作业标题。'
 if(!form.knowledgePoints.length||form.knowledgePoints.some(k=>!k.label.trim()||!k.id.match(/^[A-Za-z0-9_-]{1,48}$/)))return '请填写知识点名称和有效编号。'
 if(new Set(form.knowledgePoints.map(k=>k.id)).size!==form.knowledgePoints.length)return '知识点编号不能重复。'
 if(!form.questions.length||form.questions.some(q=>!q.prompt.trim()||!q.referenceAnswer.trim()||!q.knowledgePointIds.length))return '每道题都需要题目、标准答案和关联知识点。'
 const ids=new Set(form.knowledgePoints.map(k=>k.id));if(form.questions.some(q=>q.knowledgePointIds.some(id=>!ids.has(id))))return '有题目引用已移除的知识点，请重新选择。'
 return ''
}
