import type { DashboardStats, HealthResponse, Signal } from "../types/api";
import { SignalCard } from "../components/SignalCard";

interface Props {
  stats: DashboardStats | null;
  health: HealthResponse | null;
  recentSignals: Signal[];
  loading: boolean;
  error: string | null;
}

export function DashboardPage({ stats, health, recentSignals, loading, error }: Props) {
  if (loading) return <div className="empty-state">Loading intelligence overview...</div>;
  if (error) return <div className="error-state">Failed to load dashboard: {error}</div>;

  return (
    <div>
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
          <p className="card-value">{stats?.high_priority_signals ?? 0}</p>
        </div>
        <div className="card">
          <p className="card-title">Open Opportunities</p>
          <p className="card-value">{stats?.open_opportunities ?? 0}</p>
        </div>
        <div className="card">
          <p className="card-title">AI Provider</p>
          <p style={{ margin: 0, fontWeight: 600 }}>{health?.ai_provider ?? "unknown"}</p>
          <span className={`badge ${health?.ai_available ? "badge-ok" : "badge-high"}`} style={{ marginTop: "0.4rem" }}>
            {health?.ai_available ? "Online" : "Fallback Active"}
          </span>
        </div>
      </div>

      <h2 style={{ fontSize: "1.1rem", marginBottom: "0.75rem" }}>Latest High-Signal Intelligence</h2>
      {recentSignals.length === 0 ? (
        <div className="empty-state">
          No signals discovered yet. Add an organization &amp; source, then run Sync Now.
        </div>
      ) : (
        <div className="list-stack">
          {recentSignals.map((sig) => (
            <SignalCard key={sig.id} signal={sig} />
          ))}
        </div>
      )}
    </div>
  );
}
