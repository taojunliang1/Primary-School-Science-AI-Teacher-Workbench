<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { Collection, EditPen, Reading, Refresh } from '@element-plus/icons-vue'
import FamilyPractice from './FamilyPractice.vue'
import SubmissionDetail from './SubmissionDetail.vue'
import { encodeChatImage } from '../data/chatApi'
import { familyRole, familySessionKey, teacherSessionKey, persistRoleSession, showTime, useDraftGuard, useWorkspaceIO } from '../data/workspaceApi'
const token=ref(''),account=ref(null),restoring=ref(true)
let photoSequence=0
const {busy,error,notice,request,run}=useWorkspaceIO(()=>token.value)
const code=ref(new URLSearchParams(location.hash.split('?')[1]||'').get('code')||''),invite=ref(null),authMode=ref('login'),username=ref(''),password=ref(''),name=ref('')
const students=ref([]),studentId=ref(null),assignments=ref([]),assignment=ref(null),attempts=ref([]),selectedAttempt=ref(null),detail=ref(null),analysis=ref(null),text=ref(''),files=ref([]),aiConsent=ref(false),photoInput=ref(null)
const selectedStudent=computed(()=>students.value.find(s=>s.id===studentId.value))
const mode=ref('homework'),practice=ref(null)
const learningModes = [
  { id: 'homework', label: '作业与反馈', icon: Reading },
  { id: 'mistakes', label: '错题本', icon: Collection },
  { id: 'practice', label: '同类练习', icon: EditPen },
]
const guard=useDraftGuard(()=>!!busy.value||!!text.value.trim()||!!files.value.length)
async function canLeaveHomework(){if(detail.value&&!await detail.value.canLeave())return false;return guard()}
async function canLeave(){if(practice.value&&!await practice.value.canLeave())return false;return canLeaveHomework()}
defineExpose({canLeave})
function clearFiles(){files.value.forEach(i=>URL.revokeObjectURL(i.url));files.value=[]}
function clearLearning(){mode.value='homework';students.value=[];studentId.value=null;assignments.value=[];assignment.value=null;attempts.value=[];selectedAttempt.value=null;analysis.value=null;text.value='';clearFiles();aiConsent.value=false}
async function loadStudents(){students.value=await request('get','/school/family/students');studentId.value=students.value[0]?.id??null;if(studentId.value)await loadStudent()}
async function loadStudent(){assignments.value=[];analysis.value=null;assignment.value=null;attempts.value=[];selectedAttempt.value=null;text.value='';clearFiles();aiConsent.value=false;[assignments.value,analysis.value]=await Promise.all([request('get',`/school/students/${studentId.value}/assignments`),request('get',`/school/students/${studentId.value}/analysis`)])}
async function inspect(){invite.value=null;if(!code.value.trim())return;await run('核验邀请',async()=>{invite.value=await request('post','/collaboration/invitations/inspect',{code:code.value.trim()});notice.value='邀请有效，请注册独立账号或登录已有同角色账号后接受。'})}
async function adopt(result,joined=false){
 const user=result.user;if(user.role!=='teacher'&&!familyRole(user.role))throw new Error('账号角色不受支持，请联系教师。')
 clearLearning();token.value=result.access_token;account.value=user;password.value='';persistRoleSession(user.role,token.value)
 if(user.role==='teacher'){if(joined||!code.value){token.value='';location.hash='home'}else notice.value='已登录教师账号，请接受下方教师邀请。';return}
 await loadStudents()
 if(joined){code.value='';invite.value=null;location.hash='family';notice.value='已加入，当前账号仅可查看已关联的孩子。'}
}
async function login(){if(!username.value.trim()||!password.value)return;await run('登录',async()=>{await adopt(await request('post','/auth/login',{username:username.value.trim(),password:password.value}))});password.value=''}
async function register(){if(!invite.value||!name.value.trim()||password.value.length<8||!username.value.trim())return;await run('创建受邀账号',async()=>{await adopt(await request('post','/collaboration/invitations/register',{code:code.value.trim(),username:username.value.trim(),password:password.value,name:name.value.trim()}),true)});password.value=''}
async function accept(){if(!await canLeave())return;await run('接受邀请',async()=>{await adopt(await request('post','/collaboration/invitations/accept',{code:code.value.trim()}),true)})}
async function logout(){if(!await canLeave())return;const role=account.value?.role;token.value='';account.value=null;clearLearning();sessionStorage.removeItem(role==='teacher'?teacherSessionKey:familySessionKey);notice.value='已退出。';error.value=''}
async function restore(){restoring.value=true;await run('恢复登录',async()=>{const savedKey=sessionStorage.getItem(familySessionKey)?familySessionKey:code.value?teacherSessionKey:familySessionKey;const saved=sessionStorage.getItem(savedKey);if(!saved)return;token.value=saved;try{const user=await request('get','/auth/account');if(!familyRole(user.role)&&!(code.value&&user.role==='teacher'))throw new Error('请使用家长或学生账号登录家庭入口。');account.value=user;persistRoleSession(user.role,saved);if(familyRole(user.role))await loadStudents()}catch(cause){token.value='';account.value=null;sessionStorage.removeItem(savedKey);throw cause}});restoring.value=false;if(code.value)await inspect()}
async function chooseStudent(id){if(!await canLeave())return;studentId.value=id;await run('载入孩子的作业',loadStudent)}
async function chooseAssignment(a,submissionId=null){
 if(busy.value||!await canLeaveHomework())return
 mode.value='homework';assignment.value=a;selectedAttempt.value=null;attempts.value=[];text.value='';clearFiles();aiConsent.value=false
 await run('载入历次提交',async()=>{
  attempts.value=await request('get',`/school/students/${studentId.value}/assignments/${a.id}/submissions`)
  if(attempts.value.some(row=>row.id===submissionId)){
    selectedAttempt.value=submissionId
    await nextTick()
    detail.value?.$el?.scrollIntoView?.({block:'start'})
  }
 })
}
function openOriginal(item){
 const original=assignments.value.find(a=>a.id===item.assignmentId)
 if(original)void chooseAssignment(original,item.submissionId)
 else error.value='作业记录已更新，请在“作业与反馈”中刷新后查看。'
}
async function chooseAttempt(a){if(detail.value&&!await detail.value.canLeave())return;selectedAttempt.value=a.id}
function addPhotos(event){const chosen=[...(event.target.files||[])];event.target.value='';for(const file of chosen){if(files.value.length>=2){error.value='每次最多选择2张照片。';break}if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>5*1024*1024){error.value='请选择每张5 MB以内的JPEG、PNG或WebP照片。';continue}files.value.push({file,url:URL.createObjectURL(file),id:++photoSequence})}}
function removePhoto(id){const i=files.value.find(x=>x.id===id);if(i)URL.revokeObjectURL(i.url);files.value=files.value.filter(x=>x.id!==id)}
async function submit(){if(!text.value.trim()&&!files.value.length)return;const chosen=[...files.value];await run('提交作业',async()=>{const images=await Promise.all(chosen.map(async i=>({filename:i.file.name.replace(/\.[^.]+$/,'').slice(0,100)+'.jpg',contentBase64:await encodeChatImage(i.file,1800)})));const result=await request('post',`/school/students/${studentId.value}/assignments/${assignment.value.id}/submissions`,{text:text.value.trim(),images,aiConsent:aiConsent.value});text.value='';clearFiles();aiConsent.value=false;attempts.value=await request('get',`/school/students/${studentId.value}/assignments/${assignment.value.id}/submissions`);selectedAttempt.value=result.id;notice.value='作业已提交。每次提交独立保留，请等待教师发布反馈。'})}
async function refresh(){
 if(mode.value!=='homework'&&practice.value)return practice.value.refresh()
 if(!await canLeaveHomework())return
 await run('刷新家庭记录',async()=>{if(studentId.value){const current=assignment.value?.id;await loadStudent();if(current){assignment.value=assignments.value.find(a=>a.id===current)||null;if(assignment.value)attempts.value=await request('get',`/school/students/${studentId.value}/assignments/${current}/submissions`)}}else await loadStudents()})
}
async function hashChanged(){const next=new URLSearchParams(location.hash.split('?')[1]||'').get('code')||'';if(next&&next!==code.value){code.value=next;await inspect()}}
onMounted(()=>{void restore();window.addEventListener('hashchange',hashChanged)});onBeforeUnmount(()=>{clearFiles();window.removeEventListener('hashchange',hashChanged)})
</script>
<template><div class="family-shell"><header class="family-header"><div><h1>科学学习 · 家校协同</h1><small>独立账号，只查看与自己关联的学习记录</small></div><div class="collab-row"><span v-if="account">{{ account.name }} · {{ {teacher:'教师',parent:'家长',student:'学生'}[account.role] }}</span><el-button v-if="account" :disabled="!!busy" @click="logout">退出登录</el-button><a href="#home">教师工作台</a></div></header>
<div v-if="restoring" class="family-auth" role="status">正在确认账号…</div><template v-else><div v-if="!account||code" class="family-auth"><h2>{{ code?'接受邀请':'家庭账号登录' }}</h2><p class="collab-muted">新账号需由教师发出的邀请创建。家长与学生使用各自账号，不能互相借用登录信息。</p><label>邀请代码（注册或加入时填写）</label><el-input aria-label="邀请代码" v-model="code" type="password" show-password autocomplete="off" placeholder="粘贴教师提供的邀请代码" :disabled="!!busy" @input="invite=null"/><el-button :disabled="!!busy||!code.trim()" @click="inspect">核验邀请</el-button><el-alert v-if="invite" :title="invite.workspaceName+' · '+({teacher:'教师',parent:'家长',student:'学生'}[invite.accountRole])+'邀请，有效期至'+showTime(invite.expiresAt)" type="success" :closable="false"/>
<template v-if="!account"><el-radio-group v-model="authMode" :disabled="!!busy"><el-radio-button value="login">已有账号登录</el-radio-button><el-radio-button value="register">凭邀请注册</el-radio-button></el-radio-group><form class="collab-form" @submit.prevent="authMode==='register'?register():login()"><div v-if="authMode==='register'"><label>显示姓名</label><el-input aria-label="显示姓名" v-model="name" autocomplete="name" maxlength="80" required :disabled="!!busy"/></div><div><label>用户名</label><el-input aria-label="用户名" v-model="username" autocomplete="username" maxlength="64" required :disabled="!!busy"/></div><div><label>密码{{ authMode==='register'?'（至少8位）':'' }}</label><el-input aria-label="密码" v-model="password" type="password" show-password :autocomplete="authMode==='register'?'new-password':'current-password'" maxlength="128" required :disabled="!!busy"/></div><el-button native-type="submit" type="primary" :disabled="!!busy||!username.trim()||!password||(authMode==='register'&&(!invite||!name.trim()||password.length<8))">{{ authMode==='register'?'注册并接受邀请':'登录账号' }}</el-button></form></template>
<template v-else><p>当前登录：{{ account.name }}。请确认邀请角色与当前账号一致。</p><el-button type="primary" :disabled="!!busy||!invite||invite.accountRole!==account.role" @click="accept">接受邀请并关联</el-button><p v-if="invite&&invite.accountRole!==account.role" class="collab-muted">账号角色与邀请不同，请退出后使用对应角色账号或凭邀请注册。</p></template></div>
<main class="collab-page"><el-alert v-if="error" :title="error" type="error" :closable="false"/><el-alert v-if="notice" :title="notice" type="success" :closable="false"/><p v-if="busy" class="collab-progress" role="status">{{ busy }}…</p>
<template v-if="account&&familyRole(account.role)">
  <section class="collab-card family-toolbar">
    <div class="family-switch">
      <label>当前孩子</label>
      <el-select :model-value="studentId" :disabled="!!busy" placeholder="选择关联孩子" aria-label="关联孩子" @change="chooseStudent">
        <el-option v-for="s in students" :key="s.id" :value="s.id" :label="s.name+' · '+s.className"/>
      </el-select>
    </div>
    <nav v-if="studentId" aria-label="学习内容" class="family-modes">
      <button v-for="tab in learningModes" :key="tab.id" type="button" :aria-pressed="tab.id===mode"
        :disabled="!!busy" @click="mode=tab.id">
        <el-icon><component :is="tab.icon"/></el-icon>{{ tab.label }}
      </button>
    </nav>
    <el-button :disabled="!!busy" :icon="Refresh" @click="refresh">{{ mode==='homework'?'刷新作业与反馈':'刷新记录' }}</el-button>
    <p v-if="!students.length" class="collab-muted">当前账号尚未关联孩子，或关联已解除。请使用教师提供的有效邀请链接。</p>
  </section>
  <FamilyPractice v-if="studentId" :key="account.id+'-'+studentId" ref="practice"
    v-model:mode="mode" :student-id="studentId" :get-token="()=>token" :analysis="analysis"
    @open-original="openOriginal" />
