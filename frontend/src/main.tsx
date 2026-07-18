import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Routes, Route, NavLink } from "react-router-dom";
import { AuditDashboard } from "./pages/AuditDashboard";
import { LiveChat } from "./pages/LiveChat";
import { healthCheck } from "./api";
import "./index.css";

function App() {
  const [healthy, setHealthy] = useState<boolean | null>(null);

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

  return (
    <BrowserRouter>
      <div className="app-shell">
        <nav className="sidebar">
          <div className="sidebar-brand">
            <div className="brand-icon">🛡️</div>
            <h1>PoliDrift</h1>
          </div>

          <div className="nav-links">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                `nav-item ${isActive ? "active" : ""}`
              }
            >
              <span className="nav-icon">📊</span>
              <span>Audit Dashboard</span>
            </NavLink>
            <NavLink
              to="/chat"
              className={({ isActive }) =>
                `nav-item ${isActive ? "active" : ""}`
              }
            >
              <span className="nav-icon">💬</span>
              <span>Live Chat</span>
            </NavLink>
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
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
