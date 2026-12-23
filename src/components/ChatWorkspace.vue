<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, toRaw, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  Camera, ChatDotRound, Close, Connection, CopyDocument, DataAnalysis, Delete, EditPen,
  Files, Menu, MoreFilled, Paperclip, Plus, Position, Reading, RefreshRight, Search, Sunny,
} from '@element-plus/icons-vue'
import ChatAttachment from './ChatAttachment.vue'
import ChatArtifact from './ChatArtifact.vue'
import ChatMarkdown from './ChatMarkdown.vue'
import { chatPrompts } from '../data/chatPrompts'
import { artifactReferencePattern, fetchChatSkills, lookupChatArtifacts, requestChatReply } from '../data/chatApi'
import { apiMessage } from '../data/todoApi'
import { loadChatState, saveChatState } from '../data/chatStorage'
import { defaultSubjectId, fetchSubjects, subjectName } from '../data/subjectsApi'
import '../chat-workspace.css'

const props = defineProps({
  teacherName: { type: String, required: true },
  accountId: Number,
  promptRequest: Object,
  getToken: { type: Function, required: true },
})
const emit = defineEmits(['insert-into-slides', 'prompt-consumed'])
const promptIcons = { Reading, Sunny, Connection, DataAnalysis, Files }
const models = [{ id: 'general', name: 'DeepSeek V4 Pro' }, { id: 'science', name: 'DeepSeek Flash' }]
const imageTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']
const fileExtensions = /\.(?:jpe?g|png|webp|gif|pdf|docx|txt|csv)$/i
const accept = '.jpg,.jpeg,.png,.webp,.gif,.pdf,.docx,.txt,.csv'
const defaultTitle = '新对话'
const id = () => globalThis.crypto?.randomUUID?.() || Date.now().toString(36) + Math.random().toString(36).slice(2)
const sessions = ref([])
const activeId = ref('')
const query = ref('')
const mobileHistoryOpen = ref(false)
const loading = ref(true)
const storageProblem = ref(false)
const skillStatus = ref({ ready: false, checked: false })
const subjects = ref([])
const subjectProblem = ref(false)
const currentSubjectName = computed(() => subjectName(subjects.value, active.value?.subjectId || defaultSubjectId))
const visiblePrompts = computed(() => active.value?.subjectId === 'middle-physics' ? [
  { id: 'circuit', icon: 'Connection', category: '电路探究', title: '用证据区分串联与并联', text: '请设计八年级低压电池串并联电路探究，让学生通过断开一个支路观察另一只灯泡，说明控制条件、记录表与安全注意事项。' },
  { id: 'misconception', icon: 'Reading', category: '概念辨析', title: '电流会被灯泡用完吗？', text: '如何用初中生能够理解的方式纠正“电流被灯泡用完”的想法？给出追问与可操作的低压电路验证方法，避免短路。' },
  { id: 'variables', icon: 'DataAnalysis', category: '证据分析', title: '从实验数据形成结论', text: '请给出初中物理实验中区分测量值、假设和结论的教学案例。若用演示数据，请明确标记为假设示例。' },
  { id: 'rubric', icon: 'Files', category: '课堂评价', title: '让评价聚焦探究过程', text: '请为八年级串并联电路探究提出可观察的评价维度，包括连接规范、控制变量、记录证据与解释，避免根据学生特征做推断。' },
] : chatPrompts)
const drafts = reactive({})
const jobs = reactive(new Map())
const messageScroll = ref(null)
const composer = ref(null)
const fileInput = ref(null)
const cameraInput = ref(null)
const storageScope = props.accountId ? 'teacher:' + props.accountId : 'state'
let scrollFrame
const active = computed(() => sessions.value.find(session => session.id === activeId.value))
const draft = computed(() => drafts[activeId.value])
const pending = computed(() => jobs.get(activeId.value))
const recoveredFiles = reactive(new Map())
const fileReferences = computed(() => (active.value?.messages || [])
  .filter(message => message.role === 'assistant')
  .map(message => ({
    messageId: message.id,
    files: message.artifacts || [],
    ids: Array.from((message.text || '').matchAll(artifactReferencePattern), match => match[1]),
  })))