<div v-if="studentId" v-show="mode==='homework'" class="collab-side-grid"><aside class="collab-card"><h2>{{ selectedStudent?.name }}的作业</h2><p v-if="!assignments.length" class="collab-muted">教师尚未发布作业。</p><button v-for="a in assignments" :key="a.id" class="collab-list-button" :class="{active:assignment?.id===a.id}" :disabled="!!busy" @click="chooseAssignment(a)"><strong>{{ a.title }}</strong><span>截止：{{ showTime(a.dueAt) }}</span></button><details v-if="analysis"><summary>个人知识点学习记录</summary><p class="collab-muted">仅统计本孩子已发布的教师反馈，未核对和证据不足不当作答错。</p><div v-for="k in analysis.knowledgePoints" :key="k.id" class="collab-message"><strong>{{ k.label }}</strong><p>{{ k.weakStudents?'可重点练习':k.correctStudents?'已有掌握证据':'等待更多学习证据' }}</p><small>需巩固作业 {{ k.weakAssignments ?? 0 }} / 已核对 {{ k.reviewedAssignments ?? 0 }}</small><small v-if="k.insufficientStudents">有证据不足的记录，可补充观察。</small></div></details></aside>
<div class="collab-stack"><section v-if="assignment" class="collab-card collab-stack"><h2>{{ assignment.title }}</h2><p class="collab-pre">{{ assignment.instructions }}</p><p class="collab-muted">截止：{{ showTime(assignment.dueAt) }} · 每次提交都会保留，新的提交需重新等待教师反馈。</p><article v-for="(q,i) in assignment.questions" :key="q.id" class="collab-question"><strong>第 {{ i+1 }} 题</strong><p class="collab-pre">{{ q.prompt }}</p><div class="collab-tag-row"><el-tag v-for="k in q.knowledgePointIds" :key="k" size="small">{{ assignment.knowledgePoints.find(p=>p.id===k)?.label }}</el-tag></div></article><h3>提交本次作业</h3><label>文字回答 / 观察记录</label><el-input aria-label="作业文字回答" v-model="text" type="textarea" :rows="5" maxlength="10000" show-word-limit :disabled="!!busy" placeholder="可注明题号，再描述观察、推理过程或补充说明"/><input ref="photoInput" class="collab-hidden" type="file" accept="image/jpeg,image/png,image/webp" multiple @change="addPhotos"/><div class="collab-row"><el-button :disabled="!!busy||files.length>=2" @click="photoInput?.click()">拍照 / 选择作业照片</el-button><span class="collab-muted">最多2张，每张5 MB以内；可遮住无关个人信息。</span></div><div class="collab-photos"><figure v-for="i in files" :key="i.id"><img :src="i.url" alt="待提交作业照片"/><figcaption>{{ i.file.name }}</figcaption><el-button text type="danger" :disabled="!!busy" @click="removePhoto(i.id)">移除</el-button></figure></div><el-checkbox v-model="aiConsent" :disabled="!!busy">允许教师将本次作业文字和照片发送给已配置AI辅助分析（可不勾选，由教师人工核对）</el-checkbox><p class="collab-muted">点击提交才上传；提交不会自动调用AI。AI建议必须经教师确认发布才成为家庭反馈。</p><el-button type="primary" :disabled="!!busy||(!text.trim()&&!files.length)" @click="submit">确认提交新一次作业</el-button></section>
<section v-if="assignment" class="collab-card collab-stack"><h2>历次提交与个人反馈</h2><p v-if="!attempts.length" class="collab-muted">尚未提交。</p><div class="collab-row"><el-button v-for="a in attempts" :key="a.id" :type="selectedAttempt===a.id?'primary':'default'" :disabled="!!busy" @click="chooseAttempt(a)">第{{ a.attempt }}次 · {{ a.feedback?'反馈已发布':'待教师反馈' }}</el-button></div><SubmissionDetail v-if="selectedAttempt" :key="selectedAttempt" ref="detail" :submission-id="selectedAttempt" :assignment="assignment" :get-token="()=>token"/></section><section v-if="!assignment" class="collab-card collab-empty">选择作业查看题目、提交记录和教师反馈。</section></div></div></template></main></template></div></template>

