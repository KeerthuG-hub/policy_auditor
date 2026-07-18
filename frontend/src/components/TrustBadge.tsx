import React from 'react'

interface TrustBadgeProps {
  lane: 'verified' | 'standard' | 'handoff'
  policyVersion?: string | null
}

const LABELS: Record<string, string> = {
  verified: 'Policy Verified',
  standard: 'Policy Grounded',
  handoff: 'Escalated',
}

export function TrustBadge({ lane, policyVersion }: TrustBadgeProps) {
  return (
    <span className={`trust-badge ${lane}`}>
      <span className="trust-badge-dot" />
      {LABELS[lane]}
      {policyVersion && lane === 'verified' && (
        <span style={{ opacity: 0.7, fontFamily: 'var(--font-mono)' }}>· {policyVersion}</span>
      )}
    </span>
  )
}