const filesByMessage = computed(() => new Map(fileReferences.value.map(({ messageId, files, ids }) => {
  const unique = new Map(files.map(file => [file.id, file]))
  for (const id of ids) {
    if (!unique.has(id) && recoveredFiles.get(id)) unique.set(id, recoveredFiles.get(id))
  }
  return [messageId, [...unique.values()]]
})))
const referenceKey = computed(() => [...new Set(fileReferences.value.flatMap(({ ids, files }) =>
  ids.filter(id => !files.some(file => file.id === id))
))].join(','))
watch(referenceKey, async (key, _previous, onCleanup) => {
  const token = props.getToken()
  const ids = key.split(',').filter(id => id && !recoveredFiles.has(id))
  if (!token || !ids.length) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    for (let offset = 0; offset < ids.length; offset += 32) {
      const batch = ids.slice(offset, offset + 32)
      const files = await lookupChatArtifacts({ ids: batch, token, signal: controller.signal })
      if (controller.signal.aborted) return
      const found = new Map(files.map(file => [file.id, file]))
      for (const id of batch) recoveredFiles.set(id, found.get(id) || null)
    }
  } catch {
    // The saved file cards still work if historical lookups are unavailable.
  }
})
const canSend = computed(() => !!props.accountId && !pending.value && (
  Boolean(draft.value?.text.trim()) || draft.value?.attachments.some(item => item.image || /\.(pdf|docx|txt|csv)$/i.test(item.name || ''))
))

const historyGroups = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const recent = new Date(today)
  recent.setDate(today.getDate() - 6)
  const groups = [
    { title: '今天', sessions: [] },
    { title: '近7天', sessions: [] },
    { title: '更早', sessions: [] },
  ]
  const keyword = query.value.trim().toLocaleLowerCase()
  for (const session of [...sessions.value].sort((a, b) => b.updatedAt - a.updatedAt)) {
    if (keyword && ![session.title, ...session.messages.map(item => item.text)].some(text => text.toLocaleLowerCase().includes(keyword))) continue
    const index = session.updatedAt >= +today ? 0 : session.updatedAt >= +recent ? 1 : 2
    groups[index].sessions.push(session)
  }
  return groups.filter(group => group.sessions.length)
})

function ensureDraft(sessionId) {
  drafts[sessionId] ||= { text: '', attachments: [] }
}

function persist() {
  if (loading.value) return
  const snapshot = {
    activeId: activeId.value,
    sessions: sessions.value.map(session => ({
      ...toRaw(session),
      messages: session.messages.map(message => ({
        ...toRaw(message),
        attachments: (message.attachments || []).map(attachment => ({ ...toRaw(attachment) })),
      })),
    })),
  }
  void saveChatState(storageScope, snapshot).catch(() => { storageProblem.value = true })
}

async function scrollToEnd() {
  await nextTick()
  cancelAnimationFrame(scrollFrame)
  scrollFrame = requestAnimationFrame(() => {
    const scrollbar = messageScroll.value
    if (scrollbar?.wrapRef) scrollbar.setScrollTop(scrollbar.wrapRef.scrollHeight)
  })
}

function selectSession(sessionId) {
  ensureDraft(sessionId)
  activeId.value = sessionId
  mobileHistoryOpen.value = false
  persist()
  void scrollToEnd()
}

function newSession() {
  const session = { id: id(), title: defaultTitle, customTitle: false, subjectId: active.value?.subjectId || defaultSubjectId, model: 'general', thinking: true, visualReview: true, updatedAt: Date.now(), messages: [] }
  sessions.value.unshift(session)
  query.value = ''
  selectSession(session.id)
}

watch([() => props.promptRequest, loading], ([request, restoring]) => {
  if (!request || restoring) return
  if (active.value?.messages.length || draft.value?.text || draft.value?.attachments.length) newSession()
  active.value.model = request.model || 'general'
  if (request.subjectId) active.value.subjectId = request.subjectId
  draft.value.text = request.text
  if (request.files?.length) addFiles({target:{files:request.files}})
  emit('prompt-consumed')
  if (request.send) return send()
  nextTick(() => composer.value?.focus())
}, { immediate: true })

