import { ArrowUpRight, RefreshCw, Sparkles } from "lucide-react";
import type { DashboardStats, HealthResponse, Opportunity, Signal } from "../types/api";
import { SignalCard } from "../components/SignalCard";

interface Props {
  stats: DashboardStats | null;
  health: HealthResponse | null;
  recentSignals: Signal[];
  topOpportunities: Opportunity[];
  loading: boolean;
  error: string | null;
  onSelectSignal: (signal: Signal) => void;
  onSyncNow: () => void;
  onNavigateOpportunities: () => void;
}

export function DashboardPage({
  stats,
  health,
  recentSignals,
  topOpportunities,
  loading,
  error,
  onSelectSignal,
  onSyncNow,
  onNavigateOpportunities,
}: Props) {
  if (loading) {
    return (
      <div className="list-stack">
        <div className="grid-cards">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="skeleton" style={{ height: "96px" }} />
          ))}
        </div>
        <div className="skeleton" />
        <div className="skeleton" />
      </div>
    );
  }
  if (error) return <div className="error-state">Failed to load dashboard: {error}</div>;

  return (
    <div>
      <div className="hero-header">
        <div>
          <h1 className="page-title">Community Intelligence</h1>
          <p className="page-subtitle">
            Real-time signals, change detection, and ranked contributor opportunities across monitored ecosystems.
          </p>
        </div>
        <div className="telemetry-pill">
          <span className={`dot ${health?.ai_available ? "dot-ok" : "dot-warn"}`} />
          <span>{health?.ai_provider ?? "AI"}</span>
          <span style={{ color: "var(--text-muted)" }}>·</span>
          <span>Scheduler: {health?.scheduler ?? "unknown"}</span>
        </div>
      </div>

      <div className="grid-cards">
        <div className="card">
          <p className="card-title">Organizations</p>
          <p className="card-value">{stats?.organizations_monitored ?? 0}</p>
        </div>
        <div className="card">
          <p className="card-title">Active Sources</p>
          <p className="card-value">{stats?.active_sources ?? 0}</p>
        </div>
        <div className="card">
          <p className="card-title">Signals Discovered</p>
          <p className="card-value">{stats?.signals_discovered ?? 0}</p>
        </div>
        <div className="card">
          <p className="card-title">High Priority</p>
          <p className="card-value" style={{ color: "var(--warning)" }}>
            {stats?.high_priority_signals ?? 0}
          </p>
        </div>
        <div className="card">
          <p className="card-title">Open Opportunities</p>
          <p className="card-value" style={{ color: "var(--success)" }}>
            {stats?.open_opportunities ?? 0}
          </p>
        </div>
      </div>

      <div className="split-grid">
        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
            <h2 style={{ fontSize: "1.05rem", margin: 0, letterSpacing: "-0.015em" }}>
              Latest High-Signal Feed
            </h2>
            <span className="mono" style={{ color: "var(--text-muted)" }}>
              Click any signal to inspect
            </span>
          </div>
          {recentSignals.length === 0 ? (
            <div className="empty-state">
              <Sparkles size={24} style={{ marginBottom: "0.5rem", opacity: 0.7 }} />
              <p style={{ margin: "0 0 0.85rem 0" }}>
                No signals discovered yet. Trigger a sync to fetch live community activity.
              </p>
              <button className="btn btn-primary" onClick={onSyncNow}>
                <RefreshCw size={14} /> Run Initial Sync
              </button>
            </div>
          ) : (
            <div className="list-stack">
              {recentSignals.map((sig) => (
                <SignalCard key={sig.id} signal={sig} onSelect={onSelectSignal} />
              ))}
            </div>
          )}
        </div>

        <div>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
            <h2 style={{ fontSize: "1.05rem", margin: 0, letterSpacing: "-0.015em" }}>
              Top Ranked Opportunities
            </h2>
            <button className="btn" style={{ padding: "0.25rem 0.6rem", fontSize: "0.78rem" }} onClick={onNavigateOpportunities}>
              View all <ArrowUpRight size={13} />
            </button>
          </div>
          {topOpportunities.length === 0 ? (
            <div className="empty-state">No open opportunities extracted yet.</div>
          ) : (
            <div className="list-stack">
              {topOpportunities.slice(0, 5).map((opp) => (
                <a key={opp.id} href={opp.source_url} target="_blank" rel="noreferrer" className="card card-interactive" style={{ display: "block", color: "inherit", textDecoration: "none" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem", marginBottom: "0.4rem" }}>
                    <span className="badge badge-ok">{opp.difficulty_estimate}</span>
                    <span className="mono" style={{ color: "var(--accent-bright)", fontWeight: 600 }}>
                      {(opp.composite_score * 100).toFixed(0)}% match
                    </span>
                  </div>
                  <div style={{ fontWeight: 600, fontSize: "0.94rem", marginBottom: "0.25rem" }}>{opp.title}</div>
                  <div style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                    {opp.organization_name || opp.organization_id} · {opp.recommended_action}
                  </div>
                </a>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
