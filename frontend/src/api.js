const BASE = '/api'
export const getToken = () => localStorage.getItem('mf_token')
export const setSession = (t, u) => { localStorage.setItem('mf_token', t); localStorage.setItem('mf_user', JSON.stringify(u)) }
export const clearSession = () => { localStorage.removeItem('mf_token'); localStorage.removeItem('mf_user') }
export const getUser = () => { try { return JSON.parse(localStorage.getItem('mf_user')) } catch { return null } }

async function req(path, { method = 'GET', body, form, blob } = {}) {
  const headers = {}
  if (getToken()) headers.Authorization = 'Bearer ' + getToken()
  if (body) headers['Content-Type'] = 'application/json'
  const res = await fetch(BASE + path, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) })
  if (res.status === 401 && path !== '/auth/login') { clearSession(); window.location.href = '/login'; return }
  if (!res.ok) {
    let msg = res.statusText
    try { const j = await res.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch {}
    throw new Error(msg)
  }
  if (blob) return { blob: await res.blob(), sha: res.headers.get('X-Report-SHA256') }
  return res.status === 204 ? null : res.json()
}

const qs = (o) => { const p = new URLSearchParams(); Object.entries(o || {}).forEach(([k, v]) => (v !== '' && v != null) && p.set(k, v)); const s = p.toString(); return s ? '?' + s : '' }

export const api = {
  login: (email, password) => req('/auth/login', { method: 'POST', body: { email, password } }),
  dashboard: () => req('/dashboard'),
  cases: () => req('/cases'),
  createCase: (b) => req('/cases', { method: 'POST', body: b }),
  getCase: (id) => req(`/cases/${id}`),
  patchCase: (id, b) => req(`/cases/${id}`, { method: 'PATCH', body: b }),
  stats: (id) => req(`/cases/${id}/stats`),
  relationships: (id) => req(`/cases/${id}/relationships`),
  evidence: (id) => req(`/cases/${id}/evidence`),
  upload: (id, form) => req(`/cases/${id}/evidence`, { method: 'POST', form }),
  verify: (eid) => req(`/evidence/${eid}/verify`, { method: 'POST' }),
  process: (eid) => req(`/evidence/${eid}/process`, { method: 'POST' }),
  custody: (eid) => req(`/evidence/${eid}/custody`),
  artifacts: (id, p) => req(`/cases/${id}/artifacts${qs(p)}`),
  artifact: (id, aid) => req(`/cases/${id}/artifacts/${aid}`),
  timeline: (id, p) => req(`/cases/${id}/timeline${qs(p)}`),
  findings: (id) => req(`/cases/${id}/findings`),
  addFinding: (id, b) => req(`/cases/${id}/findings`, { method: 'POST', body: b }),
  delFinding: (id, fid) => req(`/cases/${id}/findings/${fid}`, { method: 'DELETE' }),
  report: (id, fmt) => req(`/cases/${id}/report?format=${fmt}`, { blob: true }),
  users: () => req('/admin/users'),
  createUser: (b) => req('/admin/users', { method: 'POST', body: b }),
  patchUser: (id, b) => req(`/admin/users/${id}`, { method: 'PATCH', body: b }),
  audit: (action) => req(`/admin/audit${qs({ action })}`),
  auditVerify: () => req('/admin/audit/verify'),
}