onMounted(async () => {
  try {
    const saved = await loadChatState(storageScope)
    if (Array.isArray(saved?.sessions)) {
      sessions.value = saved.sessions.map(session => ({ ...session, subjectId: session.subjectId || defaultSubjectId }))
      const initial = sessions.value.find(item => item.id === saved.activeId) || sessions.value[0]
      if (initial) selectSession(initial.id)
    }
  } catch { storageProblem.value = true }
  if (!active.value) newSession()
  loading.value = false
  persist()
  void scrollToEnd()
  void loadSkillStatus()
  void loadSubjects()
})

async function loadSubjects() {
  const token = props.getToken()
  try {
    const data = await fetchSubjects(token)
    if (token !== props.getToken()) return
    subjects.value = data
    subjectProblem.value = false
  } catch { subjectProblem.value = true }
}

async function changeSubject(subjectId) {
  if (!active.value || pending.value || active.value.subjectId === subjectId) return
  const account = props.accountId, session = active.value
  if (active.value.messages.length) {
    try { await ElMessageBox.confirm('切换学科会新建一个对话，当前历史和输入草稿会保留。', '切换教学学科', { confirmButtonText: '新建并切换', cancelButtonText: '继续当前对话' }) }
    catch { return }
    if (account !== props.accountId || session !== active.value) return
    newSession()
  }
  active.value.subjectId = subjectId
  persist()
}

async function loadSkillStatus() {
  const token = props.accountId && props.getToken()
  if (!token) return
  try {
    const data = await fetchChatSkills({ token })
    skillStatus.value = {
      ready: Boolean(data.pptMasterReady),
      checked: true,
    }
  } catch {
    skillStatus.value = { ready: false, checked: true }
  }
}
onBeforeUnmount(() => {
  cancelAnimationFrame(scrollFrame)
  jobs.forEach(job => job.controller.abort())
})

async function historyCommand(command, session) {
  if (command === 'rename') {
    let result
    try {
      result = await ElMessageBox.prompt('为这个会话输入一个便于查找的标题。', '重命名对话', {
        inputValue: session.title,
        inputValidator: value => !!value?.trim() && value.trim().length <= 40 || '请输入 1–40 个字符',
        confirmButtonText: '保存', cancelButtonText: '取消',
      })
    } catch { return }
    session.title = result.value.trim()
    session.customTitle = true
  } else if (command === 'delete') {
    try {
      await ElMessageBox.confirm('将删除这段对话及其附件，确定继续？', '删除对话', {
        type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消',
      })
    } catch { return }
    jobs.get(session.id)?.controller.abort()
    sessions.value = sessions.value.filter(item => item.id !== session.id)
    delete drafts[session.id]
    if (activeId.value === session.id) {
      const next = [...sessions.value].sort((a, b) => b.updatedAt - a.updatedAt)[0]
      if (next) selectSession(next.id)
      else newSession()
    }
  }
  persist()
}

async function clearMessages() {
  const session = active.value
  if (!session?.messages.length) return
  try {
    await ElMessageBox.confirm('将清空此会话的消息及其附件，保留会话标题。', '清空当前对话', {
      type: 'warning', confirmButtonText: '清空', cancelButtonText: '取消',
    })
  } catch { return }
  jobs.get(session.id)?.controller.abort()
  session.messages = []
  session.updatedAt = Date.now()
  persist()
}

function addFiles(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!draft.value) return
  let rejected = false
  for (const file of files) {
    const image = imageTypes.includes(file.type) || (!file.type && /\.(jpe?g|png|webp|gif)$/i.test(file.name))
    if (!fileExtensions.test(file.name) || file.size > (image ? 10 : 5) * 1024 * 1024 || draft.value.attachments.length >= 4) {
      rejected = true
      continue
    }
    draft.value.attachments.push({ id: id(), file, name: file.name, image })
  }
  if (rejected) ElMessage.warning('每条消息最多 4 个附件。图片每个最多 10 MB，PDF、DOCX、TXT、CSV 每个最多 5 MB；Excel 请先导出 CSV。')
}

function removeAttachment(attachmentId) {
  draft.value.attachments = draft.value.attachments.filter(item => item.id !== attachmentId)
}

