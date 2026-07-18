/**
 * api.ts — Fetch wrappers to FastAPI backend.
 */

const API_BASE = ''  // Vite proxy handles /audit and /chat

// ── Types ──────────────────────────────────────────────────

export interface Finding {
  status: string
  old_rule_id: string | null
  old_rule_text: string | null
  new_rule_id: string | null
  new_rule_text: string | null
  counterexample: Record<string, unknown> | null
  detail: string
  summary?: string | null
}

export interface Verification {
  ok: boolean
  checks: string[]
  errors: string[]
}

export interface Version {
  id: string
  uploaded_at: string
  filename: string
  label: string
  summary?: string | null
}

export interface VersionTimeline {
  company: string
  current: string
  versions: Version[]
}

export interface Comparison {
  company: string
  old_version: string
  new_version: string
  counts: Record<string, number>
  findings: Finding[]
}

export interface ChatFact {
  variable: string
  value: unknown
  confidence: number
}

export interface ChatResponse {
  session_id: string
  reply: string
  lane: 'verified' | 'standard' | 'handoff'
  trust_verified: boolean
  counterexample: Record<string, unknown> | null
  facts: Record<string, unknown>
  missing_variables: string[]
  policy_version?: string | null
}

export interface ChatHistory {
  session_id: string
  messages: Array<{
    role: string
    text: string
    lane: string | null
    trust_verified: boolean
    timestamp: number
  }>
}

export interface HealthStatus {
  status: string
  provider: string
  healthy: boolean
  detail?: string
}

// ── API Functions ──────────────────────────────────────────

export async function getVersions(company: string): Promise<VersionTimeline> {
  const res = await fetch(`${API_BASE}/audit/versions/${company}`)
  if (!res.ok) throw new Error(`Could not load policy history: ${res.statusText}`)
  return res.json()
}

export async function uploadPolicy(company: string, file: File, label: string): Promise<Version> {
  const body = new FormData()
  body.append('company', company)
  body.append('file', file)
  body.append('label', label)
  const res = await fetch(`${API_BASE}/audit/upload_version`, { method: 'POST', body })
  if (!res.ok) throw new Error((await res.json()).detail || 'Could not upload policy')
  return res.json()
}

export async function compareVersions(company: string, oldId: string, newId: string): Promise<Comparison> {
  const params = new URLSearchParams({ company, old_id: oldId, new_id: newId })
  const res = await fetch(`${API_BASE}/audit/compare?${params}`, { method: 'POST' })
  if (!res.ok) throw new Error((await res.json()).detail || 'Could not compare policies')
  return res.json()
}

export async function sendChatMessage(
  message: string,
  company: string,
  sessionId?: string,
): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat/message`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, company, session_id: sessionId }),
  })
  if (!res.ok) throw new Error(`Chat failed: ${res.statusText}`)
  return res.json()
}

export async function getChatHistory(sessionId: string): Promise<ChatHistory> {
  const res = await fetch(`${API_BASE}/chat/history/${sessionId}`)
  if (!res.ok) throw new Error(`History fetch failed: ${res.statusText}`)
  return res.json()
}

export async function healthCheck(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new Error(`Health check failed: ${res.statusText}`)
  return res.json()
}

export async function getPolicyContent(company: string, versionId: string): Promise<string> {
  const res = await fetch(`${API_BASE}/audit/policy/${company}/${versionId}`)
  if (!res.ok) throw new Error(`Could not load policy content: ${res.statusText}`)
  return res.text()
}

