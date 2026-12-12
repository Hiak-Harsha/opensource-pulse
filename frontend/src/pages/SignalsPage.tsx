import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { Organization, Signal } from "../types/api";
import { SignalCard } from "../components/SignalCard";

interface Props {
  organizations: Organization[];
  onSelectSignal: (signal: Signal) => void;
}

export function SignalsPage({ organizations, onSelectSignal }: Props) {
  const [signals, setSignals] = useState<Signal[]>([]);
  const [total, setTotal] = useState(0);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [org, setOrg] = useState("");
  const [urgency, setUrgency] = useState("");
  const [category, setCategory] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadSignals = async (cursor?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getSignals({
        search: search || undefined,
        org: org || undefined,
        urgency: urgency || undefined,
        category: category || undefined,
        cursor,
        limit: "20",
      });
      setSignals((prev) => (cursor ? [...prev, ...res.items] : res.items));
      setNextCursor(res.next_cursor);
      setTotal(res.total_matching);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load signals");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSignals();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [org, urgency, category]);

  return (
    <div>
      <div className="hero-header">
        <div>
          <h1 className="page-title">Signal Explorer</h1>
          <p className="page-subtitle">Filter, search, and inspect community events with full provenance.</p>
        </div>
        <span className="mono" style={{ color: "var(--text-muted)" }}>
          {signals.length} of {total} signals
        </span>
      </div>

      <div className="filter-bar">
        <input
          className="input"
          placeholder="Search titles and bodies..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && loadSignals()}
          style={{ flex: 1, minWidth: "220px" }}
        />
        <select className="select" value={org} onChange={(e) => setOrg(e.target.value)}>
          <option value="">All organizations</option>
          {organizations.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </select>
        <select className="select" value={urgency} onChange={(e) => setUrgency(e.target.value)}>
          <option value="">All urgencies</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          <option value="gsoc_2027">GSoC 2027</option>
          <option value="maintainer_decision">Maintainer Decision</option>
          <option value="pr_review_needed">PR Review Needed</option>
          <option value="mentor_call">Mentor Call</option>
          <option value="newcomer_task">Newcomer Task</option>
          <option value="contribution_opportunity">Contribution Opportunity</option>
          <option value="policy_update">Policy Update</option>
          <option value="release_triage">Release Triage</option>
          <option value="security_advisory">Security Advisory</option>
        </select>
        <button className="btn btn-primary" onClick={() => loadSignals()}>
          Apply
        </button>
      </div>

      {error && <div className="error-state">{error}</div>}
      {loading && signals.length === 0 ? (
        <div className="list-stack">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      ) : signals.length === 0 ? (
        <div className="empty-state">No signals match your current filters.</div>
      ) : (
        <div className="list-stack">
          {signals.map((sig) => (
            <SignalCard key={sig.id} signal={sig} onSelect={onSelectSignal} />
          ))}
        </div>
      )}
      {nextCursor && (
        <div style={{ marginTop: "1rem", textAlign: "center" }}>
          <button className="btn" onClick={() => loadSignals(nextCursor)} disabled={loading}>
            Load more
          </button>
        </div>
      )}
    </div>
  );
}