async function generate(session, target) {
  if (jobs.has(session.id)) return
  const token = props.accountId && props.getToken()
  if (!token) return ElMessage.warning('请先在工作台首页登录教师账号')
  const controller = new AbortController()
  const model = session.model
  const attempt = target ? (target.attempt || 0) + 1 : 0
  const history = target ? session.messages.slice(0, session.messages.indexOf(target)) : session.messages
  const lastQuestion = history.findLastIndex(message => message.role === 'user' && message.text.trim())
  if (lastQuestion < 0) return ElMessage.warning('请先输入文字问题')
  const messages = history.slice(0, lastQuestion + 1)
  if (model !== 'science' && messages.at(-1).attachments?.some(item => item.image && item.file)) {
    ElMessage.info('本条图片消息由 Flash 识读，下条文字消息继续使用所选模型')
  }
  const job = reactive({ controller, targetId: target?.id, text: '', status: '正在等待 DeepSeek 回复', toolTrace: [] })
  jobs.set(session.id, job)
  if (activeId.value === session.id && !target) void scrollToEnd()
  try {
    const result = await requestChatReply({
      thinking: session.thinking !== false, visualReview: session.visualReview !== false,
      messages, model, subjectId: session.subjectId || defaultSubjectId, token, signal: controller.signal, webSearch: !!session.webSearch,
      onEvent(event) {
        if (event.type === 'warning') ElMessage.warning(event.message)
        if (event.type === 'delta') job.text += event.text
        if (event.type === 'tool_phase') job.text = ''
        if (event.type === 'tool_start') job.status = event.label
        if (event.type === 'tool_result') {
          job.toolTrace.push(event.tool)
          job.status = '正在整理结果'
        }
        if (activeId.value === session.id && !target) void scrollToEnd()
      },
    })
    if (controller.signal.aborted) return
    const reply = {
      id: target?.id || id(), role: 'assistant', text: result.text, providerModel: result.model,
      model, attempt, attachments: [], toolTrace: result.tool_trace || [], artifacts: result.artifacts || [],
    }
    if (target) {
      const index = session.messages.findIndex(message => message.id === target.id)
      if (index >= 0) session.messages.splice(index, 1, reply)
    } else session.messages.push(reply)
    session.updatedAt = Date.now()
    persist()
  } catch (error) {
    if (!controller.signal.aborted) ElMessage.error(error instanceof TypeError ? apiMessage(error) : error.message)
  } finally {
    jobs.delete(session.id)
    if (activeId.value === session.id && !target) void scrollToEnd()
  }
}

function send() {
  const session = active.value
  if (!props.accountId) return ElMessage.warning('请先在工作台首页登录教师账号')
  if (!session || !canSend.value) return
  const attachments = draft.value.attachments

  const text = draft.value.text.trim() || (attachments.some(item => item.image) ? '请深入分析我附上的图片。' : '请阅读并深入分析我附上的教学文档资料，提炼核心科学知识点与教学建议。')
  if (!session.messages.length && !session.customTitle) session.title = Array.from(text.replace(/\s+/g, ' ') || attachments[0]?.name || defaultTitle).slice(0, 28).join('')
  session.messages.push({ id: id(), role: 'user', text, attachments })
  session.updatedAt = Date.now()
  draft.value.text = ''
  draft.value.attachments = []
  persist()
  void generate(session)
}

function usePrompt(text, immediate = false) {
  if (!draft.value) return
  draft.value.text = text
  if (immediate) send()
  else composer.value?.focus()
}

function onEnter(event) {
  if (event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  send()
}

async function copyMessage(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制回复')
  } catch {
    ElMessage.warning('浏览器未允许访问剪贴板，可选中文字后手动复制')
  }
}

