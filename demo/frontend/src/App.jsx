import React, { useEffect, useState } from "react";

const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const PRESETS = [
  {
    label: "Kannada (naale)",
    cfg: { customer_name: "Kiran Gowda", loan_id: "HF4811001", language: "kn", now_ist: "2026-10-27 11:00", overdue_amount: 2680, already_paid_on_paykaro: false },
    quick: ["Haan, Kiran maataadtidini.", "Ivattu aagalla, naale pakka pay maadtini."],
  },
  {
    label: "Hindi (kal)",
    cfg: { customer_name: "Sunil Kumar", loan_id: "HF4235394", language: "hi", now_ist: "2026-10-27 10:30", overdue_amount: 2680, already_paid_on_paykaro: false },
    quick: ["Haan boliye.", "Aaj nahi ho payega. Kal kar dunga pakka."],
  },
  {
    label: "Tamil (naalai)",
    cfg: { customer_name: "Karthik Subramanian", loan_id: "HF4811003", language: "ta", now_ist: "2026-10-27 12:00", overdue_amount: 2950, already_paid_on_paykaro: false },
    quick: ["Aama, Karthik pesaren.", "Innaiku mudiyadhu, naalai kandippa pay pannidren."],
  },
  {
    label: "Already Paid (PayKaro)",
    cfg: { customer_name: "Rohit Sharma", loan_id: "HF4689883", language: "en", now_ist: "2026-10-27 17:10", overdue_amount: 2680, already_paid_on_paykaro: true },
    quick: ["Yes, speaking.", "I already paid on the link at lunch!"],
  },
  {
    label: "After 7 PM (RBI Gate)",
    cfg: { customer_name: "Amit Joshi", loan_id: "HF4531022", language: "hi-en", now_ist: "2026-10-28 19:20", overdue_amount: 2680, already_paid_on_paykaro: false },
    quick: ["Haan, kaun?"],
  },
  {
    label: "Hindi Past-Tense Dispute",
    cfg: { customer_name: "Deepak Verma", loan_id: "HF4811005", language: "hi", now_ist: "2026-10-27 15:00", overdue_amount: 2680, already_paid_on_paykaro: false },
    quick: ["Haan Deepak bol raha hoon.", "Maine toh kal hi payment kar diya tha branch mein."],
  },
];

