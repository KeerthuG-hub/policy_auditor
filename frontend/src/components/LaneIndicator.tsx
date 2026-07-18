import React from 'react'

interface LaneIndicatorProps {
  lane: 'verified' | 'standard' | 'handoff'
}

const LABELS: Record<string, string> = {
  verified: 'Verified',
  standard: 'Grounded',
  handoff: 'Escalated',
}

export function LaneIndicator({ lane }: LaneIndicatorProps) {
  return (
    <span className={`lane-indicator ${lane}`}>
      <span className="lane-dot" />
      {LABELS[lane]}
    </span>
  )
}
