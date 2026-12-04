const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

export function apiUrl(path) {
  const base = API_BASE.replace(/\/+$/, '')
  return `${base}${path}`
}

export function sessionFetch(path, token, options = {}) {
  return fetch(apiUrl(path), {
    ...options,
    credentials: 'omit',
    redirect: 'error',
    cache: 'no-store',
    headers: {
      ...options.headers,
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  })
}

export function taskAction(action, taskId, token, signal) {
  return sessionFetch(`/api/analyze/${action}`, token, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task_id: taskId }),
    signal,
  })
}
