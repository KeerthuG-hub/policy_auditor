import React from 'react'
import type { Finding } from '../api'

interface FindingCardProps {
  finding: Finding
  children?: React.ReactNode
}

export function FindingCard({ finding, children }: FindingCardProps) {
  return (
    <div className={`finding-card ${finding.severity}`} id={`finding-${finding.id}`}>
      <div className="finding-header">
        <span className="finding-title">{finding.title}</span>
        <span className={`severity-badge ${finding.severity}`}>
          {finding.severity}
        </span>
      </div>
      <p className="finding-description">{finding.description}</p>
      {children}
      {finding.recommendation && (
        <div className="finding-recommendation">
          💡 {finding.recommendation}
        </div>
      )}
    </div>
  )
}
