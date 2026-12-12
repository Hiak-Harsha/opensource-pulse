import { useState } from "react";
import { ExternalLink, Flag, X } from "lucide-react";
import { api } from "../services/api";
import type { Signal } from "../types/api";

interface Props {
  signal: Signal | null;
  onClose: () => void;
}

export function SignalInspectorDrawer({ signal, onClose }: Props) {
  const [feedbackSent, setFeedbackSent] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (!signal) return null;

  const breakdownEntries = Object.entries(signal.score_breakdown || {});

  const sendFeedback = async (feedback_type: string) => {
    setSubmitting(true);
    try {
      await api.submitFeedback({
        signal_id: signal.id,
        feedback_type,
        comment: `Reported from Signal Inspector for signal #${signal.id}`,
      });
      setFeedbackSent("Feedback recorded. Thank you for improving Pulse.");
    } catch {
      setFeedbackSent("Could not submit feedback right now.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="drawer-backdrop" onClick={onClose} role="dialog" aria-modal="true" aria-label="Signal Inspector">
      <div className="drawer-panel" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
          <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
            <span className="badge mono">Signal #{signal.id}</span>
            <span className="badge">{signal.processing_mode} ({signal.ai_provider})</span>
          </div>
          <button className="btn" onClick={onClose} aria-label="Close inspector">
            <X size={16} />
          </button>
        </div>

        <h2 style={{ margin: "0 0 0.5rem 0", fontSize: "1.25rem", letterSpacing: "-0.02em" }}>
          {signal.title}
        </h2>

        <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", marginBottom: "1rem" }}>
          <span className={`badge ${signal.urgency === "critical" ? "badge-critical" : signal.urgency === "high" ? "badge-high" : "badge-medium"}`}>
            {signal.urgency.toUpperCase()}
          </span>
          <span className="badge">{signal.primary_category}</span>
          <span className="badge">{signal.organization_name || signal.organization_id}</span>
          <a className="btn" href={signal.source_url} target="_blank" rel="noreferrer" style={{ padding: "0.18rem 0.6rem", fontSize: "0.75rem" }}>
            Open Original Source <ExternalLink size={12} />
          </a>
        </div>

        <div className="card" style={{ marginBottom: "1rem" }}>
          <p className="card-title">Recommended Next Action</p>
          <p style={{ margin: 0, fontWeight: 500 }}>{signal.next_action}</p>
        </div>

        {signal.summary_bullets.length > 0 && (
          <div className="card" style={{ marginBottom: "1rem" }}>
            <p className="card-title">Intelligence Summary</p>
            <ul style={{ margin: "0.25rem 0 0 1.1rem", padding: 0, color: "var(--text-secondary)", fontSize: "0.9rem" }}>
              {signal.summary_bullets.map((b, i) => (
                <li key={i} style={{ marginBottom: "0.3rem" }}>{b}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="card" style={{ marginBottom: "1rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.6rem" }}>
            <p className="card-title" style={{ margin: 0 }}>Explainable Score Breakdown</p>
            <span className="mono" style={{ fontWeight: 700, color: "var(--accent-bright)" }}>
              Composite {(signal.composite_score * 100).toFixed(1)}%
            </span>
          </div>
          {breakdownEntries.length === 0 ? (
            <p className="mono" style={{ color: "var(--text-muted)", margin: 0 }}>No breakdown recorded.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.55rem" }}>
              {breakdownEntries.map(([k, v]) => (
                <div key={k}>
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem", marginBottom: "0.2rem" }}>
                    <span style={{ textTransform: "capitalize" }}>{k.replace(/_/g, " ")}</span>
                    <span className="mono">{(v * 100).toFixed(0)}%</span>
                  </div>
                  <div className="score-bar-track">
                    <div className="score-bar-fill" style={{ width: `${Math.min(100, Math.max(4, v * 100))}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {(signal.evidence.length > 0 || signal.reasoning_summary) && (
          <div className="card" style={{ marginBottom: "1rem" }}>
            <p className="card-title">Evidence &amp; Reasoning</p>
            {signal.reasoning_summary && (
              <p style={{ margin: "0 0 0.5rem 0", fontSize: "0.88rem", color: "var(--text-secondary)" }}>
                {signal.reasoning_summary}
              </p>
            )}
            {signal.evidence.length > 0 && (
              <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                {signal.evidence.map((ev, idx) => (
                  <span key={idx} className="badge mono">{ev}</span>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="card">
          <p className="card-title" style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
            <Flag size={12} /> Quality Feedback
          </p>
          {feedbackSent ? (
            <p style={{ margin: 0, fontSize: "0.86rem", color: "var(--success)" }}>{feedbackSent}</p>
          ) : (
            <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
              <button className="btn" disabled={submitting} onClick={() => sendFeedback("incorrect_classification")}>
                Wrong Category
              </button>
              <button className="btn" disabled={submitting} onClick={() => sendFeedback("incorrect_urgency")}>
                Wrong Urgency
              </button>
              <button className="btn" disabled={submitting} onClick={() => sendFeedback("irrelevant_signal")}>
                Irrelevant
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
