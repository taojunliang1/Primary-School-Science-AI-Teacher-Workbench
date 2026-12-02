<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Camera, Delete, Download, MagicStick, Plus, Refresh, View } from '@element-plus/icons-vue'
import { encodeChatImage } from '../data/chatApi'
import { diagnosisDraft, diagnosisError, diagnosisRequest, diagnosisStatuses, evidenceProblem } from '../data/diagnosisApi'
import ChatArtifact from './ChatArtifact.vue'

const props = defineProps({
  lesson: { type: Object, required: true }, rubric: { type: Object, default: null },
  rubricEditing: Boolean, getToken: { type: Function, required: true },
})
const emit = defineEmits(['busy-change', 'open-prep'])
const files = ref([]), uploadInput = ref(null), studentAlias = ref('匿名小组')
const records = ref([]), selected = ref(null), form = ref(null), stored = ref('')
const busy = ref(''), problem = ref(''), notice = ref(''), loaded = ref(false)
const imageUrls = ref([]), imageProblem = ref(''), appendedDeck = ref(null)
const cardUrl = ref(''), cardOpen = ref(false), school = ref('')
let controller, imageController
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== stored.value)
const rubricReady = computed(() => props.rubric?.revision > 0 && props.rubric.criteria?.length && props.rubric.basis === props.rubric.currentBasis && !props.rubricEditing)
const stale = computed(() => !!selected.value && (selected.value.stale || selected.value.rubricRevision !== props.rubric?.revision || selected.value.basis !== props.rubric?.currentBasis))
const locked = computed(() => !!busy.value || stale.value || !!selected.value?.appendedRevision)
const validation = computed(() => evidenceProblem(form.value))
const readyForOutputs = computed(() => selected.value?.status === 'confirmed' && !stale.value && !dirty.value && !busy.value && !props.rubricEditing)
const activeStep = computed(() => !selected.value ? 0 : selected.value.status === 'draft' || dirty.value ? 1 : selected.value.appendedRevision ? 3 : 2)
watch(busy, value => emit('busy-change', !!value))

function revokeImages() {
  imageUrls.value.forEach(image => URL.revokeObjectURL(image.url))
  imageUrls.value = []
}
function clearFiles() {
  files.value.forEach(item => URL.revokeObjectURL(item.url))
  files.value = []
}
function revokeCard() { if (cardUrl.value) URL.revokeObjectURL(cardUrl.value); cardUrl.value = '' }
function resetRecord() {
  imageController?.abort(); revokeImages(); revokeCard()
  selected.value = null; form.value = null; stored.value = ''; appendedDeck.value = null
}
async function canLeave() {
  if (!dirty.value && !busy.value && !files.value.length) return true
  try {
    await ElMessageBox.confirm(busy.value ? '当前操作正在处理中。离开后将停止等待；可以稍后从诊断历史重新载入服务器已保存的结果。' : dirty.value ? '诊断核对内容尚未确认保存，离开会丢失这些编辑。服务器中的原记录仍保留。' : '已选择的照片尚未发送，离开会清除本次照片选择。', '离开实验诊断', { confirmButtonText: '离开', cancelButtonText: '继续当前操作', type: 'warning' })
    return true
  } catch { return false }
}
defineExpose({ canLeave })

