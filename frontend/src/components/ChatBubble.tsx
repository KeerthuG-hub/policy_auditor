import React from 'react'

interface ChatBubbleProps {
  role: 'user' | 'bot' | 'system'
  content: string
  timestamp?: string
  children?: React.ReactNode
}

export function ChatBubble({ role, content, timestamp, children }: ChatBubbleProps) {
  if (role === 'system') {
    return (
      <div className="chat-bubble system">{content}</div>
    )
  }

  const timeStr = timestamp || new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })

  return (
    <div className={`chat-bubble-row ${role}`}>
      {role === 'bot' && (
        <div className="chat-avatar bot">🤖</div>
      )}
      <div className="chat-bubble-content">
        <div className={`chat-bubble ${role}`}>{content}</div>
        {children}
        <span className="bubble-meta">{timeStr}</span>
      </div>
      {role === 'user' && (
        <div className="chat-avatar user">👤</div>
      )}
    </div>
  )
}
