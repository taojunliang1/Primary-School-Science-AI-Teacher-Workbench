<script setup>
import { computed, onMounted, ref } from 'vue'
import { ArrowRight, Top, Paperclip, Close, MagicStick, Switch, ArrowDown, Reading, TrendCharts, EditPen, Document, Calendar, Tickets } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { useWorkspaceIO } from '../data/workspaceApi'
import { classPreference, deskRequest } from '../data/teachingDesk'

const props = defineProps({
  teacher: String, accountId: Number, courses: Number, pending: Number, getToken: Function,
})
const emit = defineEmits(['open', 'ask', 'mistakes', 'classic', 'prep'])
const { request, busy, error, run } = useWorkspaceIO(props.getToken)
const input = ref(''), mode = ref('auto'), model = ref('science'), files = ref([]), picker = ref(null)
const modes = { auto:'智能分流', chat:'AI 对话', mistakes:'错题查询', prep:'备课草稿' }
const tools = [
  { icon: Reading, title: 'AI 错题本', hint: '按知识点整理错题', tab:'book' },
  { icon: TrendCharts, title: '周期报告', hint: '查看周报、月报与建议', tab:'report' },
  { icon: EditPen, title: '同类出题', hint: '生成变式题，审核入库', tab:'bank' },
  { icon: Document, title: '课件创作', hint: '从备课包生成 PPTX', key:'prep' },
]
const selected = ref(null), week = ref(null), spaces = ref([])
const destination = computed(() => files.value.length ? 'chat' : mode.value === 'prep' ? 'prep'
  : deskRequest(input.value, mode.value) ? 'mistakes' : 'chat')
