export const mistakeTabs = [
  { id: 'book', label: '错题本' },
  { id: 'report', label: '周期报告' },
  { id: 'bank', label: '同类题库' },
]

export function reportPeriod(text) {
  if (/全部|所有|历次|历年/.test(text)) return { period: 'all', offset: 0 }
  const period = /月报|本月|当月|这(?:个)?月|上个?月|按月|每月/.test(text) ? 'month' : 'week'
  return { period, offset: /上个?(?:月|星期|周)/.test(text) ? -1 : 0 }
}

// Workbench shortcuts only open a filtered view. Generating or publishing needs an explicit action.
export function deskRequest(text, mode = 'auto') {
  const query = text.trim()
  const bank = /同类题|变式题|专项练习|错题练习|同类练习|错题出题|题库/.test(query)
  const report = /周报|月报|错题.{0,6}(报告|汇总|分析|总结|归纳)|(?:汇总|分析|总结|归纳).{0,12}错题/.test(query)
  if (mode === 'mistakes' || (mode === 'auto' && (bank || report || query.includes('错题')))) {
    return { tab: bank ? 'bank' : report ? 'report' : 'book', ...reportPeriod(query), query }
  }
  return null
}

export function topicForQuery(query, points) {
  const normalized = s => s.replace(/[\s《》“”]/g, '')
  const text = normalized(query)
  return [...points].sort((a, b) => b.label.length - a.label.length)
    .find(p => normalized(p.label) && text.includes(normalized(p.label)))?.id || ''
}

export function describeDraftError(questions) {
  if (!questions.length) return '请先生成或录入题目。'
  const seen = new Set()
  for (const [i, q] of questions.entries()) {
    const prefix = '第 ' + (i + 1) + ' 题'
    const prompt = q.prompt.trim()
    if (!prompt || !q.explanation.trim()) return prefix + '需要填写题干和解析。'
    if (seen.has(prompt)) return prefix + '与本批其他题目的题干重复。'
    seen.add(prompt)
    const opts = q.options.map(o => o.trim())
    if (opts.length !== 4 || opts.some(o => !o) || new Set(opts).size !== 4) return prefix + '需要四个不同的选项。'
    if (![0, 1, 2, 3].includes(q.answerIndex)) return prefix + '尚未选择正确答案。'
  }
  return ''
}

export function classPreference(accountId, selected) {
  const key = 'science-desk-selection:' + accountId
  try {
    if (selected) sessionStorage.setItem(key, JSON.stringify(selected))
    return JSON.parse(sessionStorage.getItem(key)) || {}
  } catch { return {} }
}