<style scoped>
.family-shell {
  --el-color-primary: #07826c;
  --el-color-primary-dark-2: #056955;
  --el-color-primary-light-3: #219783;
  --el-color-primary-light-5: #7ecabc;
  --el-color-primary-light-9: #edfaf5;
}
.family-shell .collab-page { grid-template-columns: minmax(0, 1fr); }
.family-toolbar, .family-switch, .family-modes, .family-modes button {
  display: flex;
  align-items: center;
}
.family-toolbar { flex-wrap: wrap; justify-content: space-between; gap: 14px; padding-block: 15px; }
.family-switch { gap: 10px; font-size: 14px; }
.family-switch .el-select { width: 212px; }
.family-modes { border-radius: 9px; background: #f2f7f6; padding: 4px; gap: 3px; }
.family-modes button {
  flex: 1 0 auto;
  justify-content: center;
  gap: 7px;
  background: transparent;
  border: none;
  border-radius: 6px;
  color: #566967;
  font-size: 14px;
  padding: 9px 18px;
}
.family-modes button[aria-pressed=true] { color: #076b57; font-weight: 600; background: #fff; box-shadow: 0 1px 5px #24473d1a; }
.family-modes button:hover:not(:disabled) { color: #057961; }
.family-modes button:disabled { cursor: wait; opacity: .75; }
@media (max-width: 975px) {
  .family-modes { order: 3; width: 100%; }
  .family-modes button { padding-inline: 6px; }
}
@media (max-width: 510px) {
  .family-toolbar { gap: 10px; padding: 12px; }
  .family-switch { flex: 1; min-width: 120px; }
  .family-switch label { display: none; }
  .family-toolbar .el-button { padding-inline: 9px; font-size: 12px; }
  .family-modes button { font-size: 13px; gap: 4px; padding: 9px 3px; }
  .family-switch .el-select { width: 100%; }
}
@media (max-width: 360px) {
  .family-modes .el-icon { display: none; }
}
</style>