async function perform(label, action) {
  if (busy.value) return
  const token = props.getToken(), lessonId = props.lesson.id
  const current = new AbortController(); controller = current
  busy.value = label; problem.value = ''; notice.value = ''
  const valid = () => controller === current && !current.signal.aborted && token === props.getToken() && lessonId === props.lesson.id
  const request = options => diagnosisRequest({ token, lessonId, signal: current.signal, ...options })
  try { await action({ request, valid, token, lessonId, signal: current.signal }) }
  catch (error) { if (valid()) problem.value = await diagnosisError(error) }
  finally { if (controller === current) busy.value = '' }
}
async function loadImages(record) {
  imageController?.abort(); revokeImages(); imageProblem.value = ''
  const current = new AbortController(); imageController = current
  const token = props.getToken(), lessonId = props.lesson.id
  const urls = []
  try {
    for (const image of record.images || []) {
      const blob = await diagnosisRequest({ token, lessonId, path: `/${record.id}/images/${image.index}`, signal: current.signal, responseType: 'blob' })
      if (current.signal.aborted || selected.value?.id !== record.id || token !== props.getToken()) break
      urls.push({ ...image, url: URL.createObjectURL(blob) })
    }
    if (!current.signal.aborted && selected.value?.id === record.id && token === props.getToken()) imageUrls.value = urls
    else urls.forEach(image => URL.revokeObjectURL(image.url))
  } catch (error) {
    urls.forEach(image => URL.revokeObjectURL(image.url))
    if (!current.signal.aborted) imageProblem.value = '原图载入失败，请重新载入记录后核对。'
  }
}
function setRecord(record) {
  selected.value = record; form.value = diagnosisDraft(record); stored.value = JSON.stringify(form.value)
  appendedDeck.value = null; revokeCard(); void loadImages(record)
}
function remember(record) {
  records.value = [record, ...records.value.filter(item => item.id !== record.id)]
}
async function reload() {
  if (dirty.value && !await canLeave()) return
  await perform('载入历史', async ({request, valid}) => {
    const list = await request({})
    if (!valid()) return
    records.value = list; loaded.value = true
    if (selected.value) {
      const record = list.find(item => item.id === selected.value.id)
      if (record) setRecord(record)
      else resetRecord()
    }
  })
}
async function selectRecord(record) {
  if (busy.value || (dirty.value && !await canLeave())) return
  await perform('载入记录', async ({request, valid}) => {
    const data = await request({path: `/${record.id}`})
    if (valid()) { setRecord(data); remember(data) }
  })
}
async function newDiagnosis() {
  if (busy.value || (dirty.value && !await canLeave())) return
  resetRecord(); problem.value = ''; notice.value = ''; uploadInput.value?.focus()
}
function addFiles(event) {
  const chosen = Array.from(event.target.files || []); event.target.value = ''
  if (busy.value) return
  for (const file of chosen) {
    if (files.value.length >= 2) { ElMessage.warning('每次最多选择两张实验记录单照片。'); break }
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
      ElMessage.warning('请选择每张 5 MB 以内的 JPEG、PNG 或 WebP 图片。'); continue
    }
    files.value.push({ file, url: URL.createObjectURL(file), id: crypto.randomUUID() })
  }
}
function removeFile(id) {
  const file = files.value.find(item => item.id === id)
  if (file) URL.revokeObjectURL(file.url)
  files.value = files.value.filter(item => item.id !== id)
}
async function diagnose() {
  if (!rubricReady.value || !files.value.length || busy.value) return
  if (dirty.value && !await canLeave()) return
  const snapshots = [...files.value]
  const rubricRevision = props.rubric.revision, basis = props.rubric.basis
  await perform('AI 正在核对记录单', async ({request, valid}) => {
    const images = await Promise.all(snapshots.map(async item => ({
      filename: item.file.name.replace(/\.[^.]+$/, '').slice(0, 100) + '.jpg',
      contentBase64: await encodeChatImage(item.file, 2200),
    })))
    if (!valid()) return
    const data = await request({method: 'post', data: {studentAlias: studentAlias.value.trim() || '匿名小组', rubricRevision, basis, images}})
    if (!valid()) return
    remember(data); setRecord(data); clearFiles(); loaded.value = true
    notice.value = 'AI 诊断草稿已保存。请对照原图核对转录和每项证据，再确认保存。'
  })
}
async function confirmDiagnosis() {
  if (!form.value || validation.value || locked.value || props.rubricEditing) return
  await perform('保存教师确认', async ({request, valid}) => {
    const data = await request({method: 'put', path: `/${selected.value.id}`, data: diagnosisDraft(form.value)})
    if (!valid()) return
    remember(data); setRecord(data); notice.value = '已保存教师确认结果，可以生成讲评页和成长反馈卡。'
  })
}
async function appendSlide() {
  if (!readyForOutputs.value || selected.value.appendedRevision) return
  try { await ElMessageBox.confirm('将根据这份已确认的诊断追加 1 页讲评，并保存为课件新版本。原有版本可在备课中心恢复。', '追加讲评页', { confirmButtonText: '追加并保存新版本', cancelButtonText: '取消' }) }
  catch { return }
  await perform('回写讲评页', async ({request, valid, token, lessonId, signal}) => {
    let current
    try { current = (await axios.get(`/api/v1/prep/lessons/${lessonId}/deck`, { signal, headers: {Authorization: 'Bearer ' + token}, timeout: 30000 })).data }
    catch (error) { if (error.response?.status === 404) throw new Error('本课尚未保存课件，请先在 AI 备课中心生成或关联课件。'); throw error }
    if (!valid()) return
    const data = await request({method: 'post', path: `/${selected.value.id}/append`, data: {revision: current.revision, diagnosisRevision: selected.value.revision}})
    if (!valid()) return
    const fresh = await request({path: `/${selected.value.id}`})
    if (!valid()) return
    remember(fresh); setRecord(fresh); appendedDeck.value = data
    notice.value = `讲评页已追加，课件现为 v${data.revision}。可预览下载，或到备课中心继续编辑。`
  })
}
async function feedback(format, preview = false) {
  if (!readyForOutputs.value) return
  await perform(preview ? '生成反馈卡预览' : '导出反馈卡', async ({request, valid}) => {
    const blob = await request({path: `/${selected.value.id}/feedback.${format}`, responseType: 'blob', params: {school: school.value.trim()}})
    if (!valid()) return
    if (preview) { revokeCard(); cardUrl.value = URL.createObjectURL(blob); cardOpen.value = true }
    else {
      const url = URL.createObjectURL(blob), link = document.createElement('a')
      link.href = url; link.download = `科学探究成长反馈卡-${selected.value.id}.${format}`; link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    }
  })
}
async function deleteRecord() {
  if (!selected.value || busy.value) return
  try { await ElMessageBox.confirm('删除这份诊断及其私有照片？已经写入课件的讲评页、历史版本及已下载的反馈卡仍会保留。', '删除诊断记录', {confirmButtonText:'删除记录与照片',cancelButtonText:'取消',type:'warning'}) }
  catch { return }
  await perform('删除记录', async ({request, valid}) => {
    const id = selected.value.id
    await request({method:'delete',path:`/${id}`})
    if (valid()) { records.value = records.value.filter(record => record.id !== id); resetRecord(); notice.value = '记录及照片已删除。' }
  })
}
function beforeUnload(event) { if (dirty.value || busy.value || files.value.length) { event.preventDefault(); event.returnValue = '' } }
window.addEventListener('beforeunload', beforeUnload)
watch(() => props.lesson.id, () => {
  controller?.abort(); busy.value = ''; loaded.value = false; records.value = []; problem.value = ''; notice.value = ''
  resetRecord(); clearFiles(); void reload()
}, {immediate:true})
onBeforeUnmount(() => {
  controller?.abort(); imageController?.abort(); clearFiles(); revokeImages(); revokeCard()
  emit('busy-change', false); window.removeEventListener('beforeunload', beforeUnload)
})
function statusLabel(value) { return diagnosisStatuses.find(status => status.value === value) }
function timeLabel(value) { return value ? new Date(value).toLocaleString('zh-CN', {hour12:false}) : '' }
</script>

