<script setup>
import { computed, ref } from 'vue'
import { ArrowLeft, Check, CircleCheck, Close, Finished } from '@element-plus/icons-vue'
import { showTime } from '../data/workspaceApi'

const props = defineProps({
  round: { type: Object, required: true },
  answers: { type: Object, required: true },
  busy: Boolean,
})
const emit = defineEmits(['answer', 'submit', 'back'])
const index = ref(0)
const current = computed(() => props.round.questions[index.value])
const answered = computed(() => props.round.questions.filter(q => Number.isInteger(props.answers[q.id])).length)
const missing = computed(() => props.round.questions.findIndex(q => !Number.isInteger(props.answers[q.id])))
const letter = i => 'ABCD'[i]
const correct = q => q.selectedIndex === q.answerIndex
</script>

<template>
  <div class="collab-card quiz">
    <div class="quiz-toolbar">
      <button class="quiz-return" type="button" :disabled="busy" @click="emit('back')"><el-icon><ArrowLeft /></el-icon>返回题库</button>
      <small v-if="round.submittedAt">{{ showTime(round.submittedAt) }} 已交卷</small>
      <small v-else>请在 {{ showTime(round.expiresAt) }} 前交卷</small>
    </div>
    <h2>{{ round.label }} <span v-if="round.questionType">· {{ round.questionType }}</span></h2>
    <template v-if="!round.submittedAt">
      <div class="quiz-toolbar">
        <div class="quiz-steps" aria-label="答题卡">
          <button v-for="(q,i) in round.questions" :key="q.id" type="button" :aria-current="i===index?'step':undefined"
            :aria-label="'第'+(i+1)+'题，'+(answers[q.id]!=null?'已作答':'未作答')" :disabled="busy"
            :class="{done:answers[q.id]!=null}" @click="index=i">{{ i+1 }}</button>
        </div>
        <small role="status">已答 {{ answered }} / {{ round.total }} 题</small>
      </div>
      <fieldset :key="current.id" :disabled="busy" class="quiz-question">
        <legend>{{ index+1 }}. {{ current.prompt }}</legend>
        <label v-for="(option,i) in current.options" :key="i" class="quiz-choice" :class="{picked:answers[current.id]===i}">
          <input type="radio" :name="'practice-'+current.id" :value="i" :checked="answers[current.id]===i" @change="emit('answer',current.id,i)" />
          <b>{{ letter(i) }}</b><span>{{ option }}</span>
          <el-icon v-if="answers[current.id]===i" aria-hidden="true"><CircleCheck /></el-icon>
        </label>
      </fieldset>
      <div class="quiz-toolbar">
        <el-button :disabled="busy || !index" @click="index--">上一题</el-button>
        <el-button v-if="index < round.total-1" type="primary" :disabled="busy" @click="index++">下一题</el-button>
        <el-button v-else-if="missing>=0" :disabled="busy || index===missing" @click="index=missing">还有 {{ round.total-answered }} 题未答</el-button>
        <el-button v-else type="primary" :icon="Finished" :loading="busy" @click="emit('submit')">交卷看解析</el-button>
      </div>
      <p class="quiz-note">交卷后计入当前孩子的练习记录。离开或刷新后可以继续未过期的练习，已选答案不会保留。</p>
    </template>
    <template v-else>
      <div class="quiz-score" role="status">
        <div><span>本轮答对</span><strong>{{ round.correct }} / {{ round.total }} 题</strong></div>
        <p>{{ round.correct===round.total?'全部答对！试着用自己的话说说为什么。':'回看选项和解析，找一找哪一步需要再想想。' }}</p>
      </div>
      <article v-for="(q,i) in round.questions" :key="q.id" class="quiz-review">
        <div class="review-meta">
          <span :class="{miss:!correct(q)}"><el-icon><component :is="correct(q)?Check:Close" /></el-icon>{{ correct(q)?'答对了':'再想一想' }}</span>
          <small>{{ q.questionType }}</small>
        </div>
        <h3>{{ i+1 }}. {{ q.prompt }}</h3>
        <div v-for="(option,n) in q.options" :key="n" class="quiz-choice"
          :class="{picked:q.answerIndex===n, wrong:q.selectedIndex===n && !correct(q)}">
          <b>{{ letter(n) }}</b><span>{{ option }}</span>
          <small v-if="q.answerIndex===n">{{ correct(q)?'我的答案 · 正确':'正确答案' }}</small>
          <small v-else-if="q.selectedIndex===n">我的答案</small>
        </div>
        <p class="quiz-reason"><b>解析</b>{{ q.explanation }}</p>
      </article>
      <el-button type="primary" :disabled="busy" @click="emit('back')">回题库继续练习</el-button>
    </template>
  </div>
