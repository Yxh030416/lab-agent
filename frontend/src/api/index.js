/**
 * 统一请求封装
 * - 自动带 Token
 * - 统一错误提示
 * - 401 自动跳登录
 */
import { ElMessage } from 'element-plus'

const BASE = '/api'

export function getToken() {
  return localStorage.getItem('token') || ''
}

export function setAuth(token, user) {
  localStorage.setItem('token', token)
  localStorage.setItem('user', JSON.stringify(user || {}))
}

export function getUser() {
  try {
    return JSON.parse(localStorage.getItem('user') || '{}')
  } catch {
    return {}
  }
}

export function clearAuth() {
  localStorage.removeItem('token')
  localStorage.removeItem('user')
}

export async function request(path, options = {}) {
  const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(BASE + path, { ...options, headers })

  if (res.status === 401) {
    clearAuth()
    ElMessage.error('登录已失效，请重新登录')
    location.href = '/login'
    throw new Error('unauthorized')
  }

  const data = await res.json()
  if (data.code !== 200) {
    ElMessage.error(data.message || '请求失败')
    throw new Error(data.message || 'request failed')
  }
  return data.data
}

export const api = {
  login: (username, password) =>
    request('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),

  labs: (keyword = '') => request(`/lab/list?keyword=${encodeURIComponent(keyword)}`),
  devices: (labId) => request(`/lab/${labId}/devices`),

  slots: (day, labId) => request(`/booking/slots?day=${day}${labId ? `&lab_id=${labId}` : ''}`),
  createBooking: (payload) => request('/booking/create', { method: 'POST', body: JSON.stringify(payload) }),
  myBookings: () => request('/booking/my'),
  cancelBooking: (id) => request(`/booking/${id}/cancel`, { method: 'POST' }),

  pendingList: () => request('/booking/pending'),
  review: (id, action, reason = '') =>
    request(`/booking/${id}/review?action=${action}`, {
      method: 'POST',
      body: JSON.stringify({ reason })
    }),

  /**
   * AI 流式对话
   * 用 fetch + ReadableStream 手动解析 SSE
   * （EventSource 不支持带 JWT 的 POST 请求）
   */
  async chatStream({ message, history, confirmed }, onEvent) {
    const res = await fetch(BASE + '/ai/chat', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${getToken()}`
      },
      body: JSON.stringify({ message, history, confirmed })
    })

    if (!res.body) throw new Error('浏览器不支持流式响应')

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      // SSE 事件以空行分隔
      const parts = buffer.split('\n\n')
      buffer = parts.pop() || ''

      for (const part of parts) {
        const lines = part.split('\n')
        let event = 'message'
        let dataStr = ''
        for (const line of lines) {
          if (line.startsWith('event:')) event = line.slice(6).trim()
          else if (line.startsWith('data:')) dataStr += line.slice(5).trim()
        }
        if (!dataStr) continue
        let payload = {}
        try {
          payload = JSON.parse(dataStr)
        } catch {
          payload = { raw: dataStr }
        }
        onEvent(event, payload)
      }
    }
  }
}