const hour = new Date().getHours()
const greeting = hour < 6 ? '夜深了' : hour < 12 ? '上午好' : hour < 18 ? '下午好' : '晚上好'
const placeholder = computed(() => ({
  auto:'今天想完成什么？试试「汇总上周错题」或「帮我设计一节浮力探究课」',
  chat:'输入教学问题，或附上需要分析的资料…',
  prep:'填写课题或教学目标，带入备课包继续编辑…',
  mistakes:'例如「整理本周错题」「查看上月错题报告」或「空气占据空间同类练习」',
})[mode.value])
function ask() {
  if (!input.value.trim() && !files.value.length) return
  const text = input.value.trim()
  if (destination.value === 'mistakes') emit('mistakes', deskRequest(text, mode.value))
  else if (destination.value === 'prep') emit('prep', {title: text.split('\n')[0].slice(0, 80), objectives: text})
  else emit('ask', { text, model: model.value, send: true, files: files.value })
}
function onEnter(event) {
  if (!event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault()
    ask()
  }
}
function addFiles(event) {
  for (const file of event.target.files) {
    const image = /\.(png|jpe?g|gif|webp)$/i.test(file.name)
    if ((!image && !/\.(pdf|docx|txt|csv)$/i.test(file.name)) || file.size > (image ? 10 : 5) * 1048576 || files.value.length >= 4) {
      ElMessage.warning('最多 4 份资料，每张图片限 10 MB，每份文档限 5 MB。')
      break
    }
    files.value.push(file)
  }
  event.target.value = ''
}
function refresh() {
  run('读取本周错题', async () => {
    const pref = classPreference(props.accountId)
    spaces.value = await request('get', '/collaboration/workspaces')
    const space = spaces.value.find(s => s.id === pref.spaceId) || spaces.value[0]
    if (!space) return
    const classes = await request('get', '/school/workspaces/' + space.id + '/classes')
    selected.value = classes.find(c => c.id === pref.classId) || classes[0]
    if (selected.value) week.value = await request('get', '/school/classes/' + selected.value.id + '/mistakes', null, {params:{period:'week'}})
  })
}
onMounted(refresh)
</script>
<template>
  <section class="desk" aria-label="AI 教师工作台">
    <header class="desk-hero">
      <svg class="desk-art" viewBox="0 0 370 220" aria-hidden="true">
        <defs>
          <radialGradient id="desk-sphere" cx=".29" cy=".2" r=".83"><stop stop-color="#eaffff"/><stop offset=".55" stop-color="#62d8bb"/><stop offset="1" stop-color="#18a690"/></radialGradient>
          <pattern id="desk-dots" width="15" height="15" patternUnits="userSpaceOnUse"><circle r="1.2" cx="2" cy="2" fill="#2c937e" opacity=".16"/></pattern>
        </defs>
        <path d="M35 24h285v180H35z" fill="url(#desk-dots)"/>
        <g transform="translate(202 112) rotate(-24)" fill="none" stroke="#1caa93" stroke-width="1.8">
          <ellipse rx="122" ry="42" opacity=".65"/><ellipse rx="122" ry="42" transform="rotate(60)" opacity=".35"/><ellipse rx="122" ry="42" transform="rotate(120)" opacity=".55"/>
          <circle r="32" fill="url(#desk-sphere)" stroke="white" stroke-width="2"/><circle cx="-113" cy="16" r="9" fill="#79d7c6" stroke="white" stroke-width="2"/>
          <circle transform="rotate(60)" cx="98" cy="-25" r="7" stroke="white" fill="#f7b15f"/><circle transform="rotate(120)" cx="-103" cy="23" r="6" fill="#8989dd" stroke="white"/>
        </g>
        <path d="M93 20q0 16 15 16Q93 36 93 52 93 36 78 36 93 36 93 20M329 97q0 11 11 11-11 0-11 11 0-11-11-11 11 0 11-11" fill="#4ab89a"/>
      </svg>
      <div class="desk-top"><span><el-icon><MagicStick/></el-icon> AI 教师工作台</span><button type="button" @click="emit('classic')"><el-icon><Switch/></el-icon>经典首页</button></div>
      <h1>{{ greeting }}，{{ teacher }}<span>。</span></h1>
      <p>今天<template v-if="courses != null">有 <b>{{ courses }}</b> 节科学课</template><template v-else>的课程正在核对</template><template v-if="pending != null">，<b>{{ pending }}</b> 项任务待办</template>。想先从哪里开始？</p>
      <form class="desk-compose" @submit.prevent="ask">
        <textarea v-model="input" aria-label="输入教学任务" :placeholder="placeholder" maxlength="4000" rows="2" @keydown.enter="onEnter"/>
        <div v-if="files.length" class="desk-files"><button v-for="(file,i) in files" :key="i" type="button" @click="files.splice(i,1)">{{ file.name }} <el-icon><Close/></el-icon></button></div>
        <div class="desk-controls">
          <input ref="picker" type="file" hidden multiple accept=".png,.jpg,.jpeg,.gif,.webp,.pdf,.docx,.txt,.csv" @change="addFiles"/>
          <button v-if="['auto','chat'].includes(mode)" type="button" aria-label="添加对话资料" title="附加教学资料并发送到 AI 对话" @click="picker.click()"><el-icon><Paperclip/></el-icon></button>
          <el-dropdown trigger="click" :disabled="!!files.length" @command="mode=$event">
            <button type="button" class="mode-chip">{{ files.length ? 'AI 对话' : modes[mode] }} <el-icon><ArrowDown/></el-icon></button>
            <template #dropdown><el-dropdown-menu><el-dropdown-item v-for="(name,id) in modes" :key="id" :command="id">{{ name }}</el-dropdown-item></el-dropdown-menu></template>
          </el-dropdown>
          <div class="desk-spacer"/>
          <el-dropdown v-if="destination==='chat'" trigger="click" @command="model=$event">
            <button type="button" class="model-choice">{{ model==='science'?'DeepSeek Flash':'DeepSeek V4 Pro' }} <el-icon><ArrowDown/></el-icon></button>
            <template #dropdown><el-dropdown-menu><el-dropdown-item command="science">DeepSeek Flash</el-dropdown-item><el-dropdown-item command="general">DeepSeek V4 Pro</el-dropdown-item></el-dropdown-menu></template>
          </el-dropdown>
          <span v-else class="desk-route">{{ destination==='prep'?'带入备课包':'打开错题中心' }}</span>
          <button class="desk-send" type="submit" :disabled="!input.trim()&&!files.length" :aria-label="destination==='chat'?'发送到 AI 对话':'打开教学任务'"><el-icon><Top/></el-icon></button>
        </div>
      </form>
    </header>
    <div class="desk-tools">
      <button v-for="t in tools" :key="t.title" type="button" @click="t.tab ? emit('mistakes',{tab:t.tab}) : emit('open',t.key,t.title)">
        <span class="desk-tool-icon"><el-icon><component :is="t.icon"/></el-icon></span>
        <span><strong>{{t.title}}</strong><small>{{t.hint}}</small></span><el-icon><ArrowRight/></el-icon>
      </button>
    </div>
    <div class="desk-brief">
      <strong><el-icon><Tickets/></el-icon>本周学情</strong>
      <span v-if="busy" role="status">正在整理已发布的作业反馈…</span>
      <template v-else-if="error"><span role="alert">{{error}}</span><button @click="refresh">重新读取</button></template>
      <template v-else-if="week">
        <span>{{selected.name}} · {{week.totals.count}} 个题次需巩固<template v-if="week.knowledgePoints[0]">，优先关注「{{week.knowledgePoints[0].label}}」</template><template v-else>，可查看往期记录</template></span>
        <button @click="emit('mistakes',{tab:'report'})">查看周报 <el-icon><ArrowRight/></el-icon></button>
      </template>
      <template v-else><span>{{spaces.length?'建立班级并发布作业反馈后，可按周查看错题。':'创建或加入教师协作空间，开始整理班级错题。'}}</span><button @click="emit('open',spaces.length?'school':'collaboration')">{{ spaces.length?'管理班级':'教师协作空间' }} <el-icon><ArrowRight/></el-icon></button></template>
    </div>
  </section>
