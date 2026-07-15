import React from 'react'

interface ChatBubbleProps {
  role: 'user' | 'bot' | 'system'
  content: string
  children?: React.ReactNode
}

export function ChatBubble({ role, content, children }: ChatBubbleProps) {
  return (
    <div className={`chat-bubble ${role}`}>
      <div>{content}</div>
      {children}
    </div>
  )
}
