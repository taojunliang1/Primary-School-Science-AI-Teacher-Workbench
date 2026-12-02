import axios from 'axios'

export const diagnosisStatuses = [
  { value: 'meets', label: '证据支持达成', type: 'success' },
  { value: 'developing', label: '仍需支持', type: 'warning' },
  { value: 'insufficient', label: '证据不足', type: 'info' },
]

export function diagnosisDraft(record) {
  return JSON.parse(JSON.stringify({
    revision: record.revision, rubricRevision: record.rubricRevision, basis: record.basis,
    studentAlias: record.studentAlias, transcripts: record.transcripts, results: record.results,
    summary: record.summary, nextSteps: record.nextSteps,
  }))
}

export function evidenceProblem(draft) {
  if (!draft?.results?.length) return '尚无可核对的评价条目。'
  if (!draft.studentAlias?.trim() || !draft.summary?.trim() || !draft.nextSteps?.length || draft.nextSteps.some(item => !item.trim())) return '请补全记录代号、综合反馈与下一步行动。'
  for (const row of draft.results) {
    if (!row.suggestion?.trim()) return '请为每项评价补充教师追问或支持建议。'
    const transcript = draft.transcripts?.find(item => item.imageIndex === row.imageIndex)
    if (row.status !== 'insufficient' && transcript?.legibility === 'unreadable') return '无法可靠识读的图片不能作为达成依据，请标记为“证据不足”。'
    if (row.status !== 'insufficient' && (!row.location?.trim() || row.evidenceQuote?.includes('[无法辨认]'))) return '请补充清楚可见的证据位置；无法辨认的内容只能标记为“证据不足”。'
    if (row.status !== 'insufficient' && (!row.evidenceQuote?.trim() || !transcript || !transcript.text.includes(row.evidenceQuote))) {
      return '达成或仍需支持的判断需要引用对应图片转录中的连续原文；无法核对时请选择“证据不足”。'
    }
    if (row.evidenceQuote?.trim() && (!transcript || !transcript.text.includes(row.evidenceQuote))) {
      return '证据引用需要与选中图片的转录原文一致，请逐字核对。'
    }
  }
  return ''
}

export async function diagnosisRequest({ token, lessonId, method = 'get', path = '', data, signal, responseType, params }) {
  if (!token) throw new Error('请先登录教师账号。')
  const response = await axios.request({
    url: `/api/v1/prep/lessons/${encodeURIComponent(lessonId)}/diagnoses${path}`,
    method, data, signal, responseType, params, timeout: method === 'post' && !path ? 180000 : 60000,
    headers: { Authorization: 'Bearer ' + token },
  })
  return response.data
}

export async function diagnosisError(error) {
  let detail = error.response?.data?.detail
  if (error.response?.data instanceof Blob) {
    try { detail = JSON.parse(await error.response.data.text()).detail } catch { /* Non-JSON network response. */ }
  }
  return typeof detail === 'string' ? detail : error.code === 'ECONNABORTED'
    ? '诊断等待超时。请先刷新历史记录，确认服务器是否已保存结果后再重试。'
    : error.message === 'Network Error' ? '无法连接工作台服务，请检查服务和网络后重试。'
    : error.message || '操作未完成，请核对内容后重试。'
}
