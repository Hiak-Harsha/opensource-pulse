import { ExternalLink } from "lucide-react";
import type { Signal } from "../types/api";

interface Props {
  signal: Signal;
}

export function SignalCard({ signal }: Props) {
  const urgencyClass =
    signal.urgency === "critical"
      ? "badge-critical"
      : signal.urgency === "high"
        ? "badge-high"
        : signal.urgency === "medium"
          ? "badge-medium"
          : "";

  return (
    <article className="card">
      <div style={{ display: "flex", justifyContent: "space-between", gap: "0.75rem", flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", alignItems: "center" }}>
          <span className={`badge ${urgencyClass}`}>{signal.urgency.toUpperCase()}</span>
          <span className="badge">{signal.primary_category}</span>
          <span className="badge">{signal.organization_name || signal.organization_id}</span>
          <span className="badge mono">{signal.source_type}</span>
          <span className="badge mono">score {(signal.composite_score * 100).toFixed(0)}%</span>
        </div>
        <a
          href={signal.source_url}
          target="_blank"
          rel="noreferrer"
          style={{ display: "inline-flex", alignItems: "center", gap: "0.3rem", fontSize: "0.85rem" }}
        >
          Source <ExternalLink size={14} />
        </a>
      </div>
      <h3 style={{ margin: "0.65rem 0 0.35rem 0", fontSize: "1.02rem" }}>{signal.title}</h3>
      {signal.summary_bullets.length > 0 && (
        <ul style={{ margin: "0.25rem 0 0.6rem 1.15rem", padding: 0, color: "var(--text-muted)", fontSize: "0.9rem" }}>
          {signal.summary_bullets.map((b, i) => (
            <li key={i}>{b}</li>
          ))}
        </ul>
      )}
      <div style={{ fontSize: "0.88rem", marginBottom: "0.4rem" }}>
        <strong>Next action:</strong> {signal.next_action}
      </div>
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", fontSize: "0.78rem", color: "var(--text-muted)" }}>
        <span>Mode: {signal.processing_mode} ({signal.ai_provider})</span>
        <span>Confidence: {(signal.confidence * 100).toFixed(0)}%</span>
        {signal.required_skills.length > 0 && <span>Skills: {signal.required_skills.join(", ")}</span>}
      </div>
    </article>
  );
}
