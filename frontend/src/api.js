const BASE = import.meta.env.VITE_API_URL || ''

async function req(path, opts = {}) {
  const r = await fetch(BASE + path, opts)
  if (!r.ok) {
    const t = await r.text()
    throw new Error(t || `Request failed: ${r.status}`)
  }
  return r.json()
}

export const api = {
  health: () => req('/health'),
  stats: () => req('/api/stats'),
  list: (params = {}) => {
    const q = new URLSearchParams(params).toString()
    return req('/api/documents' + (q ? '?' + q : ''))
  },
  get: (id) => req(`/api/documents/${id}`),
  status: (id) => req(`/api/documents/${id}/status`),
  upload: async (files) => {
    const fd = new FormData()
    for (const f of files) fd.append('files', f)
    const r = await fetch(BASE + '/api/documents/upload', { method: 'POST', body: fd })
    if (!r.ok) throw new Error(await r.text())
    return r.json()
  },
  search: (params = {}) => req('/api/search?' + new URLSearchParams(params).toString()),
  correct: (id, patch) => req(`/api/documents/${id}`, {
    method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(patch)
  }),
  reprocess: (id) => req(`/api/documents/${id}/reprocess`, { method: 'POST' }),
  remove: (id) => req(`/api/documents/${id}`, { method: 'DELETE' }),
}