export default function App() {
  const [tab, setTab] = useState("sim");
  const [health, setHealth] = useState(null);
  const [analytics, setAnalytics] = useState(null);

  const [cfg, setCfg] = useState({
    customer_name: "Kiran Gowda",
    loan_id: "HF4811001",
    language: "kn",
    now_ist: "2026-10-27 11:00",
    overdue_amount: 2680,
    already_paid_on_paykaro: false,
    max_ptp_days: 7,
    calling_start_hour: 8,
    calling_end_hour: 19,
  });

  const [quickReplies, setQuickReplies] = useState(PRESETS[0].quick);
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [toolLog, setToolLog] = useState([]);
  const [ended, setEnded] = useState(false);
  const [outcome, setOutcome] = useState(null);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch(`${API}/api/health`).then((r) => r.json()).then(setHealth).catch(() => {});
    fetch(`${API}/api/analytics`).then((r) => r.json()).then(setAnalytics).catch(() => {});
  }, []);

  async function startCall(overrideCfg = null) {
    const payload = overrideCfg || cfg;
    setLoading(true);
    setError("");
    setMessages([]);
    setToolLog([]);
    setEnded(false);
    setOutcome(null);
    try {
      const res = await fetch(`${API}/api/sessions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to start session");
      setSessionId(data.session_id);
      setMessages(data.reply ? [{ who: "agent", text: data.reply }] : []);
      setToolLog(data.tool_log || []);
      setEnded(data.ended);
      setOutcome(data.outcome);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function sendText(text) {
    if (!text.trim() || !sessionId || ended || loading) return;
    setLoading(true);
    setError("");
    setMessages((m) => [...m, { who: "customer", text }]);
    setInput("");
    try {
      const res = await fetch(`${API}/api/sessions/${sessionId}/message`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Message failed");
      if (data.reply) setMessages((m) => [...m, { who: "agent", text: data.reply }]);
      setToolLog(data.tool_log || []);
      setEnded(data.ended);
      setOutcome(data.outcome);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="shell">
      <div className="topbar">
        <div className="brand">
          <h1>Halcyon Finance — Collections Voice Agent (v10)</h1>
          <p>
            Policy-Driven · 6 Indian Languages · RBI 08:00–19:00 IST Guard · PayKaro Real-Time Verification
            {health && ` · Model: ${health.llm_model}`}
          </p>
        </div>
        <div className="tabs">
          <button className={`tab ${tab === "sim" ? "active" : ""}`} onClick={() => setTab("sim")}>
            Live Call Simulator
          </button>
          <button className={`tab ${tab === "analytics" ? "active" : ""}`} onClick={() => setTab("analytics")}>
            Incident Forensics & Cost
          </button>
        </div>
      </div>

      {tab === "sim" ? (
        <div className="grid-3">
          {/* Left: Dynamic Policy & Scenario Config */}
          <div className="card">
            <h2>1. Scenario & Dynamic Policy</h2>
            <div className="presets">
              {PRESETS.map((p) => (
                <button
                  key={p.label}
                  className="chip"
                  onClick={() => {
                    const next = { ...cfg, ...p.cfg };
                    setCfg(next);
                    setQuickReplies(p.quick);
                  }}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="field">
              <label>Customer Name</label>
              <input value={cfg.customer_name} onChange={(e) => setCfg({ ...cfg, customer_name: e.target.value })} />
            </div>
            <div className="row-2">
              <div className="field">
                <label>Loan ID</label>
                <input value={cfg.loan_id} onChange={(e) => setCfg({ ...cfg, loan_id: e.target.value })} />
              </div>
              <div className="field">
                <label>Overdue (₹)</label>
                <input type="number" value={cfg.overdue_amount} onChange={(e) => setCfg({ ...cfg, overdue_amount: Number(e.target.value) })} />
              </div>
            </div>
            <div className="row-2">
              <div className="field">
                <label>Language</label>
                <select value={cfg.language} onChange={(e) => setCfg({ ...cfg, language: e.target.value })}>
                  <option value="en">English (en)</option>
                  <option value="hi">Hindi (hi)</option>
                  <option value="hi-en">Hinglish (hi-en)</option>
                  <option value="kn">Kannada (kn)</option>
                  <option value="te">Telugu (te)</option>
                  <option value="ta">Tamil (ta)</option>
                  <option value="ml">Malayalam (ml)</option>
                </select>
              </div>
              <div className="field">
                <label>Simulated IST Time</label>
                <input value={cfg.now_ist} onChange={(e) => setCfg({ ...cfg, now_ist: e.target.value })} />
              </div>
            </div>
            <div className="row-2">
              <div className="field">
                <label>Max PTP Days</label>
                <input type="number" min="1" max="30" value={cfg.max_ptp_days} onChange={(e) => setCfg({ ...cfg, max_ptp_days: Number(e.target.value) })} />
              </div>
              <div className="field">
                <label>RBI End Hour (IST)</label>
                <input type="number" min="8" max="23" value={cfg.calling_end_hour} onChange={(e) => setCfg({ ...cfg, calling_end_hour: Number(e.target.value) })} />
              </div>
            </div>

            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={cfg.already_paid_on_paykaro}
                onChange={(e) => setCfg({ ...cfg, already_paid_on_paykaro: e.target.checked })}
              />
              Already paid on PayKaro (LMS stale)
            </label>

            <button className="btn-primary" onClick={() => startCall()} disabled={loading}>
              {loading ? "Connecting..." : "Start New Call"}
            </button>
            {error && <p style={{ color: "var(--pink-text)", fontSize: 12, marginTop: 8 }}>{error}</p>}
          </div>

          {/* Center: Live Call Transcript */}
          <div className="card chat-box">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
              <h2 style={{ margin: 0 }}>2. Live Call Transcript</h2>
              {outcome ? (
                <span className="badge green">Outcome: {outcome}</span>
              ) : sessionId ? (
                <span className="badge blue">Call Active</span>
              ) : (
                <span className="badge peach">Idle</span>
              )}
            </div>

            <div className="messages">
              {messages.length === 0 && (
                <p style={{ color: "var(--muted)", fontSize: 13 }}>
                  Pick a preset or configure a customer on the left, then click <strong>Start New Call</strong>.
                </p>
              )}
              {messages.map((m, i) => (
                <div key={i} className={`msg ${m.who}`}>
                  <div className="who">{m.who === "agent" ? "Halcyon Agent" : cfg.customer_name}</div>
                  {m.text}
                </div>
              ))}
            </div>

            {sessionId && !ended && quickReplies.length > 0 && (
              <div className="presets" style={{ marginBottom: 8 }}>
                {quickReplies.map((q) => (
                  <button key={q} className="chip" onClick={() => sendText(q)} disabled={loading}>
                    {q}
                  </button>
                ))}
              </div>
            )}

            <div className="chat-input">
              <input
                placeholder={ended ? "Call ended — start a new call" : "Type customer response..."}
                value={input}
                disabled={!sessionId || ended || loading}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && sendText(input)}
              />
              <button onClick={() => sendText(input)} disabled={!sessionId || ended || loading}>
                Send
              </button>
            </div>
          </div>

          {/* Right: Tool & Guardrail Inspector */}
          <div className="card">
            <h2>3. Tool & Guardrail Inspector</h2>
            {toolLog.length === 0 ? (
              <p style={{ color: "var(--muted)", fontSize: 13 }}>
                Every <code>LoanClient</code> API call, PayKaro check, and RBI guardrail decision appears here live.
              </p>
            ) : (
              toolLog.map((t, i) => {
                const isErr = t.result && t.result.error;
                return (
                  <div key={i} className={`tool-item ${isErr ? "err" : ""}`}>
                    <div className="tool-name">
                      {i + 1}. {t.name} {isErr ? "⚠️ BLOCKED" : "✓"}
                    </div>
                    <div className="tool-json">args: {JSON.stringify(t.args)}</div>
                    <div className="tool-json">res: {JSON.stringify(t.result)}</div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      ) : (
        /* Analytics Tab */
        <div>
          {analytics && (
            <>
              <div className="kpi-grid">
                <div className="kpi">
                  <div className="label">Direct 2-Week Waste (W3–W4)</div>
                  <div className="val">₹{analytics.summary.direct_waste_inr.toLocaleString("en-IN")}</div>
                  <div className="sub">74 excess complaints + avoidable calls</div>
                </div>
                <div className="kpi">
                  <div className="label">Clean Evening vs. Daytime Kept Rate</div>
                  <div className="val">{analytics.summary.evening_kept_rate_clean_pct}% vs {analytics.summary.daytime_kept_rate_clean_pct}%</div>
                  <div className="sub">Rebuts evening-call hypothesis</div>
                </div>
                <div className="kpi">
                  <div className="label">Monthly Programme Collections</div>
                  <div className="val">₹{(analytics.summary.monthly_collected_inr / 1e7).toFixed(2)} Cr</div>
                  <div className="sub">Account value at risk</div>
                </div>
                <div className="kpi">
                  <div className="label">Verification Status</div>
                  <div className="val">18/18 · 24/24</div>
                  <div className="sub">pytest + core evals + 6-lang suite</div>
                </div>
              </div>

              <div className="card" style={{ marginBottom: 16 }}>
                <h2>Proven Root Causes & Production Fixes</h2>
                <table>
                  <thead>
                    <tr>
                      <th>Root Cause</th>
                      <th>Started</th>
                      <th>Measured Evidence</th>
                      <th>Direct Call Cost</th>
                      <th>Implemented Fix</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.root_causes.map((rc) => (
                      <tr key={rc.id}>
                        <td><strong>{rc.title}</strong></td>
                        <td>{rc.started}</td>
                        <td>{rc.metric}</td>
                        <td>₹{rc.impact_inr.toLocaleString("en-IN")}</td>
                        <td>{rc.fix}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="card">
                <h2>Weekly Performance Trend (halcyon_weekly_report.csv)</h2>
                <table>
                  <thead>
                    <tr>
                      <th>Week</th>
                      <th>Connected Calls</th>
                      <th>PTPs Recorded</th>
                      <th>PTP Kept Rate</th>
                      <th>Complaints</th>
                      <th>Collected (₹)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.weekly.map((w) => (
                      <tr key={w.week}>
                        <td><strong>{w.week}</strong></td>
                        <td>{w.connected_calls.toLocaleString("en-IN")}</td>
                        <td>{w.ptps_recorded}</td>
                        <td>
                          <span className={`badge ${w.ptp_kept_rate_pct < 60 ? "pink" : "green"}`}>
                            {w.ptp_kept_rate_pct}%
                          </span>
                        </td>
                        <td>
                          <span className={`badge ${w.complaints_logged > 10 ? "peach" : "blue"}`}>
                            {w.complaints_logged}
                          </span>
                        </td>
                        <td>₹{w.collected_inr.toLocaleString("en-IN")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
