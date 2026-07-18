import React, { useEffect, useRef, useState, useCallback } from 'react'
import { compareVersions, getVersions, uploadPolicy, getPolicyContent, type Comparison, type VersionTimeline } from '../api'
import { CounterexampleTable } from '../components/CounterexampleTable'

function renderFormattedText(text: string) {
  if (!text) return null
  const parts = text.split(/(\*\*.*?\*\*|`.*?`)/g)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={index} style={{ fontFamily: 'var(--font-mono)', padding: '0.1rem 0.3rem', background: 'var(--bg-elevated)', borderRadius: 'var(--radius-xs)', fontSize: '0.9em' }}>{part.slice(1, -1)}</code>
    }
    return part
  })
}

// ── Persistence helpers ──────────────────────────────────────
const HISTORY_KEY = (company: string) => `policy-audit-history-${company}`

function loadHistory(company: string): Comparison[] {
  try {
    const raw = localStorage.getItem(HISTORY_KEY(company))
    return raw ? JSON.parse(raw) : []
  } catch { return [] }
}

function saveHistory(company: string, history: Comparison[]) {
  try { localStorage.setItem(HISTORY_KEY(company), JSON.stringify(history)) } catch { }
}

// ── Text export ──────────────────────────────────────────────
function comparisonToText(c: Comparison): string {
  const lines: string[] = []
  lines.push(`Policy Diff Report`)
  lines.push(`==================`)
  lines.push(`Organization : ${c.company}`)
  lines.push(`Comparing    : ${c.old_version} → ${c.new_version}`)
  lines.push(`Generated    : ${new Date().toLocaleString()}`)
  lines.push('')
  const cnt = c.counts
  lines.push(`Summary`)
  lines.push(`-------`)
  lines.push(`  Drifted   : ${cnt['Drifted'] || 0}`)
  lines.push(`  Consistent: ${cnt['Consistent'] || 0}`)
  lines.push(`  New Rules : ${cnt['NewRule'] || 0}`)
  lines.push(`  Removed   : ${cnt['RemovedRule'] || 0}`)
  lines.push('')
  c.findings.forEach((f, i) => {
    lines.push(`Finding ${i + 1} — ${f.status}`)
    lines.push(`${'─'.repeat(40)}`)
    if (f.new_rule_id || f.old_rule_id) lines.push(`Rule ID : ${f.new_rule_id || f.old_rule_id}`)
    if (f.summary) lines.push(`Summary : ${f.summary}`)
    if (f.old_rule_text) { lines.push(`\nEarlier policy:`); lines.push(f.old_rule_text) }
    if (f.new_rule_text) { lines.push(`\nCurrent policy:`); lines.push(f.new_rule_text) }
    if (f.detail) { lines.push(`\nDetail  : ${f.detail}`) }
    lines.push('')
  })
  return lines.join('\n')
}

function downloadText(text: string, filename: string) {
  const blob = new Blob([text], { type: 'text/plain' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  URL.revokeObjectURL(url)
}

const COMPANIES = [
  { value: 'meridian_goods', label: 'Meridian Goods', icon: '🛒' },
  { value: 'northwind_travel', label: 'Northwind Travel', icon: '✈️' },
]

function formatDate(iso: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  }).format(new Date(iso))
}

function DriftStats({ comparison }: { comparison: Comparison }) {
  const counts = comparison.counts
  const stats = [
    { key: 'Drifted', label: 'Drifted', cls: 'drifted', value: counts['Drifted'] || 0 },
    { key: 'Consistent', label: 'Consistent', cls: 'consistent', value: counts['Consistent'] || 0 },
    { key: 'NewRule', label: 'New Rule', cls: 'new-rule', value: counts['NewRule'] || 0 },
    { key: 'RemovedRule', label: 'Removed', cls: 'removed', value: counts['RemovedRule'] || 0 },
  ]
  return (
    <div className="drift-stats">
      {stats.map(s => (
        <div key={s.key} className={`drift-stat ${s.cls}`}>
          <span className="drift-stat-value">{s.value}</span>
          <span className="drift-stat-label">{s.label}</span>
        </div>
      ))}
    </div>
  )
}

