// Тонкая обёртка над fetch: общий базовый URL, текущий пользователь,
// опрос фоновых заданий CV-обработки.
const BASE = ''

export function currentUser() {
  return localStorage.getItem('signal-user') || 'operator'
}

export function setCurrentUser(login) {
  localStorage.setItem('signal-user', login)
}

async function request(path, options = {}) {
  const headers = { 'X-User-Login': currentUser(), ...(options.headers || {}) }
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    options = { ...options, body: JSON.stringify(options.body) }
  }
  const response = await fetch(BASE + path, { ...options, headers })
  if (!response.ok) {
    let message = `Ошибка ${response.status}`
    try {
      const data = await response.json()
      message = typeof data.detail === 'string' ? data.detail : message
    } catch { /* тело не JSON — оставим код ошибки */ }
    throw new Error(message)
  }
  return response.json()
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: 'POST', body }),
  patch: (path, body) => request(path, { method: 'PATCH', body }),
  put: (path, body) => request(path, { method: 'PUT', body }),
  upload: (path, formData) => request(path, { method: 'POST', body: formData }),
}

// Опрос фонового задания до завершения.
export async function pollJob(jobId, { onProgress, signal, interval = 1500, timeout = 20 * 60 * 1000 } = {}) {
  const started = Date.now()
  for (;;) {
    signal?.throwIfAborted()
    const job = await request(`/api/jobs/${jobId}`, { signal })
    if (onProgress) onProgress(job)
    if (job.state === 'done' || job.state === 'error') return job
    if (Date.now() - started > timeout) throw new Error('Превышено время ожидания обработки')
    await new Promise((resolve) => setTimeout(resolve, interval))
  }
}
