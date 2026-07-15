import React from 'react'

interface CounterexampleTableProps {
  data: Record<string, unknown>
}

export function CounterexampleTable({ data }: CounterexampleTableProps) {
  const entries = Object.entries(data)
  if (entries.length === 0) return null

  return (
    <table className="counterexample-table">
      <thead>
        <tr>
          <th>Variable</th>
          <th>Value</th>
        </tr>
      </thead>
      <tbody>
        {entries.map(([key, value]) => (
          <tr key={key}>
            <td><code>{key}</code></td>
            <td><code>{String(value)}</code></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
