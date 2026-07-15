import React, { useState, useRef, useEffect } from 'react'
import { sendChatMessage, type ChatResponse } from '../api'
import { ChatBubble } from '../components/ChatBubble'
import { TrustBadge } from '../components/TrustBadge'
import { LaneIndicator } from '../components/LaneIndicator'

interface Message {
  id: string
  role: 'user' | 'bot' | 'system'
  content: string
  lane?: 'verified' | 'standard' | 'handoff'
}

export function LiveChat() {
  const [company, setCompany] = useState('meridian_goods')
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 'system-1',
      role: 'system',
      content: 'Welcome! Ask a question about company policy and I\'ll respond with verified answers.',
    },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [currentLane, setCurrentLane] = useState<'verified' | 'standard' | 'handoff'>('standard')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const handleSend = async () => {
    if (!input.trim() || loading) return

    const userMsg: Message = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: input.trim(),
    }
    setMessages((prev) => [...prev, userMsg])
    setInput('')
    setLoading(true)

    try {
      const response: ChatResponse = await sendChatMessage(
        userMsg.content,
        company,
        sessionId || undefined,
      )

      setSessionId(response.session_id)
      setCurrentLane(response.lane)

      const botMsg: Message = {
        id: `bot-${Date.now()}`,
        role: 'bot',
        content: response.content,
        lane: response.lane,
      }
      setMessages((prev) => [...prev, botMsg])
    } catch (err: any) {
      const errMsg: Message = {
        id: `err-${Date.now()}`,
        role: 'system',
        content: `Error: ${err.message || 'Failed to get response'}`,
      }
      setMessages((prev) => [...prev, errMsg])
    } finally {
      setLoading(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const handleNewSession = () => {
    setSessionId(null)
    setMessages([
      {
        id: 'system-new',
        role: 'system',
        content: 'New session started. How can I help you?',
      },
    ])
    setCurrentLane('standard')
  }

  return (
    <div className="chat-container">
      <div className="chat-header">
        <div className="page-header" style={{ marginBottom: 0 }}>
          <h2>Live Chat</h2>
          <p>Policy-verified customer service assistant</p>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <LaneIndicator lane={currentLane} />
          <select
            id="chat-company-select"
            className="select"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
          >
            <option value="meridian_goods">Meridian Goods</option>
            <option value="northwind_travel">Northwind Travel</option>
          </select>
          <button id="new-session-btn" className="btn btn-ghost" onClick={handleNewSession}>
            🔄 New Session
          </button>
        </div>
      </div>

      <div className="chat-messages">
        {messages.map((msg) => (
          <ChatBubble key={msg.id} role={msg.role} content={msg.content}>
            {msg.lane && <TrustBadge lane={msg.lane} />}
          </ChatBubble>
        ))}
        {loading && (
          <div className="chat-bubble bot" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <span className="spinner" />
            <span style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>Thinking…</span>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div className="chat-input-area">
        <input
          id="chat-input"
          className="input"
          type="text"
          placeholder="Ask about return policies, shipping, discounts…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={loading}
        />
        <button
          id="send-btn"
          className="btn btn-primary"
          onClick={handleSend}
          disabled={loading || !input.trim()}
        >
          Send →
        </button>
      </div>
    </div>
  )
}
