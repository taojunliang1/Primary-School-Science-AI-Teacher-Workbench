<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowLeft, ArrowRight, Check, CirclePlus, Delete, Document,
  Download, EditPen, MagicStick, RefreshRight,
} from '@element-plus/icons-vue'
import { requestChatReply } from '../data/chatApi'

const props = defineProps({
  chatImport: { type: Object, default: null },
  getToken: { type: Function, default: null },
})
const emit = defineEmits(['back', 'chat-imported', 'ai-prep'])

const storageKey = 'science-workbench-slides-draft-v1'
const emptyForm = () => ({
  topic: '', grade: '', duration: 40, pageCount: 10, template: 'inquiry',
  objectives: '', focus: '', materials: '',
})
const form = reactive(emptyForm())
const formRef = ref(null)
const previewCard = ref(null)
const outline = ref([])
const selectedIndex = ref(0)
const savedAt = ref('')
const previewSource = ref('')
const aiGenerating = ref(false)
const aiStatus = ref('')
const isAiGenerated = ref(false)
let aiController = null

const templates = [
  { key: 'inquiry', name: '探究式课堂', detail: '从问题假设到实验取证与结论迁移', steps: '标准探究链' },
  { key: 'experiment', name: '实验精讲课', detail: '突出控制变量、器材规范、现象记录与纠错', steps: '实操导向' },
  { key: 'knowledge', name: '概念与图解课', detail: '用科学模型、结构剖析与生活实例组织课堂', steps: '深度解析' },
]
const grades = ['一年级', '二年级', '三年级', '四年级', '五年级', '六年级']
const rules = {
  topic: [{ required: true, whitespace: true, message: '请填写课程主题', trigger: 'blur' }],
  grade: [{ required: true, message: '请选择年级', trigger: 'change' }],
  objectives: [{ required: true, whitespace: true, message: '请填写教学目标', trigger: 'blur' }],
}

try {
  const saved = JSON.parse(localStorage.getItem(storageKey) || 'null')
  if (saved && typeof saved === 'object') {
    for (const key of Object.keys(emptyForm())) {
      if (saved.form?.[key] !== undefined) form[key] = saved.form[key]
    }
    if (Array.isArray(saved.outline)) {
      outline.value = saved.outline.filter((page) => page && typeof page.title === 'string' && typeof page.content === 'string')
    }
    savedAt.value = typeof saved.savedAt === 'string' ? saved.savedAt : ''
    previewSource.value = typeof saved.previewSource === 'string' ? saved.previewSource : ''
    isAiGenerated.value = Boolean(saved.isAiGenerated)
  }
} catch {
  // 旧草稿损坏时使用空白表单。
}

onBeforeUnmount(() => { aiController?.abort() })

const currentPage = computed(() => outline.value[selectedIndex.value] || null)
const hasFormChanges = computed(() => Boolean(outline.value.length && previewSource.value && previewSource.value !== JSON.stringify(form)))

function page(title, content) {
  return { id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, title, content }
}

watch(() => props.chatImport, async material => {
  if (!material?.content) return
  const first = outline.value.length
  let remaining = material.content
  while (remaining.length) {
    const paragraphEnd = remaining.lastIndexOf('\n', 1200)
    const end = remaining.length > 1200 && paragraphEnd >= 600 ? paragraphEnd : 1200
    const title = outline.value.length === first ? material.title : material.title.slice(0, 57) + '（续）'
    outline.value.push(page(title, remaining.slice(0, end).trim()))
    remaining = remaining.slice(end).trimStart()
  }
  selectedIndex.value = first
  emit('chat-imported')
  await nextTick()
  previewCard.value?.scrollIntoView({ block: 'start' })
  ElMessage.success('已添加到课件大纲，可编辑后保存草稿')
}, { immediate: true })

