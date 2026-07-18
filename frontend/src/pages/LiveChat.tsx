import React, { useState, useRef, useEffect, useCallback } from "react";
import { sendChatMessage, type ChatResponse } from "../api";
import { healthCheck } from "../api";
import { ChatBubble } from "../components/ChatBubble";
import { TrustBadge } from "../components/TrustBadge";
import { LaneIndicator } from "../components/LaneIndicator";
import { CounterexampleTable } from "../components/CounterexampleTable";

interface Message {
  id: string;
  role: "user" | "bot" | "system";
  content: string;
  timestamp: string;
  lane?: "verified" | "standard" | "handoff";
  counterexample?: Record<string, unknown> | null;
  policyVersion?: string | null;
}

const COMPANY_CONFIGS: Record<
  string,
  {
    label: string;
    icon: string;
    topics: { label: string; icon: string }[];
    placeholder: string;
  }
> = {
  meridian_goods: {
    label: "Meridian Goods",
    icon: "🛒",
    topics: [
      { label: "Returns & Refunds", icon: "↩️" },
      { label: "Discounts & Promos", icon: "🏷️" },
      { label: "Shipping & Delivery", icon: "📦" },
      { label: "Final Sale Items", icon: "🔒" },
      { label: "Goodwill Credits", icon: "💳" },
      { label: "Data & Privacy", icon: "🔐" },
    ],
    placeholder: "Ask about returns, shipping, discounts…",
  },
  northwind_travel: {
    label: "Northwind Travel",
    icon: "✈️",
    topics: [
      { label: "Cancellations & Refunds", icon: "❌" },
      { label: "Rebooking & Changes", icon: "🔄" },
      { label: "Luggage Policy", icon: "🧳" },
      { label: "Travel Vouchers", icon: "🎫" },
      { label: "VIP / Frequent Flyer", icon: "⭐" },
      { label: "Data & Privacy", icon: "🔐" },
    ],
    placeholder: "Ask about cancellations, rebooking, luggage…",
  },
};

function now() {
  return new Date().toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function LiveChat() {
  const [company, setCompany] = useState("meridian_goods");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [currentLane, setCurrentLane] = useState<
    "verified" | "standard" | "handoff"
  >("standard");
  const [policyVersion, setPolicyVersion] = useState<string | null>(null);
  const [healthy, setHealthy] = useState<boolean | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  const config = COMPANY_CONFIGS[company];

  // Reset and show welcome on company change
  useEffect(() => {
    setSessionId(null);
    setCurrentLane("standard");
    setPolicyVersion(null);
    setMessages([
      {
        id: "welcome",
        role: "system",
        content: `Connected to ${COMPANY_CONFIGS[company].label} support — powered by policy v3`,
        timestamp: now(),
      },
    ]);
  }, [company]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  useEffect(() => {
    let cancelled = false;
    const poll = async () => {
      try {
        const h = await healthCheck();
        if (!cancelled) {
          setHealthy(h.healthy);
        }
      } catch {
        if (!cancelled) setHealthy(false);
      }
    };
    poll();
    const interval = setInterval(poll, 20000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const handleSend = useCallback(async () => {
    if (!input.trim() || loading) return;

    const userMsg: Message = {
      id: `user-${Date.now()}`,
      role: "user",
      content: input.trim(),
      timestamp: now(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const response: ChatResponse = await sendChatMessage(
        userMsg.content,
        company,
        sessionId || undefined,
      );

      setSessionId(response.session_id);
      setCurrentLane(response.lane);
      setPolicyVersion(response.policy_version || null);

      const botMsg: Message = {
        id: `bot-${Date.now()}`,
        role: "bot",
        content: response.reply,
        timestamp: now(),
        lane: response.lane,
        counterexample: response.counterexample,
        policyVersion: response.policy_version,
      };
      setMessages((prev) => [...prev, botMsg]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: "system",
          content: `Connection error — please retry.`,
          timestamp: now(),
        },
      ]);
    } finally {
      setLoading(false);
    }
  }, [input, loading, company, sessionId]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleNewSession = () => {
    setSessionId(null);
    setCurrentLane("standard");
    setPolicyVersion(null);
    setMessages([
      {
        id: "system-new",
        role: "system",
        content: "New session started.",
        timestamp: now(),
      },
    ]);
  };

  return (
    <div className="chat-page">
      {/* Main chat column */}
      <div className="chat-main">
        {/* Header */}
        <div className="chat-header">
          <div className="chat-header-left">
            <h2>
              {config.icon} {config.label} Support
            </h2>
            <p>
              Policy-verified answers ·{" "}
              {policyVersion
                ? `Policy ${policyVersion}`
                : "Latest policy active"}
            </p>
          </div>
          <div className="chat-controls">
            <div
              style={{ display: "flex", alignItems: "center", gap: "0.45rem" }}
            >
              <div className={`status-dot ${healthy ? "online" : ""}`} />
              <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                {healthy === null
                  ? "Checking…"
                  : healthy
                    ? "AI agent online"
                    : "AI agent offline"}
              </span>
            </div>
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
            <button
              id="new-session-btn"
              className="btn btn-ghost"
              onClick={handleNewSession}
            >
              ↺ New
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="chat-messages">
          {messages.map((msg) => (
            <ChatBubble
              key={msg.id}
              role={msg.role}
              content={msg.content}
              timestamp={msg.timestamp}
            >
              {msg.lane && (
                <TrustBadge lane={msg.lane} policyVersion={msg.policyVersion} />
              )}
              {msg.counterexample &&
                Object.keys(msg.counterexample).length > 0 && (
                  <CounterexampleTable data={msg.counterexample} />
                )}
            </ChatBubble>
          ))}

          {loading && (
            <div className="typing-indicator">
              <div className="chat-avatar bot">🤖</div>
              <div className="typing-bubble">
                <div className="typing-dot" />
                <div className="typing-dot" />
                <div className="typing-dot" />
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <div className="chat-input-wrapper">
          <textarea
            id="chat-input"
            ref={inputRef}
            className="chat-input"
            rows={1}
            placeholder={config.placeholder}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={loading}
          />
          <button
            id="send-btn"
            className="send-btn"
            onClick={handleSend}
            disabled={loading || !input.trim()}
            title="Send message"
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <line x1="22" y1="2" x2="11" y2="13" />
              <polygon points="22 2 15 22 11 13 2 9 22 2" />
            </svg>
          </button>
        </div>
      </div>

      {/* Right sidebar — scope + facts */}
      <div className="scope-panel">
        <div className="scope-card">
          <h4>Policy Scope</h4>
          <div className="scope-topics">
            {config.topics.map((t) => (
              <div key={t.label} className="scope-topic">
                <span className="scope-topic-dot" />
                <span>
                  {t.icon} {t.label}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
