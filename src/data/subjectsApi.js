import axios from 'axios'

export const defaultSubjectId = 'primary-science'

export async function fetchSubjects(token, signal) {
  const { data } = await axios.get('/api/v1/subjects', {
    headers: token ? { Authorization: 'Bearer ' + token } : {}, signal, timeout: 15000,
  })
  if (!Array.isArray(data) || !data.length) throw new Error('学科配置暂不可用，请重试。')
  return data
}

export function subjectName(subjects, id) {
  return subjects.find(subject => subject.id === id)?.name || (id === defaultSubjectId ? '小学科学' : id)
}
