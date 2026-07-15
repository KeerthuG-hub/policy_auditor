import React from 'react'

interface LaneIndicatorProps {
  lane: 'verified' | 'standard' | 'handoff'
}

const LANE_TEXT = {
  verified: 'Verified Lane',
  standard: 'Standard Lane',
  handoff: 'Handoff Lane',
}

export function LaneIndicator({ lane }: LaneIndicatorProps) {
  return (
    <div className={`lane-indicator ${lane}`}>
      <span className="lane-dot" />
      <span>{LANE_TEXT[lane]}</span>
    </div>
  )
}
