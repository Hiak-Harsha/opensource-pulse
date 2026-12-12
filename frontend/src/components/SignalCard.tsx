import { ChevronRight, ExternalLink } from "lucide-react";
import type { Signal } from "../types/api";

interface Props {
  signal: Signal;
  onSelect?: (signal: Signal) => void;
}

export function SignalCard({ signal, onSelect }: Props) {
  const urgencyClass =
    signal.urgency === "critical"
      ? "badge-critical"
      : signal.urgency === "high"
        ? "badge-high"
        : signal.urgency === "medium"
          ? "badge-medium"
          : "";

  return (
    <article
      className={`card ${onSelect ? "card-interactive" : ""}`}
      onClick={() => onSelect?.(signal)}
      role={onSelect ? "button" : undefined}
      tabIndex={onSelect ? 0 : undefined}
      onKeyDown={(e) => {
        if (onSelect && (e.key === "Enter" || e.key === " ")) {
          e.preventDefault();
          onSelect(signal);
        }
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}>
        <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", alignItems: "center" }}>
          <span className={`badge ${urgencyClass}`}>{signal.urgency.toUpperCase()}</span>
          <span className="badge">{signal.primary_category.replace(/_/g, " ")}</span>
          <span className="badge">{signal.organization_name || signal.organization_id}</span>
          <span className="badge mono">{signal.source_type}</span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <span className="mono" style={{ color: "var(--accent-bright)", fontWeight: 600 }}>
            Score {(signal.composite_score * 100).toFixed(0)}
          </span>
          <a
            href={signal.source_url}
            target="_blank"
            rel="noreferrer"
            onClick={(e) => e.stopPropagation()}
            style={{ display: "inline-flex", alignItems: "center", gap: "0.28rem", fontSize: "0.82rem" }}
          >
            Source <ExternalLink size={13} />
          </a>
        </div>
      </div>

      <h3 style={{ margin: "0.6rem 0 0.3rem 0", fontSize: "1.02rem", letterSpacing: "-0.015em" }}>
        {signal.title}
      </h3>

      {signal.summary_bullets.length > 0 && (
        <ul style={{ margin: "0.2rem 0 0.55rem 1.1rem", padding: 0, color: "var(--text-muted)", fontSize: "0.88rem" }}>
          {signal.summary_bullets.slice(0, 2).map((b, i) => (
            <li key={i}>{b}</li>
          ))}
        </ul>
      )}

      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem", flexWrap: "wrap", paddingTop: "0.45rem", borderTop: "1px solid var(--border)" }}>
        <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
          <strong>Next:</strong> {signal.next_action}
        </div>
        {onSelect && (
          <span style={{ display: "inline-flex", alignItems: "center", gap: "0.2rem", fontSize: "0.78rem", color: "var(--text-muted)" }}>
            Inspect <ChevronRight size={14} />
          </span>
        )}
      </div>
    </article>
  );
}