function buildOutline() {
  const topic = form.topic.trim()
  const objectives = form.objectives.trim()
  const focus = form.focus.trim() || '请结合教材与学生已有经验补充本课重点。'
  const materials = form.materials.trim() || '请补充本课所需器材、图片或观察材料。'
  const cover = page(topic, `${form.grade}科学 · ${form.duration} 分钟\n教学目标：${objectives}`)

  if (form.template === 'experiment') {
    return [
      cover,
      page('实验任务与安全提示', `围绕“${topic}”明确本节课要完成的实验任务。\n安全提醒：根据实际器材和学生年龄补充操作规范。`),
      page('提出问题与作出假设', '我们要通过实验回答什么问题？\n请学生记录自己的预测，并说明理由。'),
      page('器材准备与控制变量', `${materials}\n明确本实验改变的条件与保持不变的条件。`),
      page('实验操作步骤', '1. 检查器材，明确分组与分工。\n2. 按照规范步骤开展对照操作。\n3. 及时如实记录现象和数据。'),
      page('观察记录与证据分析', `用表格、图示整理实验结果。\n比较不同小组的证据，关注异常数据。\n教学重点：${focus}`),
      page('结论总结与迁移挑战', '根据证据回答最初的问题。\n解释生活中的相似科学现象，并提出新问题。'),
    ]
  }

  if (form.template === 'knowledge') {
    return [
      cover,
      page('身边的科学现象', `展示与“${topic}”相关的典型生活现象，引发认知冲突与好奇。`),
      page('核心结构与科学原理', `围绕“${topic}”拆解核心概念与内在机制。\n教学重点：${focus}`),
      page('多维对比与实例辨析', `通过正反实例比较，澄清学生常见错误前概念。\n准备材料：${materials}`),
      page('观察记录与证据归纳', '组织学生观察标本/图解并填写特征归纳表。'),
      page('课堂小结与出口检测', '用科学语言总结今天的核心规律，完成课堂迁移检测题。'),
    ]
  }

  return [
    cover,
    page('情境导入：提出聚焦问题', `从“${topic}”真实情境出发，引导学生观察现象并提出可检验的科学问题。\n教学目标：${objectives}`),
    page('作出假设：激活已有经验', '请学生说出预测并阐述理由，暴露前概念，汇总各组观点。'),
    page('制定计划：实验设计与器材', `明确不变量与改变量、观察方法、分工与安全事项。\n准备材料：${materials}`),
    page('搜集证据：动手观察与记录', '按计划开展探究操作，在记录单上如实记下现象与关键数据。'),
    page('处理信息：证据对比与机制解析', `汇总各组观察记录，借助原理图解揭示现象背后的科学规律。\n突破重难点：${focus}`),
    page('得出结论：回扣假设与纠偏', '依据证据回答聚焦问题，区分直接观察到的事实与科学推论。'),
    page('迁移应用与课堂出口题', '运用本课科学规律解释生活中的新现象，完成随堂检测。'),
  ]
}

