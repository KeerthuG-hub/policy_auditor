import React from 'react'

interface TrustBadgeProps {
  lane: 'verified' | 'standard' | 'handoff'
}

const LANE_LABELS = {
  verified: '✅ Verified by Policy',
  standard: 'ℹ️ Standard Response',
  handoff: '🔄 Escalated to Agent',
}

export function TrustBadge({ lane }: TrustBadgeProps) {
  return (
    <div className={`trust-badge ${lane}`}>
      {LANE_LABELS[lane]}
    </div>
  )
}
