import React, { useState } from 'react'
import { runAudit, type AuditSummary } from '../api'
import { FindingCard } from '../components/FindingCard'
import { CounterexampleTable } from '../components/CounterexampleTable'

export function AuditDashboard() {
  const [company, setCompany] = useState('meridian_goods')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<AuditSummary | null>(null)
  const [error, setError] = useState<string | null>(null)

  const handleRunAudit = async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await runAudit(company)
      setResult(data)
    } catch (err: any) {
      setError(err.message || 'Audit failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <div className="page-header">
        <h2>Audit Dashboard</h2>
        <p>Run formal verification audits on chatbot logic against company policies</p>
      </div>

      {/* Controls */}
      <div className="card" style={{ marginBottom: '2rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
          <div>
            <label style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'block', marginBottom: '0.3rem' }}>
              Company
            </label>
            <select
              id="company-select"
              className="select"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
            >
              <option value="meridian_goods">Meridian Goods</option>
              <option value="northwind_travel">Northwind Travel</option>
            </select>
          </div>
          <div style={{ marginTop: '1.2rem' }}>
            <button
              id="run-audit-btn"
              className="btn btn-primary"
              onClick={handleRunAudit}
              disabled={loading}
            >
              {loading ? (
                <>
                  <span className="spinner" />
                  Running Audit…
                </>
              ) : (
                <>🔍 Run Audit</>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Error */}
      {error && (
        <div className="card" style={{ borderLeft: '4px solid var(--red)', marginBottom: '1.5rem' }}>
          <p style={{ color: 'var(--red)' }}>⚠️ {error}</p>
        </div>
      )}

      {/* Results */}
      {result && (
        <>
          {/* Stats */}
          <div className="stats-grid">
            <div className="stat-card">
              <div className="stat-icon red">🚨</div>
              <div>
                <div className="stat-value">{result.counts?.['Contradiction'] || 0}</div>
                <div className="stat-label">Contradictions</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon purple">⚠️</div>
              <div>
                <div className="stat-value">{result.counts?.['Stale'] || 0}</div>
                <div className="stat-label">Stale</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon blue">❓</div>
              <div>
                <div className="stat-value">{result.counts?.['Orphaned'] || 0}</div>
                <div className="stat-label">Orphaned</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon green">✅</div>
              <div>
                <div className="stat-value">{result.counts?.['Match'] || 0}</div>
                <div className="stat-label">Matches</div>
              </div>
            </div>
          </div>

          {/* Findings */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">
                Audit Findings — {result.company.replace('_', ' ')}
              </span>
            </div>
            {result.findings.length === 0 ? (
              <div className="empty-state">
                <div className="empty-icon">✅</div>
                <h3>No Violations Found</h3>
                <p>The chatbot logic is fully compliant with the policy.</p>
              </div>
            ) : (
              <div className="findings-list">
                {result.findings.map((finding, idx) => (
                  <FindingCard key={idx} finding={finding}>
                    {finding.counterexample && Object.keys(finding.counterexample).length > 0 && (
                      <CounterexampleTable data={finding.counterexample} />
                    )}
                  </FindingCard>
                ))}
              </div>
            )}
          </div>
        </>
      )}

      {/* Initial empty state */}
      {!result && !loading && (
        <div className="empty-state">
          <div className="empty-icon">🛡️</div>
          <h3>Ready to Audit</h3>
          <p>Select a company and click "Run Audit" to start formal verification.</p>
        </div>
      )}
    </div>
  )
}