</template>
<style scoped>
.desk{--ink:var(--el-text-color-primary);--accent:var(--el-color-primary-dark-2,#87576c);display:grid;gap:16px;margin-bottom:20px}
.desk-hero{position:relative;isolation:isolate;overflow:hidden;background:linear-gradient(112deg,#f9f6fb,#f7ecf2);border:1px solid #eadfe5;padding:24px clamp(20px,3vw,48px) 26px;border-radius:16px}
.theme-science .desk-hero{background:radial-gradient(ellipse at 81% 110%,#c8f1ef,transparent 55%),linear-gradient(115deg,#f7fffd,#def6ed 70%,#e5f7f3);border-color:#d5ebe4}
.desk-art{position:absolute;z-index:-1;width:min(34%,390px);top:2px;right:4%;opacity:.75;pointer-events:none}
.desk-top,.desk-top span,.desk button,.desk-controls,.desk-brief,.desk-brief strong,.desk-files{display:flex;align-items:center;gap:8px}
.desk button{font:inherit;cursor:pointer;border:0;background:none;color:inherit;padding:0}
.desk-top{justify-content:space-between;color:var(--accent);font-weight:600;font-size:13px}
.desk .desk-top button{font-size:12px;font-weight:500;background:#ffffffd9;padding:7px 13px;border-radius:18px;border:1px solid #ffffff}
.desk h1{margin:10px 0 4px;font-size:clamp(24px,2.15vw,34px);letter-spacing:.02em;color:var(--ink);line-height:1.45}
.desk h1 span,.desk b{color:var(--accent)}
.desk p{margin:0 0 18px;color:#546560;font-size:14px;line-height:1.8}
.desk-compose{position:relative;background:white;border-radius:16px;border:1px solid #d6e6e2;box-shadow:0 6px 23px #22534d0c;padding:16px 18px 12px}
.desk-compose:focus-within{border-color:var(--el-color-primary);box-shadow:0 3px 20px #28a08016}
.desk-compose textarea{width:100%;resize:none;outline:0;border:0;padding:0;font:inherit;font-size:15px;line-height:1.6;background:none;color:#293f3b}
.desk-compose textarea::placeholder{color:#82918f}
.desk-controls{margin-top:7px;font-size:13px;color:#677a76}
.desk-controls>button:first-of-type{font-size:19px;padding:6px}
.desk .mode-chip,.desk .model-choice{padding:7px 10px;border-radius:8px;font-size:13px}
.desk .mode-chip{background:var(--el-color-primary-light-9);color:var(--accent)}
.desk .model-choice:hover,.desk-controls>button:first-of-type:hover{background:#f3f6f6;border-radius:8px}
.desk-spacer{flex:1}
.desk .desk-send{color:#fff;background:var(--accent);justify-content:center;width:36px;height:36px;border-radius:50%;font-size:21px}
.desk .desk-send:disabled{background:#dae5e1;color:white;cursor:default}
.desk-files{flex-wrap:wrap}.desk-files button{font-size:12px;padding:6px;border-radius:6px;background:#f4f7f7;overflow-wrap:anywhere}
.desk-tools{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.desk-tools button{--tone:#087f72;--tint:#e2f7ef;text-align:left;padding:19px 16px;gap:13px;border:1px solid #e3ebe9;border-radius:12px;background:#fff;transition:box-shadow .18s,border-color .18s}
.desk-tools button:nth-child(2){--tone:#3971c6;--tint:#e9f1ff}
.desk-tools button:nth-child(3){--tone:#9263cf;--tint:#f2eafa}
.desk-tools button:nth-child(4){--tone:#c87a29;--tint:#fff1df}
.desk-tools button:hover{border-color:var(--tone);box-shadow:0 5px 16px #2c6c6411}
.desk-tool-icon{flex:none;display:grid;place-items:center;width:43px;height:43px;font-size:23px;color:var(--tone);background:var(--tint);border-radius:12px}
.desk-tools button>.el-icon{font-size:13px;color:#9baaa6;margin-left:auto}
.desk-tools strong,.desk-tools small{display:block}
.desk-tools strong{font-size:15px;color:#223a36}.desk-tools small{font-size:12px;color:#74837f;line-height:1.5;margin-top:4px}
.desk-brief{background:white;border:1px solid #e4ece9;border-radius:10px;font-size:13px;color:#566d67;gap:15px;padding:16px 20px;line-height:1.65}
.desk-brief strong{color:var(--ink);font-size:14px;white-space:nowrap}
.desk-brief button{margin-left:auto;color:var(--accent);font-weight:600;white-space:nowrap}
.desk-brief .el-icon{font-size:17px}
@media(max-width:1240px){.desk-tools{grid-template-columns:repeat(2,minmax(0,1fr))}.desk-tools button{padding:14px}}
@media(max-width:700px){.desk{gap:11px}.desk-hero{padding:16px 13px}.desk-tools{gap:9px}.desk-tools button{padding:13px 10px;gap:7px}.desk-tools small,.desk-tools button>.el-icon{display:none}.desk-tool-icon{width:30px;height:30px;font-size:17px;border-radius:8px}.desk-tools strong{font-size:13px}.desk-brief{flex-wrap:wrap;gap:7px;padding:14px}.desk-brief span{order:3;width:100%}.desk-art{top:33px;width:46%;right:-3%;opacity:.4}.desk p{font-size:12px}.desk-compose{padding:12px}.desk-compose textarea{font-size:14px}.desk-controls{gap:3px}.desk .mode-chip,.desk .model-choice,.desk-route{padding:6px 3px;font-size:11px;gap:3px}.desk .desk-send{width:31px;height:31px}.desk-controls>button:first-of-type{padding:3px}}
</style>