function ComparisonSection({ comparison, onClose }: { comparison: Comparison; onClose?: () => void }) {
  const counts = comparison.counts

  const countPills = [
    { key: 'Drifted', cls: 'drifted', label: `${counts['Drifted'] || 0} Drifted` },
    { key: 'Consistent', cls: 'consistent', label: `${counts['Consistent'] || 0} Consistent` },
    { key: 'NewRule', cls: 'newrule', label: `${counts['NewRule'] || 0} New` },
    { key: 'RemovedRule', cls: 'removed', label: `${counts['RemovedRule'] || 0} Removed` },
  ].filter(p => {
    const rawKey = p.key === 'NewRule' ? 'NewRule' : p.key === 'RemovedRule' ? 'RemovedRule' : p.key
    return (counts[rawKey] || 0) > 0
  })

  const handleDownload = () => {
    const text = comparisonToText(comparison)
    const filename = `policy-diff-${comparison.company}-${comparison.old_version}-to-${comparison.new_version}.txt`
    downloadText(text, filename)
  }

  return (
    <div className="comparison-section">
      <DriftStats comparison={comparison} />

      <div className="comparison-header-row">
        <div>
          <div className="comparison-title">
            Comparing <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--indigo-light)' }}>{comparison.old_version}</span>
            {' → '}
            <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--green-light)' }}>{comparison.new_version}</span>
          </div>
          <div className="comparison-subtitle">Rule-by-rule drift analysis · {comparison.findings.length} findings</div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
          <div className="comparison-counts">
            {countPills.map(p => (
              <span key={p.key} className={`count-pill ${p.cls}`}>{p.label}</span>
            ))}
          </div>
          <button
            className="btn btn-ghost diff-export-btn"
            onClick={handleDownload}
            title="Download diff as plain text"
          >
            ↓ Export .txt
          </button>
          {onClose && (
            <button className="btn btn-ghost" onClick={onClose} style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}>✕ Close</button>
          )}
        </div>
      </div>

      <div className="comparison-grid">
        {comparison.findings.map((finding, i) => (
          <article key={i} className={`comparison-card ${finding.status}`}>
            <div className="comparison-card-status">
              {finding.status === 'Drifted' ? '⚠ Policy Drift' :
                finding.status === 'RemovedRule' ? '✕ Rule Removed' :
                  finding.status === 'NewRule' ? '+ New Rule' : '✓ Consistent'}
            </div>
            <h4>{finding.new_rule_id || finding.old_rule_id || 'Policy Change'}</h4>
            {finding.summary && <p className="change-summary">{renderFormattedText(finding.summary)}</p>}
            {(finding.old_rule_text || finding.new_rule_text) && (
              <div className="rule-columns">
                {finding.old_rule_text && (
                  <div className="rule-col">
                    <div className="rule-col-label old">Earlier Policy</div>
                    <p>{renderFormattedText(finding.old_rule_text)}</p>
                  </div>
                )}
                {finding.new_rule_text && (
                  <div className="rule-col">
                    <div className="rule-col-label new">Current Policy</div>
                    <p>{renderFormattedText(finding.new_rule_text)}</p>
                  </div>
                )}
              </div>
            )}
            {finding.detail && <p className="finding-detail">{renderFormattedText(finding.detail)}</p>}
            {finding.counterexample && Object.keys(finding.counterexample).length > 0 && (
              <CounterexampleTable data={finding.counterexample} />
            )}
          </article>
        ))}
      </div>
    </div>
  )
}

