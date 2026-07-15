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
              <div className="stat-icon purple">📋</div>
              <div>
                <div className="stat-value">{result.policy_rules_count}</div>
                <div className="stat-label">Policy Rules</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon blue">🤖</div>
              <div>
                <div className="stat-value">{result.bot_rules_count}</div>
                <div className="stat-label">Bot Rules</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon green">🔗</div>
              <div>
                <div className="stat-value">{result.rule_pairs_count}</div>
                <div className="stat-label">Rule Pairs</div>
              </div>
            </div>
            <div className="stat-card">
              <div className="stat-icon red">⚠️</div>
              <div>
                <div className="stat-value">{result.findings_count}</div>
                <div className="stat-label">Findings</div>
              </div>
            </div>
          </div>

          {/* Findings */}
          <div className="card">
            <div className="card-header">
              <span className="card-title">
                Audit Findings — {result.company.replace('_', ' ')}
              </span>
              <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>
                {result.timestamp}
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
                {result.findings.map((finding) => (
                  <FindingCard key={finding.id} finding={finding}>
                    {Object.keys(finding.counterexample).length > 0 && (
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
