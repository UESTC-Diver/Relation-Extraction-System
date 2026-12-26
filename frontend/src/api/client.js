import axios from 'axios'

const http = axios.create({
  baseURL: '/api',
  timeout: 120000,
})

http.interceptors.response.use(
  (res) => res.data,
  (err) => {
    // 主动取消不算失败，原样透传，交给调用方按 AbortController 状态判断
    if (err?.code === 'ERR_CANCELED' || err?.name === 'CanceledError') {
      return Promise.reject(err)
    }
    const detail = err?.response?.data?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg).join('；')
          : err.message || '请求失败'
    return Promise.reject(new Error(message))
  },
)

export const health = () => http.get('/health')

// options.signal 来自调用方的 AbortController：改了文本又重抽、或清空结果时，
// 在途请求要能取消，不能让旧响应回来覆盖新结果。
export const extractText = (text, title = '', save = true, options = {}) =>
  http.post(
    '/extract',
    {
      text, title, save,
      language: options.language || 'auto',
      ...(options.useLlm === undefined ? {} : { use_llm: !!options.useLlm }),
    },
    { signal: options.signal },
  )

export const extractFile = (file, save = true, options = {}) => {
  const form = new FormData()
  form.append('file', file)
  return http.post(
    `/extract/file?save=${save}&language=${encodeURIComponent(options.language || 'auto')}`
      + (options.useLlm === undefined ? '' : `&use_llm=${options.useLlm ? 'true' : 'false'}`),
    form,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      signal: options.signal,
    },
  )
}

export const traceText = (text, options = {}) =>
  http.post(
    '/trace',
    { text, use_user_config: options.useUserConfig !== false },
    { signal: options.signal },
  )

export const getUserConfig = () => http.get('/user-config')
export const saveUserConfig = (config) => http.put('/user-config', config)
export const getDomainPacks = () => http.get('/domain-packs')

export const getSamples = () => http.get('/samples')

export const getSchema = () => http.get('/schema')

export const getStats = () => http.get('/stats')

export const getRecords = (params = {}) => http.get('/records', { params })

export const getRecord = (id) => http.get(`/records/${id}`)

export const saveSnapshot = (result, title = '', source = 'text') =>
  http.post('/records', { result, title, source })

export const saveRelations = (id, relations) =>
  http.put(`/records/${id}/relations`, { relations })

export const deleteRecord = (id) => http.delete(`/records/${id}`)

export const clearRecords = () => http.delete('/records')

/* ---------- 人工校正 ---------- */
export const saveEntities = (id, entities, corrections = []) =>
  http.put(`/records/${id}/entities`, { entities, corrections })

export default http
