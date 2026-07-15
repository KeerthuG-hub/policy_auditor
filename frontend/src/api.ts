/**
 * api.ts — Fetch wrappers to FastAPI backend.
 */

const API_BASE = ''  // Vite proxy handles /audit and /chat

// ── Types ──────────────────────────────────────────────────

export interface Finding {
  id: string
  title: string
  description: string
  severity: 'critical' | 'high' | 'medium' | 'low' | 'info'
  counterexample: Record<string, unknown>
  recommendation: string
}

export interface AuditSummary {
  id: string
  company: string
  timestamp: string
  policy_rules_count: number
  bot_rules_count: number
  rule_pairs_count: number
  findings_count: number
  findings: Finding[]
}

export interface AuditReport {
  id: string
  company: string
  markdown: string
  html: string
}

export interface ChatFact {
  variable: string
  value: unknown
  confidence: number
}

export interface ChatResponse {
  session_id: string
  role: string
  content: string
  lane: 'verified' | 'standard' | 'handoff'
  facts: ChatFact[]
  is_complete: boolean
  missing_variables: string[]
}

export interface ChatHistory {
  session_id: string
  messages: Array<{
    id: string
    role: string
    content: string
    timestamp: string
    lane: string | null
  }>
}

// ── API Functions ──────────────────────────────────────────

export async function runAudit(company: string): Promise<AuditSummary> {
  const res = await fetch(`${API_BASE}/audit/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ company }),
  })
  if (!res.ok) throw new Error(`Audit failed: ${res.statusText}`)
  return res.json()
}

export async function getAuditReport(auditId: string): Promise<AuditReport> {
  const res = await fetch(`${API_BASE}/audit/report/${auditId}`)
  if (!res.ok) throw new Error(`Report fetch failed: ${res.statusText}`)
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

export async function healthCheck(): Promise<{ status: string; provider: string; healthy: boolean }> {
  const res = await fetch(`${API_BASE}/health`)
  if (!res.ok) throw new Error(`Health check failed: ${res.statusText}`)
  return res.json()
}
