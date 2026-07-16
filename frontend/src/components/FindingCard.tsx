import React from 'react'
import type { Finding } from '../api'

interface FindingCardProps {
  finding: Finding
  children?: React.ReactNode
}

export function FindingCard({ finding, children }: FindingCardProps) {
  const severityMap: Record<string, string> = {
    'Contradiction': 'critical',
    'Stale': 'high',
    'Orphaned': 'medium',
    'Match': 'info'
  }
  const severity = severityMap[finding.status] || 'info'

  return (
    <div className={`finding-card ${severity}`}>
      <div className="finding-header">
        <span className="finding-title">
          {finding.policy_rule_id ? `Policy Rule: ${finding.policy_rule_id}` : (finding.bot_rule_id ? `Bot Rule: ${finding.bot_rule_id}` : 'Finding')}
        </span>
        <span className={`severity-badge ${severity}`}>
          {finding.status}
        </span>
      </div>
      <p className="finding-description">{finding.detail}</p>
      
      {finding.policy_rule_text && (
        <div style={{ marginTop: '0.5rem', fontSize: '0.9rem' }}>
          <strong>Policy:</strong> <span style={{ color: 'var(--text-muted)' }}>{finding.policy_rule_text}</span>
        </div>
      )}
      {finding.bot_rule_text && (
        <div style={{ marginTop: '0.5rem', fontSize: '0.9rem' }}>
          <strong>Bot:</strong> <span style={{ color: 'var(--text-muted)' }}>{finding.bot_rule_text}</span>
        </div>
      )}

      {children}
    </div>
  )
}
