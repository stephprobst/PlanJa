// Use a per-tab credential. Cookies on 127.0.0.1 would also go to unrelated ports.
const key = 'planja:session'
let token = ''
let expire: () => void

export function startSession(onExpired: () => void) {
  expire = onExpired
  // Pasting a new launch link into the same tab can change only the fragment.
  window.addEventListener('hashchange', () => {
    if (location.hash.startsWith('#session=')) location.reload()
  })
  const link = new URLSearchParams(location.hash.slice(1)).get('session')
  if (link !== null) history.replaceState(null, '', location.pathname)
  try {
    token = link ?? sessionStorage.getItem(key) ?? ''
    if (!/^[A-Za-z0-9_-]{43}$/.test(token)) return false
    if (link) sessionStorage.setItem(key, token)
  } catch {
    // When storage is blocked a valid link still works until the next reload.
    if (!token) return false
  }
  return true
}

export async function api(path: string, options: RequestInit = {}) {
  if (!token) throw new Error('Open the current private link.')
  const headers = new Headers(options.headers)
  headers.set('Authorization', 'Bearer ' + token)
  const response = await fetch('/api/' + path, {
    ...options, headers, mode: 'same-origin', redirect: 'error', credentials: 'omit',
  })
  if (response.status === 401 && token) {
    token = ''
    try {
      sessionStorage.removeItem(key)
    } catch { /* Storage is disabled. */ }
    expire()
    throw new Error('This session has ended.')
  }
  return response
}
