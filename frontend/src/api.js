export const API_BASE = import.meta.env.VITE_API_BASE || 'http://127.0.0.1:8000'

export function getAuthToken() {
  return localStorage.getItem('plantcare-token') || ''
}

export function setAuthToken(token) {
  const previous = localStorage.getItem('plantcare-token') || ''
  if (token) {
    if (previous && previous !== token) clearOfflineCache()
    localStorage.setItem('plantcare-token', token)
  } else {
    localStorage.removeItem('plantcare-token')
    clearOfflineCache()
  }
}

export function clearOfflineCache() {
  try {
    for (let index = localStorage.length - 1; index >= 0; index -= 1) {
      const key = localStorage.key(index)
      if (key?.startsWith('plantcare-offline-cache:')) localStorage.removeItem(key)
    }
  } catch { /* optional storage */ }
}

export function authHeaders(extra = {}) {
  const token = getAuthToken()
  return token ? { ...extra, Authorization: `Bearer ${token}` } : { ...extra }
}

export function localDateString(offsetDays = 0) {
  const now = new Date()
  now.setDate(now.getDate() + offsetDays)
  const pad = value => String(value).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export async function api(path, options = {}) {
  const headers = authHeaders(options.headers || {})
  const isGet = (options.method || 'GET').toUpperCase() === 'GET'
  try {
    const response = await fetch(`${API_BASE}${path}`, { ...options, headers })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(data.detail || 'Request failed')
    if (isGet && ['/plants', '/care-tasks', '/analytics'].some(key => path === key || path.startsWith(`${key}?`))) {
      try { localStorage.setItem(`plantcare-offline-cache:${path}`, JSON.stringify({ saved_at: new Date().toISOString(), data })) } catch { /* optional storage */ }
    }
    return data
  } catch (error) {
    if (isGet && ['/plants', '/care-tasks', '/analytics'].some(key => path === key || path.startsWith(`${key}?`))) {
      try {
        const cached = JSON.parse(localStorage.getItem(`plantcare-offline-cache:${path}`) || 'null')
        if (cached) return cached.data
      } catch { /* optional storage */ }
    }
    throw error
  }
}
