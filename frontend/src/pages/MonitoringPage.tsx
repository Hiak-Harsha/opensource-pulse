import type { HealthResponse, SyncRun } from "../types/api";

interface Props {
  health: HealthResponse | null;
  runs: SyncRun[];
}

export function MonitoringPage({ health, runs }: Props) {
  return (
    <div className="list-stack">
      <div className="grid-cards">
        <div className="card">
          <p className="card-title">Database</p>
          <p className="card-value" style={{ fontSize: "1.2rem" }}>{health?.database ?? "unknown"}</p>
        </div>
        <div className="card">
          <p className="card-title">Scheduler</p>
          <p className="card-value" style={{ fontSize: "1.2rem" }}>{health?.scheduler ?? "unknown"}</p>
        </div>
        <div className="card">
          <p className="card-title">AI Provider</p>
          <p style={{ margin: 0, fontWeight: 600 }}>{health?.ai_provider ?? "unknown"}</p>
          <span className={`badge ${health?.ai_available ? "badge-ok" : "badge-high"}`} style={{ marginTop: "0.35rem" }}>
            {health?.ai_available ? "Reachable" : "Unavailable (Fallback Active)"}
          </span>
        </div>
        <div className="card">
          <p className="card-title">Registered Connectors</p>
          <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
            {(health?.connectors_registered ?? []).map((c) => (
              <span key={c} className="badge mono">{c}</span>
            ))}
          </div>
        </div>
      </div>

      <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Recent Synchronization Runs</h2>
      {runs.length === 0 ? (
        <div className="empty-state">No synchronization runs recorded yet.</div>
      ) : (
        <div className="list-stack">
          {runs.map((r) => (
            <div key={r.id} className="card">
              <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                <div>
                  <span className={`badge ${r.status === "completed" ? "badge-ok" : r.status === "partial_failure" ? "badge-high" : "badge-critical"}`}>
                    {r.status}
                  </span>{" "}
                  <span className="mono">{r.trigger_type}</span> ({r.scope_type})
                </div>
                <span className="mono" style={{ color: "var(--text-muted)" }}>
                  {r.duration_ms != null ? `${r.duration_ms}ms` : "running"}
                </span>
              </div>
              <div style={{ marginTop: "0.5rem", fontSize: "0.86rem", color: "var(--text-muted)" }}>
                Sources: {r.sources_succeeded}/{r.sources_total} succeeded · Discovered: {r.items_discovered} · Changed: {r.items_changed} · Ignored: {r.items_ignored}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