export function AuditDashboard() {
  const [company, setCompany] = useState('meridian_goods')
  const [timeline, setTimeline] = useState<VersionTimeline | null>(null)
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [comparisonHistory, setComparisonHistory] = useState<Comparison[]>(() => loadHistory('meridian_goods'))
  const [expandedHistoryId, setExpandedHistoryId] = useState<string | null>(null)
  const [label, setLabel] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [loading, setLoading] = useState(false)
  const [comparing, setComparing] = useState<string | null>(null)
  const [autoComparing, setAutoComparing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const comparisonRef = useRef<HTMLDivElement>(null)

  // Timeline collapse state & preview states
  const [timelineExpanded, setTimelineExpanded] = useState(true)
  const [previewVersion, setPreviewVersion] = useState<string | null>(null)
  const [previewText, setPreviewText] = useState<string | null>(null)
  const [loadingPreview, setLoadingPreview] = useState(false)

  const handleSelectPreview = async (versionId: string) => {
    if (previewVersion === versionId) {
      setPreviewVersion(null)
      setPreviewText(null)
      return
    }
    setPreviewVersion(versionId)
    setLoadingPreview(true)
    setPreviewText(null)
    try {
      const content = await getPolicyContent(company, versionId)
      setPreviewText(content)
    } catch (err: any) {
      setError(`Could not load policy content: ${err.message}`)
    } finally {
      setLoadingPreview(false)
    }
  }

  const refresh = useCallback(async (selected = company) => {
    try {
      const data = await getVersions(selected)
      setTimeline(data)
      return data
    } catch (err: any) {
      setError(err.message)
      return null
    }
  }, [company])

  useEffect(() => {
    setComparison(null)
    setError(null)
    setExpandedHistoryId(null)
    setPreviewVersion(null)
    setPreviewText(null)
    const hist = loadHistory(company)
    setComparisonHistory(hist)
    refresh(company)
  }, [company])

  useEffect(() => {
    if (comparison && comparisonRef.current) {
      comparisonRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [comparison])

  const persistComparison = useCallback((result: Comparison, comp: string) => {
    setComparison(result)
    setComparisonHistory(prev => {
      const key = `${result.old_version}->${result.new_version}`
      const filtered = prev.filter(c => `${c.old_version}->${c.new_version}` !== key)
      const next = [result, ...filtered]
      saveHistory(comp, next)
      return next
    })
  }, [])

  const upload = async () => {
    if (!file) return
    setLoading(true)
    setError(null)
    try {
      await uploadPolicy(company, file, label)
      setFile(null)
      setLabel('')
      if (inputRef.current) inputRef.current.value = ''

      const freshTimeline = await refresh(company)
      setComparison(null)

      if (freshTimeline && freshTimeline.versions.length >= 2) {
        const vers = freshTimeline.versions
        const prevId = vers[vers.length - 2].id
        const newId = vers[vers.length - 1].id
        setAutoComparing(true)
        try {
          const result = await compareVersions(company, prevId, newId)
          persistComparison(result, company)
        } catch (err: any) {
          setError(`Upload succeeded, but auto-compare failed: ${err.message}`)
        } finally {
          setAutoComparing(false)
        }
      }
    } catch (err: any) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const compare = async (oldId: string, newId: string) => {
    setComparing(newId)
    setError(null)
    try {
      const result = await compareVersions(company, oldId, newId)
      persistComparison(result, company)
    } catch (err: any) {
      setError(err.message)
    } finally {
      setComparing(null)
    }
  }

  const clearHistory = () => {
    setComparisonHistory([])
    saveHistory(company, [])
  }

  const companyConfig = COMPANIES.find(c => c.value === company)
  const versions = timeline ? [...timeline.versions].reverse() : []
  const isAnyBusy = loading || autoComparing || !!comparing

  const showTimeline = true

  return (
    <div className="policy-workspace">
      {/* Header row: title + org selector */}
      <div className="audit-header-row">
        <div className="page-header" style={{ marginBottom: 0 }}>
          <h2>Policy Audit</h2>
          <p>Upload a policy version — drift is detected and saved automatically.</p>
        </div>
        <div className="toolbar-label">
          <span>Organization</span>
          <select
            className="select"
            value={company}
            onChange={e => { setCompany(e.target.value); setComparison(null); setError(null) }}
          >
            {COMPANIES.map(c => (
              <option key={c.value} value={c.value}>{c.icon} {c.label}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Styled upload inputs (no drag & drop) */}
      <div className="card" style={{ padding: '1.25rem 1.5rem', marginBottom: '1.5rem' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.75rem' }}>
          <h4 style={{ fontFamily: 'var(--font-heading)', fontSize: '0.95rem', fontWeight: 600, color: 'var(--text-primary)', margin: 0 }}>
            Upload New Policy Version
          </h4>
          <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', flex: 1, minWidth: '240px' }}>
              <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Select Policy File</span>
              <input
                ref={inputRef}
                type="file"
                accept=".md,.txt,text/markdown,text/plain"
                onChange={e => setFile(e.target.files?.[0] || null)}
                disabled={isAnyBusy}
                style={{
                  background: 'var(--bg-elevated)',
                  border: '1px solid var(--border-medium)',
                  borderRadius: 'var(--radius-xs)',
                  padding: '0.45rem 0.75rem',
                  fontSize: '0.8rem',
                  color: 'var(--text-secondary)',
                  cursor: 'pointer',
                  width: '100%'
                }}
              />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.35rem', flex: 1, minWidth: '200px' }}>
              <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)', textTransform: 'uppercase', fontWeight: 600 }}>Version Label (Optional)</span>
              <input
                className="input"
                value={label}
                onChange={e => setLabel(e.target.value)}
                placeholder="e.g. June Revision, Return Update"
                disabled={isAnyBusy}
                style={{ padding: '0.5rem 0.75rem', fontSize: '0.8rem', width: '100%' }}
              />
            </div>
            <button
              className="btn btn-primary"
              disabled={!file || isAnyBusy}
              onClick={upload}
              style={{ alignSelf: 'flex-end', height: '36px', padding: '0 1.25rem' }}
            >
              {loading
                ? <><span className="spinner" style={{ width: 14, height: 14, borderWidth: 1.5 }} /> Uploading…</>
                : autoComparing
                  ? <><span className="spinner" style={{ width: 14, height: 14, borderWidth: 1.5 }} /> Analysing diff…</>
                  : '↑ Upload & Compare'}
            </button>
          </div>
        </div>
      </div>

      {autoComparing && (
        <div className="notice-info">
          <span className="spinner" style={{ width: 13, height: 13, borderWidth: 1.5 }} />
          Running drift analysis on the newly uploaded version…
        </div>
      )}

      {error && <div className="notice-error">⚠ {error}</div>}

      {/* Version Timeline Card (only displayed for meridian_goods, retract-toggleable) */}
      {showTimeline && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <div
            className="card-header"
            onClick={() => setTimelineExpanded(!timelineExpanded)}
            style={{ cursor: 'pointer', userSelect: 'none', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span className="history-arrow" style={{ transition: 'transform 0.2s', display: 'inline-block', transform: timelineExpanded ? 'rotate(90deg)' : 'rotate(0deg)' }}>▶</span>
              <span className="card-title">{companyConfig?.icon} Version Timeline</span>
            </div>
            {timeline && (
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                {timeline.versions.length} version{timeline.versions.length !== 1 ? 's' : ''} · Current: <code style={{ fontFamily: 'var(--font-mono)', color: 'var(--indigo-light)' }}>{timeline.current}</code>
              </span>
            )}
          </div>

          {timelineExpanded && (
            <div style={{ padding: '1rem 1.5rem' }}>
              {!timeline ? (
                <p className="empty-copy">Loading policy history…</p>
              ) : versions.length === 0 ? (
                <p className="empty-copy">No versions uploaded yet. Upload a policy document above.</p>
              ) : (
                <div className="version-timeline">
                  {versions.map((version, idx) => {
                    const originalIdx = timeline.versions.indexOf(timeline.versions.find(v => v.id === version.id)!)
                    const previousVersion = originalIdx > 0 ? timeline.versions[originalIdx - 1] : null
                    const isCurrent = version.id === timeline.current
                    const isComparing = comparing === version.id
                    const isPreviewing = previewVersion === version.id

                    return (
                      <div className="version-row" key={version.id}>
                        <div className="version-node">
                          <div className={`timeline-dot ${isCurrent ? 'current' : ''}`} />
                          {idx < versions.length - 1 && (
                            <div style={{ width: 2, flex: 1, background: 'var(--border-subtle)', marginTop: 4 }} />
                          )}
                        </div>

                        <div className="version-content">
                          <div className="version-meta">
                            <span className="version-id">{version.id}</span>
                            <span className="version-date">{formatDate(version.uploaded_at)}</span>
                            {isCurrent && <span className="version-current-badge">Current</span>}
                          </div>
                          <div className="version-label">{version.label || version.filename}</div>
                          {version.summary && <div className="version-summary">{version.summary}</div>}
                        </div>

                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                          <button
                            className={`btn ${isPreviewing ? 'btn-primary' : 'btn-ghost'}`}
                            onClick={() => handleSelectPreview(version.id)}
                            style={{ fontSize: '0.8rem', padding: '0.45rem 0.9rem', whiteSpace: 'nowrap' }}
                          >
                            {isPreviewing ? '✕ Close Preview' : '👁️ View Policy'}
                          </button>

                          {previousVersion && (
                            <button
                              className="btn btn-ghost"
                              disabled={isAnyBusy}
                              onClick={() => compare(previousVersion.id, version.id)}
                              style={{ fontSize: '0.8rem', padding: '0.45rem 0.9rem', whiteSpace: 'nowrap' }}
                            >
                              {isComparing
                                ? <><span className="spinner" style={{ width: 13, height: 13, borderWidth: 1.5 }} /> Analysing…</>
                                : `Compare ${previousVersion.id} → ${version.id}`}
                            </button>
                          )}
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Interactive Policy Document Preview Section */}
      {previewVersion && (
        <div className="card" style={{ marginBottom: '1.5rem', animation: 'fadeSlideDown 0.25s ease-out' }}>
          <div className="card-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <span className="card-title">📄 Policy Document Viewer</span>
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginLeft: '0.5rem' }}>
                Viewing: <code style={{ fontFamily: 'var(--font-mono)', color: 'var(--indigo-light)' }}>{previewVersion}</code>
              </span>
            </div>
            <button
              className="btn btn-ghost"
              onClick={() => { setPreviewVersion(null); setPreviewText(null) }}
              style={{ fontSize: '0.8rem', padding: '0.4rem 0.8rem' }}
            >
              ✕ Close
            </button>
          </div>
          <div style={{ padding: '1.5rem', background: 'var(--bg-deep)', borderRadius: '0 0 var(--radius-md) var(--radius-md)', borderTop: '1px solid var(--border-subtle)' }}>
            {loadingPreview ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--text-secondary)' }}>
                <span className="spinner" /> Loading policy content…
              </div>
            ) : previewText ? (
              <div className="interactive-policy-content" style={{ fontFamily: 'var(--font-body)', color: 'var(--text-primary)', lineHeight: '1.7', fontSize: '0.92rem' }}>
                {previewText.split('\n').map((line, idx) => {
                  if (line.startsWith('# ')) {
                    return <h2 key={idx} style={{ marginTop: '1.5rem', marginBottom: '0.75rem', color: 'var(--indigo-light)', borderBottom: '1px solid var(--border-subtle)', paddingBottom: '0.35rem' }}>{renderFormattedText(line.replace('# ', ''))}</h2>
                  }
                  if (line.startsWith('## ')) {
                    return <h3 key={idx} style={{ marginTop: '1.25rem', marginBottom: '0.5rem', color: 'var(--green-light)' }}>{renderFormattedText(line.replace('## ', ''))}</h3>
                  }
                  if (line.startsWith('### ')) {
                    return <h4 key={idx} style={{ marginTop: '1rem', marginBottom: '0.5rem', color: 'var(--amber-light)' }}>{renderFormattedText(line.replace('### ', ''))}</h4>
                  }
                  if (line.trim().startsWith('- ')) {
                    return (
                      <div key={idx} style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', margin: '0.35rem 0 0.35rem 1rem' }}>
                        <span style={{ color: 'var(--indigo-light)', fontSize: '1rem', lineHeight: '1.2' }}>•</span>
                        <span>{renderFormattedText(line.replace(/^-\s+/, ''))}</span>
                      </div>
                    )
                  }
                  if (line.trim() === '') {
                    return <div key={idx} style={{ height: '0.75rem' }} />
                  }
                  return <p key={idx} style={{ margin: '0.5rem 0' }}>{renderFormattedText(line)}</p>
                })}
              </div>
            ) : (
              <p className="empty-copy">No content found.</p>
            )}
          </div>
        </div>
      )}

      {/* Live Comparison Results */}
      {comparison && (
        <div ref={comparisonRef}>
          <ComparisonSection
            comparison={comparison}
            onClose={() => setComparison(null)}
          />
        </div>
      )}

      {/* Persistent Comparison History */}
      {comparisonHistory.length > 0 && (
        <div className="card" style={{ marginBottom: '1.5rem' }}>
          <div className="card-header">
            <span className="card-title">📋 Comparison History</span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
              <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                {comparisonHistory.length} saved comparison{comparisonHistory.length !== 1 ? 's' : ''}
              </span>
              <button
                className="btn btn-ghost"
                onClick={clearHistory}
                style={{ fontSize: '0.75rem', padding: '0.3rem 0.7rem', color: 'var(--red-light)' }}
              >
                Clear History
              </button>
            </div>
          </div>
          <div style={{ padding: '0.5rem 0' }}>
            {comparisonHistory.map((c, i) => {
              const histKey = `${c.old_version}->${c.new_version}`
              const isOpen = expandedHistoryId === histKey
              return (
                <div key={histKey} className="history-entry">
                  <div
                    className="history-entry-header"
                    onClick={() => setExpandedHistoryId(isOpen ? null : histKey)}
                  >
                    <div className="history-entry-title">
                      <span className="history-arrow">{isOpen ? '▾' : '▸'}</span>
                      <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--indigo-light)', fontSize: '0.85rem' }}>
                        {c.old_version}
                      </span>
                      <span style={{ color: 'var(--text-muted)' }}> → </span>
                      <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--green-light)', fontSize: '0.85rem' }}>
                        {c.new_version}
                      </span>
                      <div className="history-pills">
                        {(c.counts['Drifted'] || 0) > 0 && <span className="count-pill drifted">{c.counts['Drifted']} Drifted</span>}
                        {(c.counts['NewRule'] || 0) > 0 && <span className="count-pill newrule">{c.counts['NewRule']} New</span>}
                        {(c.counts['RemovedRule'] || 0) > 0 && <span className="count-pill removed">{c.counts['RemovedRule']} Removed</span>}
                        {(c.counts['Consistent'] || 0) > 0 && <span className="count-pill consistent">{c.counts['Consistent']} Consistent</span>}
                      </div>
                    </div>
                    <button
                      className="btn btn-ghost diff-export-btn"
                      onClick={e => { e.stopPropagation(); downloadText(comparisonToText(c), `policy-diff-${c.company}-${c.old_version}-to-${c.new_version}.txt`) }}
                      title="Download as text"
                    >
                      ↓ Export .txt
                    </button>
                  </div>
                  {isOpen && (
                    <div className="history-entry-body">
                      <ComparisonSection comparison={c} />
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}