<template>
  <section class="diagnosis-work" aria-label="实验记录单诊断">
    <header class="diagnosis-heading"><div><small>从学生证据到下一节课</small><h2>实验记录单 · AI 诊断</h2><p>用已确认的量表核对照片，教师确认后生成讲评与成长反馈。</p></div><el-button :icon="Plus" :disabled="!!busy" @click="newDiagnosis">新建诊断</el-button></header>
    <el-steps :active="activeStep" finish-status="success" simple><el-step title="上传记录单"/><el-step title="教师核对"/><el-step title="讲评与反馈"/></el-steps>
    <el-alert v-if="!rubricReady" title="请先保存并确认当前课题的最新评价量表，再上传记录单进行诊断。" type="info" :closable="false" show-icon/>
    <el-alert v-if="problem" :title="problem" type="error" :closable="false" show-icon/>
    <el-alert v-if="notice" :title="notice" type="success" :closable="false"/>
    <p v-if="busy" role="status" class="diagnosis-progress">{{ busy }}…请保留当前页面。</p>

    <div class="diagnosis-columns">
      <aside class="diagnosis-history"><div class="diagnosis-row"><h3>诊断历史</h3><el-button text :icon="Refresh" :disabled="!!busy" aria-label="刷新诊断历史" @click="reload"/></div>
        <p v-if="loaded && !records.length" class="diagnosis-muted">本课还没有诊断记录。</p>
        <button v-for="record in records" :key="record.id" class="diagnosis-history-item" :class="{'is-selected':selected?.id===record.id}" :disabled="!!busy" @click="selectRecord(record)">
          <strong>{{ record.studentAlias }}</strong><span>{{ timeLabel(record.createdAt) }}</span><em>{{ record.stale ? '依据已更新' : record.status==='confirmed' ? '教师已确认' : '待教师核对' }}</em>
        </button>
      </aside>
      <div class="diagnosis-main">
        <section v-if="!selected" class="diagnosis-upload"><h3>上传实验记录单</h3><p>仅使用小组代号即可；上传前建议遮住姓名、学号等无关信息。最多 2 张，每张 5 MB 以内。</p>
          <label for="diagnosis-alias">记录代号</label><el-input id="diagnosis-alias" v-model="studentAlias" maxlength="40" placeholder="例如：第三小组" :disabled="!!busy"/>
          <div class="diagnosis-photo-list"><figure v-for="(item,index) in files" :key="item.id"><img :src="item.url" :alt="'待诊断图片 '+(index+1)"/><figcaption>{{ item.file.name }}</figcaption><el-button text type="danger" :disabled="!!busy" @click="removeFile(item.id)">移除</el-button></figure></div>
          <input ref="uploadInput" class="diagnosis-hidden" type="file" accept="image/jpeg,image/png,image/webp" multiple @change="addFiles"/>
          <div class="diagnosis-row"><el-button :icon="Camera" :disabled="!!busy || files.length>=2" @click="uploadInput?.click()">选择记录单照片</el-button><el-button type="primary" :icon="MagicStick" :loading="busy==='AI 正在核对记录单'" :disabled="!rubricReady || !files.length || !!busy" @click="diagnose">按当前量表 AI 诊断</el-button></div>
          <p class="diagnosis-muted">点击「AI 诊断」后，照片才会发送给已配置的 DeepSeek 视觉模型。看不清或未记录的部分标为“证据不足”，不会自动计分。</p>
        </section>

        <template v-else-if="form">
          <div class="diagnosis-row"><h3>{{ selected.studentAlias }} · 核对记录</h3><el-tag :type="selected.status==='confirmed' ? 'success':'warning'">{{ selected.status==='confirmed' ? '教师已确认':'AI 草稿' }}</el-tag><el-tag v-if="dirty" type="warning">有未保存修改</el-tag><el-button text type="danger" :icon="Delete" :disabled="!!busy" @click="deleteRecord">删除</el-button></div>
          <el-alert v-if="stale" title="本课资料或量表已更新。这份记录保留作历史，不能继续确认、回写或导出；请使用新量表重新诊断。" type="warning" :closable="false"/>
          <el-alert v-if="selected.appendedRevision" :title="'讲评已写入课件 v'+selected.appendedRevision+'。为保持记录一致，此诊断不再改写；可新建诊断。'" type="info" :closable="false"/>
          <el-alert v-if="imageProblem" :title="imageProblem" type="warning" :closable="false"/>
          <div class="diagnosis-photo-list"><figure v-for="image in imageUrls" :key="image.index"><el-image :src="image.url" :preview-src-list="imageUrls.map(item=>item.url)" fit="contain" :alt="'记录单原图 '+image.index"/><figcaption>原图 {{ image.index }} · {{ image.filename }}</figcaption></figure></div>
          <details open class="diagnosis-transcripts"><summary>先核对图片转录，再核对评价依据</summary><div v-for="item in form.transcripts" :key="item.imageIndex"><div class="diagnosis-row"><b>图片 {{ item.imageIndex }}</b><el-select v-model="item.legibility" :disabled="locked" aria-label="图片清晰程度"><el-option label="可清楚识读" value="clear"/><el-option label="部分可识读" value="partial"/><el-option label="无法可靠识读" value="unreadable"/></el-select></div><el-input v-model="item.text" :disabled="locked" type="textarea" :rows="4" maxlength="5000" :aria-label="'图片'+item.imageIndex+'转录文字'"/></div></details>
          <label for="diagnosis-edit-alias">记录代号</label><el-input id="diagnosis-edit-alias" v-model="form.studentAlias" maxlength="40" :disabled="locked"/>
          <article v-for="(row,index) in form.results" :key="row.criterionIndex" class="diagnosis-criterion">
            <div class="diagnosis-row"><h4>{{ selected.criteria[row.criterionIndex]?.dimension || '评价维度 '+(index+1) }}</h4><el-tag :type="statusLabel(row.status)?.type">{{ statusLabel(row.status)?.label }}</el-tag></div>
            <p class="diagnosis-source">量表依据：{{ selected.criteria[row.criterionIndex]?.evidence }}</p>
            <div class="diagnosis-fields"><div><label>判断状态</label><el-select v-model="row.status" :disabled="locked" :aria-label="'维度'+(index+1)+'判断状态'"><el-option v-for="status in diagnosisStatuses" :key="status.value" :value="status.value" :label="status.label"/></el-select></div><div><label>来自哪张图</label><el-select v-model="row.imageIndex" clearable :disabled="locked" :aria-label="'维度'+(index+1)+'证据图片'" @clear="row.imageIndex=null"><el-option v-for="image in selected.images" :key="image.index" :value="image.index" :label="'图片 '+image.index"/></el-select></div></div>
            <label>证据原文</label><el-input v-model="row.evidenceQuote" :disabled="locked" type="textarea" :autosize="{minRows:1,maxRows:4}" maxlength="240" placeholder="逐字核对原图转录，缺少证据时留空并选证据不足" :aria-label="'维度'+(index+1)+'证据原文'"/>
            <label>证据位置</label><el-input v-model="row.location" :disabled="locked" maxlength="100" placeholder="例如：图片1中部的观察记录第2行" :aria-label="'维度'+(index+1)+'证据位置'"/>
            <label>教师追问与支持建议</label><el-input v-model="row.suggestion" :disabled="locked" type="textarea" :autosize="{minRows:2,maxRows:5}" maxlength="180" :aria-label="'维度'+(index+1)+'教师建议'"/>
          </article>
          <label>综合反馈</label><el-input v-model="form.summary" :disabled="locked" type="textarea" :rows="3" maxlength="400" aria-label="综合反馈"/>
          <div class="diagnosis-next"><label>下一步学习行动</label><div v-for="(_,index) in form.nextSteps" :key="index" class="diagnosis-row"><el-input v-model="form.nextSteps[index]" :disabled="locked" maxlength="180" :aria-label="'下一步行动'+(index+1)"/><el-button text :disabled="locked || form.nextSteps.length<=1" :icon="Delete" @click="form.nextSteps.splice(index,1)" aria-label="删除行动"/></div><el-button text :disabled="locked || form.nextSteps.length>=4" @click="form.nextSteps.push('')">添加行动</el-button></div>
          <p v-if="validation" class="diagnosis-validation">{{ validation }}</p>
          <div class="diagnosis-row"><el-button type="primary" :disabled="locked || !!validation || props.rubricEditing || (!dirty && selected.status==='confirmed')" :loading="busy==='保存教师确认'" @click="confirmDiagnosis">核对无误，确认保存</el-button><span class="diagnosis-muted">AI 草稿需教师确认，不作为自动评分。</span></div>
          <section class="diagnosis-outputs"><h3>把反馈带回课堂</h3><p>基于已确认记录，生成讲评页与成长反馈卡。</p><div class="diagnosis-row"><el-button :icon="Plus" :disabled="!readyForOutputs || !!selected.appendedRevision" @click="appendSlide">{{ selected.appendedRevision ? '讲评页已回写' : '追加 1 页讲评到课件' }}</el-button><el-button text @click="emit('open-prep')">前往 AI 备课中心</el-button></div>
            <ChatArtifact v-if="appendedDeck?.artifact" :artifact="appendedDeck.artifact" :get-token="getToken"/>
            <label for="feedback-school">反馈卡落款（选填）</label><el-input id="feedback-school" v-model="school" maxlength="80" placeholder="例如：学校 / 科学工作室" :disabled="!!busy"/>
            <div class="diagnosis-row"><el-button :icon="View" :disabled="!readyForOutputs" @click="feedback('svg',true)">预览成长反馈卡</el-button><el-button :icon="Download" :disabled="!readyForOutputs" @click="feedback('png')">下载 PNG</el-button><el-button :disabled="!readyForOutputs" @click="feedback('svg')">下载 SVG</el-button></div>
          </section>
        </template>
      </div>
    </div>
    <el-dialog v-model="cardOpen" title="科学探究成长反馈卡" width="min(760px,95vw)" @closed="revokeCard"><img v-if="cardUrl" class="diagnosis-feedback-image" :src="cardUrl" alt="已确认的科学探究成长反馈卡"/><template #footer><el-button @click="cardOpen=false">关闭</el-button></template></el-dialog>
  </section>