</template>

<style scoped>
.quiz { color: #263c38; overflow-wrap: anywhere; }
.quiz h2 { margin: 22px 0 20px; line-height: 1.5; }
.quiz h2 span { font-size: .88em; font-weight: 500; }
.quiz small, .quiz-note { font-size: 13px; color: #647973; line-height: 1.6; }
.quiz-toolbar, .quiz-steps, .quiz-return, .review-meta, .review-meta span, .quiz-score { display: flex; flex-wrap: wrap; align-items: center; gap: 9px; }
.quiz-toolbar { justify-content: space-between; }
.quiz-return { background: transparent; color: #076b57; border: 0; padding: 5px 0; gap: 5px; font-size: 14px; }
.quiz-steps { gap: 7px; }
.quiz-steps button { width: 32px; height: 32px; background: #fff; color: #4d615d; border: 1px solid #d8e4df; border-radius: 7px; font-size: 14px; }
.quiz-steps button.done { color: #08725c; border-color: #9fdac8; background: #eefaf5; }
.quiz-steps button[aria-current] { background: #07826c; border-color: #07826c; color: #fff; }
.quiz-question { border: none; padding: 0; margin: 24px 0; min-width: 0; }
.quiz-question legend, .quiz-review h3 { font-weight: 600; padding: 0; white-space: pre-wrap; display: block; font-size: 17px; margin: 0 0 10px; line-height: 1.7; }
.quiz-choice { display: grid; grid-template-columns: auto minmax(0,1fr) auto; align-items: center; gap: 12px; border: 1px solid #dfe9e5; border-radius: 8px; padding: 13px 16px; margin-top: 10px; line-height: 1.65; font-size: 15px; position: relative; }
.quiz-choice span { white-space: pre-wrap; }
.quiz-choice b { display: grid; place-items: center; height: 28px; width: 28px; color: #526660; background: #f1f5f4; border-radius: 50%; font-size: 14px; }
label.quiz-choice { cursor: pointer; }
label.quiz-choice:hover { border-color: #65b49b; }
label.quiz-choice:focus-within { outline: 2px solid #06886e; outline-offset: 2px; }
.quiz-choice input { position: absolute; height: 1px; width: 1px; opacity: 0; }
.quiz-choice.picked { color: #076b57; border-color: #54b397; background: #effbf6; }
.quiz-choice.picked b { color: #fff; background: #07826c; }
.quiz-choice.wrong { color: #973e29; background: #fff5f1; border-color: #f6bfab; }
.quiz-choice.wrong b { color: #fff; background: #bb553a; }
.quiz-choice small { color: inherit; }
.quiz-note { margin: 15px 0 0; }
.quiz-score { background: #edf9f4; color: #076b57; gap: 22px; padding: 16px; border-radius: 8px; font-size: 14px; }
.quiz-score span, .quiz-score strong { display: block; }
.quiz-score strong { font-size: 24px; margin-top: 7px; }
.quiz-score p { margin: 0; line-height: 1.7; }
.review-meta { margin-bottom: 10px; }
.review-meta span { gap: 4px; color: #08725c; font-weight: 600; font-size: 14px; }
.review-meta span.miss { color: #a7472b; }
.quiz-review { padding: 22px 0; }
.quiz-review + .quiz-review { border-top: 1px solid #e2ece8; }
.quiz-reason { background: #f6f8fa; padding: 14px; border-radius: 7px; font-size: 14px; line-height: 1.75; white-space: pre-wrap; margin: 12px 0 0; }
.quiz-reason b { display: block; color: #285956; margin-bottom: 4px; }
@media(max-width:540px) {
  .quiz-choice { padding: 11px; gap: 8px; }
  .quiz-choice small { grid-column: 2/-1; font-size: 12px; }
  .quiz-score { gap: 10px; }
  .quiz-toolbar .el-button { margin: 0; }
  .quiz h2 { font-size: 18px; }
}
</style>