function parseOutlineFromMarkdown(text, targetCount) {
  const blocks = []
  const cleaned = text.replace(/```(?:markdown|text)?/gi, '').replace(/```/g, '').trim()
  const regex = /(?:^|\n)\s*(?:#{1,4}\s*)?(?:第\s*(\d{1,2})\s*页|Slide\s*(\d{1,2})|【第\s*(\d{1,2})\s*页】)\s*[：:｜|·—\-]?\s*([^\n]+)\n([\s\S]*?)(?=(?:\n\s*(?:#{1,4}\s*)?(?:第\s*\d{1,2}\s*页|Slide\s*\d{1,2}|【第\s*\d{1,2}\s*页】))|$)/gi
  let match
  while ((match = regex.exec(cleaned)) !== null) {
    const title = match[4].replace(/^\*+|\*+$/g, '').trim().slice(0, 60)
    const body = match[5].trim().slice(0, 1200)
    if (title || body) blocks.push(page(title || `第 ${blocks.length + 1} 页`, body || '请补充本页教学细节。'))
  }
  if (blocks.length >= 2) return blocks.slice(0, Math.max(targetCount, blocks.length))
  return null
}

async function generateAiOutline() {
  try {
    await formRef.value.validate()
  } catch {
    ElMessage.warning('请先补全课程主题、适用年级和教学目标')
    return
  }
  const token = props.getToken?.()
  if (!token) {
    ElMessage.warning('请先登录教师账号后再调用 AI 深度生成')
    return
  }
  if (outline.value.length) {
    try {
      await ElMessageBox.confirm('AI 深度生成将覆盖右侧当前大纲，是否继续？', 'AI 生成详实大纲', {
        confirmButtonText: '开始生成', cancelButtonText: '取消', type: 'info',
      })
    } catch { return }
  }
  aiController?.abort()
  const controller = new AbortController()
  aiController = controller
  aiGenerating.value = true
  aiStatus.value = 'DeepSeek V4 Pro 正在规划逐页科学教学大纲…'
  const styleName = templates.find(t => t.key === form.template)?.name || '探究式课堂'
  const prompt = [
    `请作为资深科学教研员，为《${form.topic.trim()}》（${form.grade}，${form.duration}分钟，风格：${styleName}）编写一份共 ${form.pageCount} 页的高质量课堂教学大纲。`,
    `教学目标：${form.objectives.trim()}`,
    form.focus.trim() ? `教学重难点：${form.focus.trim()}` : '',
    form.materials.trim() ? `实验器材与参考素材：${form.materials.trim()}` : '',
    `注意：本步骤只输出结构化文字大纲，不要调用课件生成工具。请严格按“第 1 页：页面标题”到“第 ${form.pageCount} 页：页面标题”的格式逐页输出，每一页下面详实列出：【建议版式】、【投影核心知识点/科学原理/具体实验步骤】、【常见迷思与教师追问设计】。拒绝空话套话，确保科学细节扎实饱满。`,
  ].filter(Boolean).join('\n')

  try {
    const reply = await requestChatReply({
      messages: [{ role: 'user', text: prompt, attachments: [] }],
      model: 'general',
      thinking: true,
      visualReview: false,
      webSearch: false,
      token,
      signal: controller.signal,
      onEvent(event) {
        if (event.type === 'tool_start' && event.label) aiStatus.value = event.label + '…'
        else if (event.type === 'delta') aiStatus.value = '正在逐页撰写详实科学知识点与探究设计…'
      },
    })
    if (controller.signal.aborted) return
    const parsed = parseOutlineFromMarkdown(reply.text || '', form.pageCount)
    if (!parsed) throw new Error('未能解析逐页结构，请重试。')
    outline.value = parsed
    selectedIndex.value = 0
    isAiGenerated.value = true
    previewSource.value = JSON.stringify(form)
    ElMessage.success(`AI 已生成 ${parsed.length} 页深度教学大纲，可逐页微调或一键转入备课中心导出 PPTX`)
  } catch (err) {
    if (!controller.signal.aborted) ElMessage.error(err.message || 'AI 大纲生成失败，请稍后重试')
  } finally {
    if (aiController === controller) {
      aiGenerating.value = false
      aiStatus.value = ''
    }
  }
}

async function createPreview() {
  try {
    await formRef.value.validate()
  } catch {
    ElMessage.warning('请先补全课程主题、年级和教学目标')
    return
  }
  if (outline.value.length) {
    try {
      await ElMessageBox.confirm('套用快速模板会覆盖当前已编辑的课件页，是否继续？', '套用模板', {
        confirmButtonText: '继续', cancelButtonText: '取消', type: 'warning',
      })
    } catch { return }
  }
  outline.value = buildOutline()
  selectedIndex.value = 0
  isAiGenerated.value = false
  previewSource.value = JSON.stringify(form)
  ElMessage.success('快速结构模板已就绪，推荐使用“AI 深度生成大纲”获取详实内容')
}

function sendToAiPrep() {
  const outlineSummary = outline.value.length
    ? '\n\n参考资料 · 已确认逐页课件大纲\n' + outline.value.map((p, i) => `第${i + 1}页《${p.title}》：${p.content}`).join('\n')
    : ''
  const materials = ([form.materials.trim(), outlineSummary.trim()].filter(Boolean).join('\n\n')).slice(0, 4000)
  emit('ai-prep', {
    title: form.topic,
    grade: form.grade,
    duration: form.duration,
    pageCount: outline.value.length || form.pageCount,
    objectives: [form.objectives, form.focus].filter(Boolean).join('\n'),
    materials,
  })
}

function saveDraft() {
  try {
    const time = new Date().toLocaleString('zh-CN', { hour12: false })
    localStorage.setItem(storageKey, JSON.stringify({
      form: { ...form }, outline: outline.value, savedAt: time, previewSource: previewSource.value, isAiGenerated: isAiGenerated.value,
    }))
    savedAt.value = time
    ElMessage.success('草稿已保存到当前浏览器')
  } catch {
    ElMessage.error('保存失败，请检查浏览器本地存储空间')
  }
}

async function clearDraft() {
  try {
    await ElMessageBox.confirm('将清空表单、预览和此浏览器中的草稿，确定继续？', '清空草稿', {
      confirmButtonText: '清空', cancelButtonText: '取消', type: 'warning',
    })
  } catch { return }
  aiController?.abort()
  Object.assign(form, emptyForm())
  outline.value = []
  selectedIndex.value = 0
  previewSource.value = ''
  savedAt.value = ''
  isAiGenerated.value = false
  localStorage.removeItem(storageKey)
  await nextTick()
  formRef.value?.clearValidate()
  ElMessage.success('已清空草稿')
}

function addPage() {
  outline.value.splice(selectedIndex.value + 1, 0, page('新课件页', '在这里填写本页内容、提问或课堂活动。'))
  selectedIndex.value += 1
}

function deletePage() {
  if (outline.value.length <= 1) return ElMessage.warning('至少保留一页课件')
  outline.value.splice(selectedIndex.value, 1)
  selectedIndex.value = Math.min(selectedIndex.value, outline.value.length - 1)
}

function movePage(offset) {
  const target = selectedIndex.value + offset
  if (target < 0 || target >= outline.value.length) return
  const [item] = outline.value.splice(selectedIndex.value, 1)
  outline.value.splice(target, 0, item)
  selectedIndex.value = target
}

function exportOutline() {
  if (!outline.value.length) return ElMessage.warning('请先生成或预览课件结构')
  const title = form.topic.trim() || '科学课件'
  const content = [
    `${title} · 课件教学大纲`,
    `${form.grade}｜${form.duration}分钟｜${templates.find((item) => item.key === form.template)?.name || '课件'}`,
    isAiGenerated.value ? '说明：本大纲由 DeepSeek V4 Pro 深度规划生成，经教师审校使用。' : '说明：本大纲由快速模板整理。',
    '',
    ...outline.value.flatMap((item, index) => [`第 ${index + 1} 页｜${item.title}`, item.content, '']),
  ].join('\n')
  const url = URL.createObjectURL(new Blob(['\ufeff', content], { type: 'text/plain;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${title.replace(/[\\/:*?"<>|]/g, '_')}-课件大纲.txt`
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<template>
  <main class="slides-page">
    <div class="slides-breadcrumb"><button type="button" @click="$emit('back')">工作台首页</button><span>/</span><span>AI 备课中心</span><span>/</span><strong>科学课件大纲规划</strong></div>

    <section class="prep-hero slides-hero">
      <div class="prep-hero-copy slides-hero-copy"><span class="prep-kicker">AI 备课中心 · 深度大纲与结构设计</span><h1>科学课件生成与大纲规划</h1><p>使用 DeepSeek V4 Pro 深度规划逐页科学原理、探究步骤与追问设计，确认结构后一键带入备课中心生成可编辑 PPTX。</p></div>
      <div class="prep-hero-mark" aria-hidden="true"><el-icon><Document /></el-icon></div>
    </section>

    <div class="slides-notice"><span class="notice-dot"/><strong>大纲与 PPTX 联动</strong><span>先由 AI 深度规划并微调逐页教学脉络，再带入备课中心即可按此大纲直接渲染可编辑 16:9 PPTX（支持 2–30 页）。</span><el-button type="primary" size="small" @click="sendToAiPrep">带入 AI 备课中心导出 PPTX</el-button></div>

    <div class="slides-layout">
      <section class="slides-form-card surface-card" aria-labelledby="slides-form-title">
        <div class="slides-card-heading"><span class="slides-step">01</span><div><h2 id="slides-form-title">填写备课信息</h2><p>明确课题、学段、目标页数与探究重难点</p></div></div>
        <el-form ref="formRef" :model="form" :rules="rules" label-position="top" class="slides-form">
          <el-form-item label="课程主题" prop="topic"><el-input v-model="form.topic" maxlength="60" show-word-limit placeholder="例如：蜻蜓的身体结构与一生 / 探索水的浮力" clearable /></el-form-item>
          <div class="slides-form-row">
            <el-form-item label="适用年级" prop="grade"><el-select v-model="form.grade" placeholder="选择年级" style="width:100%"><el-option v-for="grade in grades" :key="grade" :label="grade" :value="grade" /></el-select></el-form-item>
            <el-form-item label="课时长度"><el-select v-model="form.duration" style="width:100%"><el-option :value="35" label="35 分钟"/><el-option :value="40" label="40 分钟"/><el-option :value="45" label="45 分钟"/></el-select></el-form-item>
          </div>
          <el-form-item label="规划页数"><el-input-number v-model="form.pageCount" :min="4" :max="30" :disabled="aiGenerating" /></el-form-item>
          <el-form-item label="教学目标" prop="objectives"><el-input v-model="form.objectives" type="textarea" :rows="3" maxlength="500" show-word-limit placeholder="例如：能够准确描述昆虫头胸腹与翅足特征；能用观察证据区分完全变态与不完全变态。" /></el-form-item>
          <el-form-item label="教学重点 / 难点"><el-input v-model="form.focus" type="textarea" :rows="2" maxlength="300" placeholder="选填：本节课特别需要学生理解或突破的易错迷思概念" /></el-form-item>
          <el-form-item label="实验器材与素材"><el-input v-model="form.materials" type="textarea" :rows="2" maxlength="300" placeholder="选填：放大镜、昆虫模型、观察记录单、对照实验器材等" /></el-form-item>
          <el-form-item label="课堂组织风格"><div class="slides-template-grid"><button v-for="item in templates" :key="item.key" type="button" class="slides-template" :class="{ active: form.template === item.key }" :aria-pressed="form.template === item.key" @click="form.template = item.key"><span class="template-check"><el-icon v-if="form.template === item.key"><Check /></el-icon></span><strong>{{ item.name }}</strong><small>{{ item.detail }}</small><em>{{ item.steps }}</em></button></div></el-form-item>
          <div class="slides-form-actions">
            <el-button type="primary" :icon="MagicStick" size="large" :loading="aiGenerating" @click="generateAiOutline">AI 深度生成大纲</el-button>
            <el-button size="large" :disabled="aiGenerating" @click="createPreview">快速框架模板</el-button>
            <el-button :icon="Check" size="large" :disabled="aiGenerating" @click="saveDraft">保存草稿</el-button>
            <el-button text :icon="RefreshRight" :disabled="aiGenerating" @click="clearDraft">清空</el-button>
          </div>
          <p v-if="aiStatus" class="slides-save-note" role="status">{{ aiStatus }}</p>
          <p v-else class="slides-save-note">{{ savedAt ? `上次保存：${savedAt}` : '生成后可点击上方“带入 AI 备课中心导出 PPTX”直接生成可编辑幻灯片' }}</p>
        </el-form>
      </section>

      <section ref="previewCard" class="slides-preview-card surface-card" aria-labelledby="slides-preview-title">
        <div class="slides-card-heading"><span class="slides-step">02</span><div><h2 id="slides-preview-title">逐页课件大纲预览与精编</h2><p>检查每页核心原理、版式建议与追问设计</p></div><el-tag v-if="outline.length" size="small" :type="isAiGenerated ? 'success' : 'info'" effect="plain">{{ isAiGenerated ? 'AI 深度规划' : '快速模板' }} · {{ outline.length }} 页</el-tag></div>
        <div v-if="!outline.length" class="slides-preview-empty"><div class="empty-illustration"><el-icon><Document /></el-icon><span>✦</span></div><h3>从一节深度科学课开始</h3><p>填写左侧课题、年级、目标页数和教学目标，点击“AI 深度生成大纲”，由 DeepSeek V4 Pro 生成详实的逐页教学方案。</p><span>支持 4–30 页任意篇幅 · 一键衔接 PPTX 渲染</span></div>
        <template v-else>
          <div v-if="hasFormChanges" class="slides-changed-note">备课信息已修改。可重新点击“AI 深度生成大纲”更新整套结构（当前手动修改会被覆盖）。</div>
          <div class="slides-preview-tools"><span>点击页码切换预览与编辑</span><div><el-button type="primary" link @click="sendToAiPrep">以此大纲生成 PPTX →</el-button><el-button text :icon="Download" @click="exportOutline">导出 TXT 大纲</el-button></div></div>
          <div class="slides-page-list" role="tablist" aria-label="课件页列表"><button v-for="(item, index) in outline" :key="item.id" type="button" role="tab" :aria-selected="selectedIndex === index" class="slides-page-tab" :class="{ active: selectedIndex === index }" @click="selectedIndex = index"><span>{{ String(index + 1).padStart(2, '0') }}</span><strong>{{ item.title || '未命名页面' }}</strong></button></div>
          <div class="slides-canvas" v-if="currentPage"><div class="slides-canvas-top"><span>科学课堂 · 第 {{ selectedIndex + 1 }} / {{ outline.length }} 页</span><el-icon><EditPen /></el-icon></div><h3>{{ currentPage.title || '未命名页面' }}</h3><p style="white-space:pre-line">{{ currentPage.content || '在下方填写本页内容。' }}</p><span class="slides-canvas-footer">{{ form.grade || '小学科学' }} · {{ form.topic || '课程主题' }}</span></div>
          <div class="slides-editor" v-if="currentPage"><div class="slides-editor-title"><el-icon><EditPen /></el-icon><strong>编辑当前页</strong></div><el-input v-model="currentPage.title" maxlength="60" placeholder="页面标题" aria-label="页面标题"/><el-input v-model="currentPage.content" type="textarea" :rows="6" maxlength="1600" placeholder="页面详实内容、图解建议与教师追问" aria-label="页面内容"/></div>
          <div class="slides-page-actions"><el-button :icon="ArrowLeft" :disabled="selectedIndex === 0" @click="movePage(-1)">前移</el-button><el-button :icon="ArrowRight" :disabled="selectedIndex === outline.length - 1" @click="movePage(1)">后移</el-button><el-button :icon="CirclePlus" @click="addPage">添加页</el-button><el-button :icon="Delete" :disabled="outline.length <= 1" @click="deletePage">删除页</el-button></div>
        </template>
      </section>
    </div>
  </main>
</template>
