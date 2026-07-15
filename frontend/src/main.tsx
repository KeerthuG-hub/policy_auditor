import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import { AuditDashboard } from './pages/AuditDashboard'
import { LiveChat } from './pages/LiveChat'
import './index.css'

function App() {
  return (
    <BrowserRouter>
      <div className="app-shell">
        <nav className="sidebar">
          <div className="sidebar-brand">
            <div className="brand-icon">🛡️</div>
            <h1 className="gradient-text">Policy Auditor</h1>
            <span className="brand-tag">Z3-Verified</span>
          </div>
          <div className="nav-links">
            <NavLink to="/" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
              <span className="nav-icon">📊</span>
              <span>Audit Dashboard</span>
            </NavLink>
            <NavLink to="/chat" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
              <span className="nav-icon">💬</span>
              <span>Live Chat</span>
            </NavLink>
          </div>
          <div className="sidebar-footer">
            <div className="status-dot online"></div>
            <span>System Online</span>
          </div>
        </nav>
        <main className="main-content">
          <Routes>
            <Route path="/" element={<AuditDashboard />} />
            <Route path="/chat" element={<LiveChat />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