</template>

<style scoped>
.diagnosis-work{display:grid;gap:16px;background:var(--el-bg-color);border:1px solid var(--el-border-color-light);border-radius:8px;padding:20px;min-width:0}
.diagnosis-heading,.diagnosis-row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.diagnosis-heading{justify-content:space-between}.diagnosis-heading small{font-size:12px;color:#0f766e;font-weight:600}.diagnosis-heading h2{margin:5px 0}.diagnosis-heading p{margin:0;color:var(--el-text-color-secondary)}
.diagnosis-columns{display:grid;grid-template-columns:205px minmax(0,1fr);gap:20px}.diagnosis-history{border-right:1px solid var(--el-border-color-light);padding-right:16px}.diagnosis-history h3{font-size:15px;margin:4px 0}.diagnosis-history-item{width:100%;display:grid;gap:5px;text-align:left;background:#f7faf8;border:1px solid transparent;padding:11px;border-radius:7px;margin-top:8px;color:var(--el-text-color-primary);cursor:pointer}.diagnosis-history-item.is-selected{border-color:#10b981;background:#ecfdf5}.diagnosis-history-item span{font-size:11px;color:#6b7280}.diagnosis-history-item em{font-size:12px;font-style:normal;color:#0f766e}.diagnosis-history-item:disabled{cursor:wait;opacity:.65}
.diagnosis-main{min-width:0;display:grid;gap:14px;align-content:start}.diagnosis-main h3,.diagnosis-main h4{margin:0}.diagnosis-main label{display:block;font-size:13px;font-weight:600;margin:4px 0}.diagnosis-main p{line-height:1.7;margin:4px 0}.diagnosis-muted{color:#6b7280;font-size:12px}.diagnosis-progress{margin:0;color:#0f766e}.diagnosis-hidden{display:none}.diagnosis-upload{display:grid;gap:12px}.diagnosis-photo-list{display:flex;gap:12px;flex-wrap:wrap}.diagnosis-photo-list figure{width:min(240px,100%);margin:0;padding:8px;background:#f8fafc;border-radius:6px;border:1px solid #e5e7eb}.diagnosis-photo-list img,.diagnosis-photo-list .el-image{width:100%;height:190px;object-fit:contain;background:white}.diagnosis-photo-list figcaption{font-size:12px;margin-top:6px;overflow-wrap:anywhere;color:#6b7280}.diagnosis-transcripts{background:#f8fafc;padding:12px;border-radius:6px}.diagnosis-transcripts summary{font-weight:600;cursor:pointer;margin-bottom:10px}.diagnosis-transcripts>div{margin-top:12px;display:grid;gap:8px}.diagnosis-transcripts .el-select{width:160px}.diagnosis-criterion{padding:16px;border:1px solid #e5e7eb;border-left:3px solid #14b8a6;border-radius:6px;display:grid;gap:8px}.diagnosis-source{font-size:12px;color:#6b7280;background:#f9fafb;padding:8px;border-radius:4px}.diagnosis-fields{display:grid;grid-template-columns:1fr 1fr;gap:12px}.diagnosis-validation{color:#b45309;font-size:12px}.diagnosis-next{display:grid;gap:8px}.diagnosis-next .el-input{flex:1;min-width:120px}.diagnosis-outputs{display:grid;gap:12px;border-top:1px solid #e5e7eb;padding-top:18px}.diagnosis-feedback-image{width:100%;display:block}
@media(max-width:900px){.diagnosis-columns{grid-template-columns:1fr}.diagnosis-history{border-right:0;border-bottom:1px solid #e5e7eb;padding:0 0 14px;max-height:220px;overflow:auto}.diagnosis-work{padding:14px}.diagnosis-fields{grid-template-columns:1fr}.diagnosis-work :deep(.el-step__title){font-size:12px}}
</style>
