import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { DigestResponse } from "../types/api";
import { SignalCard } from "../components/SignalCard";

export function DigestPage() {
  const [period, setPeriod] = useState<"daily" | "weekly">("daily");
  const [digest, setDigest] = useState<DigestResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    api
      .getDigest(period)
      .then(setDigest)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load digest"))
      .finally(() => setLoading(false));
  }, [period]);

  return (
    <div>
      <div className="filter-bar">
        <button className={`btn ${period === "daily" ? "btn-primary" : ""}`} onClick={() => setPeriod("daily")}>
          Daily Digest
        </button>
        <button className={`btn ${period === "weekly" ? "btn-primary" : ""}`} onClick={() => setPeriod("weekly")}>
          Weekly Digest
        </button>
      </div>

      {loading && <div className="empty-state">Generating {period} digest...</div>}
      {error && <div className="error-state">{error}</div>}
      {!loading && digest && (
        <div className="list-stack">
          <div className="grid-cards">
            <div className="card">
              <p className="card-title">Total Signals ({digest.period})</p>
              <p className="card-value">{digest.total_signals}</p>
            </div>
            <div className="card">
              <p className="card-title">High Priority</p>
              <p className="card-value">{digest.high_priority_count}</p>
            </div>
            <div className="card">
              <p className="card-title">Top Opportunities</p>
              <p className="card-value">{digest.top_opportunities.length}</p>
            </div>
          </div>

          <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Important Developments</h2>
          {digest.important_developments.length === 0 ? (
            <div className="empty-state">No high-priority developments in this window.</div>
          ) : (
            digest.important_developments.map((s) => <SignalCard key={s.id} signal={s} />)
          )}
        </div>
      )}
    </div>
  );
}
