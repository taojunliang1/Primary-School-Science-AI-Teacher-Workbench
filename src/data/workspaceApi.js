import axios from 'axios'
import { onBeforeUnmount, ref } from 'vue'
import { ElMessageBox } from 'element-plus'

export const teacherSessionKey = 'science-workbench-session-v1'
export const familySessionKey = 'science-workbench-family-session-v1'
export const familyRole = role => role === 'parent' || role === 'student'
export function persistRoleSession(role, token, storage=globalThis.sessionStorage) {
  if(role!=='teacher'&&!familyRole(role))throw new Error('账号角色不受支持。')
  const teacher=role==='teacher'
  storage.removeItem(teacher?familySessionKey:teacherSessionKey)
  storage.setItem(teacher?teacherSessionKey:familySessionKey,token)
}
export const familyRoute = hash => ['family', 'join'].includes(hash.replace(/^#/, '').split('?')[0])
export const showTime = value => value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '未设置'
export const sizeLabel = value => value >= 1048576 ? (value / 1048576).toFixed(1) + ' MB' : Math.ceil(value / 1024) + ' KB'

export async function workspaceError(error) {
  let body = error.response?.data
  if (body instanceof Blob) { try { body = JSON.parse(await body.text()) } catch { body = null } }
  if (typeof body?.detail === 'string') return body.detail
  if (Array.isArray(body?.detail)) return body.detail.map(item => `${item.loc?.slice(1).join('.') || '输入'}：${item.msg}`).join('；')
  if (error.response?.status === 401) return '登录已失效，请退出后重新登录。'
  if (error.response?.status === 403) return '当前账号没有此操作权限。'
  if (error.response?.status === 409) return '内容已更新，请重新载入最新版本后操作。'
  if (error.code === 'ECONNABORTED') return '等待超时，请先刷新记录确认结果，再决定是否重试。'
  return error.message === 'Network Error' ? '无法连接服务，请检查网络后重试。' : error.message || '操作未完成，请重试。'
}
export function useWorkspaceIO(getToken) {
  const busy = ref(''), error = ref(''), notice = ref('')
  const controllers = new Set(); let disposed = false
  async function request(method, path, data, options = {}) {
    const controller = new AbortController(); controllers.add(controller)
    const token = getToken?.()
    try {
      const result = await axios.request({method, url: '/api/v1' + path, data, timeout: 180000, signal: controller.signal,
        headers: token ? {Authorization: 'Bearer ' + token} : {}, ...options})
      if (disposed || token !== getToken?.()) throw new axios.CanceledError()
      return result.data
    } finally { controllers.delete(controller) }
  }
  async function run(label, action) {
    if (busy.value) return false
    busy.value = label; error.value = ''; notice.value = ''
    try { await action(); return true }
    catch (cause) { if (!axios.isCancel(cause) && !disposed) error.value = await workspaceError(cause); return false }
    finally { busy.value = '' }
  }
  onBeforeUnmount(() => { disposed = true; controllers.forEach(item => item.abort()) })
  return { busy, error, notice, request, run }
}
export function fileBase64(file) {
  return new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(',')[1]); reader.onerror = () => reject(new Error('读取文件失败，请重新选择。')); reader.readAsDataURL(file) })
}
export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob), link = document.createElement('a')
  link.href = url; link.download = filename.replace(/[\\/:*?"<>|]/g, '_'); link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
export function useDraftGuard(dirty) {
  const beforeUnload = event => { if (dirty()) { event.preventDefault(); event.returnValue = '' } }
  window.addEventListener('beforeunload', beforeUnload)
  onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))
  return async () => {
    if (!dirty()) return true
    try { await ElMessageBox.confirm('有尚未提交的编辑或正在处理的操作。离开会丢失未提交内容；已保存的记录仍会保留。', '离开当前页面', {confirmButtonText:'离开',cancelButtonText:'继续编辑',type:'warning'}); return true } catch { return false }
  }
}