function insertIntoSlides(message) {
  const heading = message.text.match(/^#{1,6}\s+(.+)$/m)
  const title = (heading?.[1] || active.value.title).slice(0, 60)
  const content = message.text
    .replace(/^#{1,6}\s+.*\r?\n*/m, '')
    .replace(/\*\*(.+?)\*\*/g, '$1')
    .replace(/^>\s*/gm, '')
    .replace(/^~~~[^\n]*\n?/gm, '')
    .trim()
  emit('insert-into-slides', { id: id(), title, content })
}
</script>

<template>
  <el-container class="science-chat" aria-label="AI 对话" @keydown.esc="mobileHistoryOpen = false">
    <button v-if="mobileHistoryOpen" class="chat-history-scrim" type="button" aria-label="关闭会话列表" @click="mobileHistoryOpen = false" />
    <el-aside width="260px" class="chat-history" :class="{ 'is-open': mobileHistoryOpen }" aria-label="历史会话">
      <div class="chat-history-top">
        <div class="chat-history-heading"><span class="chat-history-mark"><el-icon><ChatDotRound /></el-icon></span><strong>历史会话</strong></div>
        <el-button class="chat-new-button" :icon="Plus" type="primary" :disabled="loading" @click="newSession">新建对话</el-button>
        <el-input v-model="query" :prefix-icon="Search" placeholder="搜索历史对话" aria-label="搜索历史对话" clearable />
      </div>
      <el-scrollbar class="chat-history-scroll">
        <p v-if="!historyGroups.length && !loading" class="chat-history-empty">没有匹配的会话</p>
        <div v-for="group in historyGroups" :key="group.title" class="chat-history-group">
          <div class="chat-group-label">{{ group.title }}</div>
          <div v-for="session in group.sessions" :key="session.id" class="chat-history-row" :class="{ selected: session.id === activeId }">
            <button class="chat-history-item" type="button" :title="session.title" :aria-current="session.id === activeId ? 'true' : undefined" @click="selectSession(session.id)">
              <el-icon><ChatDotRound /></el-icon><span>{{ session.title }}</span>
            </button>
            <el-dropdown trigger="click" @command="historyCommand($event, session)">
              <button type="button" class="chat-icon-button chat-history-more" :aria-label="'管理对话：' + session.title"><el-icon><MoreFilled /></el-icon></button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item :icon="EditPen" command="rename">重命名</el-dropdown-item>
                  <el-dropdown-item :icon="Delete" command="delete">删除对话</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
        </div>
      </el-scrollbar>
      <div class="chat-history-footer"><el-icon><Files /></el-icon>{{ storageProblem ? '当前浏览器无法保存会话' : '会话保存在当前浏览器' }}</div>
    </el-aside>

    <el-container direction="vertical" class="chat-main">
      <header class="chat-header">
        <button type="button" class="chat-icon-button chat-mobile-toggle" aria-label="打开历史会话" :aria-expanded="mobileHistoryOpen" @click="mobileHistoryOpen = !mobileHistoryOpen"><el-icon><Menu /></el-icon></button>
        <div class="chat-heading">
          <span>{{ currentSubjectName }} · 教学助手</span>
          <h1 :title="active?.title">{{ active?.title || defaultTitle }}</h1>
        </div>
        <span class="chat-demo-badge">DeepSeek · 技能</span>
        <div v-if="active" class="chat-header-actions">
          <el-select :model-value="active.subjectId || defaultSubjectId" class="chat-subject" aria-label="对话教学学科" :disabled="!!pending" @change="changeSubject">
            <el-option v-if="!subjects.length" :value="active.subjectId || defaultSubjectId" :label="currentSubjectName" />
            <el-option v-for="subject in subjects" :key="subject.id" :label="subject.name" :value="subject.id" />
          </el-select>
          <el-select v-model="active.model" class="chat-model" aria-label="选择 DeepSeek 模型" :disabled="!!pending" @change="persist">
            <el-option v-for="model in models" :key="model.id" :label="model.name" :value="model.id" />
          </el-select>
          <el-tooltip content="清空当前对话">
            <button type="button" class="chat-icon-button chat-clear" aria-label="清空当前对话" :disabled="!active.messages.length" @click="clearMessages"><el-icon><Delete /></el-icon></button>
          </el-tooltip>
        </div>
      </header>

      <el-alert v-if="subjectProblem" title="学科目录未载入，当前学科仍可使用。" type="warning" :closable="false"><el-button text @click="loadSubjects">重试载入</el-button></el-alert>

      <el-scrollbar ref="messageScroll" class="chat-messages" :class="{ 'is-empty': !active?.messages.length }">
        <div v-if="loading" class="chat-loading" role="status">正在读取会话…</div>
        <section v-else-if="!active?.messages.length" class="chat-welcome">
          <div class="chat-welcome-copy">
            <span class="chat-welcome-mark" aria-hidden="true">
              <svg viewBox="0 0 48 48" fill="none"><ellipse cx="24" cy="24" rx="19" ry="7.5"/><ellipse cx="24" cy="24" rx="19" ry="7.5" transform="rotate(60 24 24)"/><ellipse cx="24" cy="24" rx="19" ry="7.5" transform="rotate(120 24 24)"/><circle cx="24" cy="24" r="3" fill="currentColor" stroke="none"/></svg>
            </span>
            <p>{{ currentSubjectName }} · AI 对话</p>
            <h2>您好，{{ props.teacherName }}。今天想探讨哪个科学课题？</h2>
            <div>从一个科学问题出发，试试课堂设计、现象解释或实验图解。</div>
          </div>
          <div class="chat-prompt-grid" aria-label="科学快捷提问">
            <button v-for="prompt in visiblePrompts" :key="prompt.id" type="button" class="chat-prompt-card" @click="usePrompt(prompt.text, true)">
              <span class="chat-prompt-meta"><el-icon><component :is="promptIcons[prompt.icon]" /></el-icon>{{ prompt.category }}</span>
              <strong>{{ prompt.title }}</strong>
              <span class="chat-prompt-text">{{ prompt.text }}</span>
            </button>
          </div>
        </section>
        <section v-else class="chat-thread" aria-label="对话消息">
          <article v-for="message in active.messages" :key="message.id" class="chat-message" :class="'is-' + message.role" :aria-label="message.role === 'assistant' ? '科学助手回复' : props.teacherName + '的消息'">
            <span v-if="message.role === 'assistant'" class="chat-message-avatar chat-ai-avatar" aria-hidden="true"><el-icon><Connection /></el-icon></span>
            <span v-else class="chat-message-avatar chat-teacher-avatar" aria-hidden="true">{{ props.teacherName.slice(0, 1) }}</span>
            <div class="chat-message-content">
              <div v-if="message.role === 'assistant'" class="chat-message-label">科学助手 <span>· {{ message.providerModel || '本地示例' }}</span></div>
              <div class="chat-bubble">
                <ChatMarkdown v-if="message.role === 'assistant'" :text="message.text" :file-ids="filesByMessage.get(message.id)?.map(file => file.id)" />
                <p v-else-if="message.text" class="chat-user-text">{{ message.text }}</p>
                <div v-if="message.attachments.length" class="chat-attachments"><ChatAttachment v-for="attachment in message.attachments" :key="attachment.id" :attachment="attachment" /></div>
              </div>
              <div v-if="message.role === 'assistant' && message.toolTrace?.length" class="chat-tool-trace" aria-label="技能调用记录">
                <span v-for="(trace, index) in message.toolTrace" :key="index" class="chat-tool-chip" :class="'is-' + (trace.status || 'ok')">
                  <el-icon><Connection /></el-icon>{{ trace.summary || trace.name }}
                </span>
              </div>
              <div v-if="filesByMessage.get(message.id)?.length" class="chat-artifacts">
                <ChatArtifact v-for="artifact in filesByMessage.get(message.id)" :key="artifact.id" :artifact="artifact" :get-token="getToken" />
              </div>
              <div v-if="message.role === 'assistant'" class="chat-message-actions">
                <button type="button" class="chat-mini-action" @click="copyMessage(message.text)"><el-icon><CopyDocument /></el-icon>复制</button>
                <button type="button" class="chat-mini-action" :disabled="!!pending" @click="generate(active, message)"><el-icon><RefreshRight /></el-icon>重新生成</button>
                <button type="button" class="chat-mini-action" @click="insertIntoSlides(message)"><el-icon><Reading /></el-icon>插入到课件</button>
              </div>
              <div v-else-if="message === active.messages.at(-1) && message.text && !pending && props.accountId" class="chat-message-actions">
                <button type="button" class="chat-mini-action" @click="generate(active)"><el-icon><RefreshRight /></el-icon>重试回复</button>
              </div>
              <template v-if="pending?.targetId === message.id">
                <p class="chat-retry-status" role="status">{{ pending.status }}</p>
                <p v-if="pending.text" class="chat-user-text">{{ pending.text }}</p>
              </template>
            </div>
          </article>
          <div v-if="pending && !pending.targetId" class="chat-message is-assistant">
            <span class="chat-message-avatar chat-ai-avatar" aria-hidden="true"><el-icon><Connection /></el-icon></span>
            <div class="chat-message-content">
              <div v-if="pending.text" class="chat-bubble"><p class="chat-user-text">{{ pending.text }}</p></div>
              <div v-else class="chat-thinking" role="status"><span class="chat-dots" aria-hidden="true"><i /><i /><i /></span>{{ pending.status }}</div>
              <div v-if="pending.toolTrace.length" class="chat-tool-trace" aria-label="技能调用进度">
                <span v-for="(trace, index) in pending.toolTrace" :key="index" class="chat-tool-chip" :class="'is-' + trace.status">
                  <el-icon><Connection /></el-icon>{{ trace.summary }}
                </span>
              </div>
            </div>
          </div>
        </section>
      </el-scrollbar>

      <footer v-if="draft" class="chat-composer-area">
        <div class="chat-composer">
          <div class="chat-tools">
            <button type="button" class="chat-tool" @click="fileInput?.click()"><el-icon><Paperclip /></el-icon><span>添加附件</span></button>
            <button type="button" class="chat-tool" @click="cameraInput?.click()"><el-icon><Camera /></el-icon><span>拍照 / 图片</span></button>
            <el-dropdown trigger="click" @command="usePrompt($event)">
              <button type="button" class="chat-tool"><span class="chat-slash" aria-hidden="true">/</span><span>快捷指令</span></button>
              <template #dropdown><el-dropdown-menu><el-dropdown-item v-for="prompt in visiblePrompts" :key="prompt.id" :command="prompt.text">{{ prompt.title }}</el-dropdown-item></el-dropdown-menu></template>
            </el-dropdown>
            <el-checkbox v-if="active" :model-value="active.thinking !== false" :disabled="!!pending" @change="active.thinking = $event; persist()" title="回答前深入分析；关闭可更快得到回复">深度思考</el-checkbox>
            <el-checkbox v-if="active" :model-value="active.visualReview !== false" :disabled="!!pending" @change="active.visualReview = $event; persist()" title="导出后抽查画面并修订，会增加等待时间与模型用量">课件画面复审</el-checkbox>
            <el-checkbox v-if="active" v-model="active.webSearch" :disabled="!!pending" @change="persist">联网搜索</el-checkbox>
            <span class="chat-skill-status" :class="{ 'is-ready': skillStatus.ready }">
              <el-icon><Connection /></el-icon>
              {{ skillStatus.ready ? '课件导出可用' : (skillStatus.checked ? '课件服务暂不可用' : '正在检查课件服务…') }}
            </span>
            <input ref="fileInput" class="chat-file-input" type="file" :accept="accept" multiple @change="addFiles" />
            <input ref="cameraInput" class="chat-file-input" type="file" accept="image/jpeg,image/png,image/webp,image/gif" capture="environment" @change="addFiles" />
          </div>
          <div v-if="draft.attachments.length" class="chat-draft-files">
            <div v-for="attachment in draft.attachments" :key="attachment.id" class="chat-draft-file">
              <ChatAttachment :attachment="attachment" compact />
              <button type="button" class="chat-icon-button" :aria-label="'移除附件：' + attachment.name" @click="removeAttachment(attachment.id)"><el-icon><Close /></el-icon></button>
            </div>
          </div>
          <el-input ref="composer" v-model="draft.text" type="textarea" :autosize="{ minRows: 1, maxRows: 4 }" resize="none" maxlength="4000" placeholder="输入你的科学教学问题…" aria-label="输入消息" @keydown.enter="onEnter" />
          <div class="chat-send-row">
            <span v-if="props.accountId">Enter 发送 · Shift + Enter 换行</span>
            <span v-else>请先在<a href="#home">工作台首页</a>登录教师账号</span>
            <el-button v-if="pending" class="chat-stop" @click="pending.controller.abort()">停止</el-button>
            <el-button v-else class="chat-send" type="primary" :icon="Position" :disabled="!canSend" @click="send">发送</el-button>
          </div>
        </div>
        <p class="chat-disclaimer">对话文字、图片及文档提取文字会发送给 DeepSeek。长文档仅发送部分摘录，并提示范围。联网搜索按 DeepSeek 用量计费。</p>
      </footer>
    </el-container>
  </el-container>
</template>
