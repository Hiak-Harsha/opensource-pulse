import { useEffect, useState } from "react";
import { RotateCcw, X } from "lucide-react";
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
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [org, setOrg] = useState("");
  const [urgency, setUrgency] = useState("");
  const [category, setCategory] = useState("");
  const [sourceType, setSourceType] = useState("");
  const [sort, setSort] = useState<"newest" | "score">("score");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search), 280);
    return () => clearTimeout(t);
  }, [search]);

  const loadSignals = async (cursor?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getSignals({
        search: debouncedSearch || undefined,
        org: org || undefined,
        urgency: urgency || undefined,
        category: category || undefined,
        source_type: sourceType || undefined,
        sort,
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
  }, [debouncedSearch, org, urgency, category, sourceType, sort]);

  const hasFilters = Boolean(search || org || urgency || category || sourceType);

  const resetFilters = () => {
    setSearch("");
    setDebouncedSearch("");
    setOrg("");
    setUrgency("");
    setCategory("");
    setSourceType("");
  };

  return (
    <div>
      <div className="hero-header">
        <div>
          <h1 className="page-title">Signal Explorer</h1>
          <p className="page-subtitle">
            Instant multi-facet filtering across PRs, maintainer decisions, issues, releases, and discussions.
          </p>
        </div>
        <span className="mono" style={{ color: "var(--text-muted)" }}>
          Showing {signals.length} of {total} signals
        </span>
      </div>

      <div className="filter-bar">
        <input
          className="input"
          placeholder="Search titles, bodies, skills, or actions..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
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
        <select className="select" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          <option value="maintainer_decision">Maintainer Decision</option>
          <option value="pr_review_needed">PR Review Needed</option>
          <option value="gsoc_2027">GSoC 2027</option>
          <option value="mentor_call">Mentor Call</option>
          <option value="newcomer_task">Newcomer Task</option>
          <option value="contribution_opportunity">Contribution Opportunity</option>
          <option value="policy_update">Policy Update</option>
          <option value="release_triage">Release Triage</option>
          <option value="security_advisory">Security Advisory</option>
          <option value="project_announcement">Project Announcement</option>
        </select>
        <select className="select" value={urgency} onChange={(e) => setUrgency(e.target.value)}>
          <option value="">All urgencies</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <select className="select" value={sourceType} onChange={(e) => setSourceType(e.target.value)}>
          <option value="">All sources</option>
          <option value="github_pull_requests">GitHub PRs</option>
          <option value="github_repo_activity">GitHub Activity</option>
          <option value="github_issues">GitHub Issues</option>
          <option value="github_releases">GitHub Releases</option>
          <option value="github_discussions">GitHub Discussions</option>
          <option value="discourse">Discourse</option>
          <option value="web_feed">Web Feed</option>
        </select>
        <select className="select" value={sort} onChange={(e) => setSort(e.target.value as "newest" | "score")}>
          <option value="score">Sort: Highest Score</option>
          <option value="newest">Sort: Newest</option>
        </select>
        {hasFilters && (
          <button className="btn" onClick={resetFilters} title="Reset all filters">
            <RotateCcw size={14} /> Reset
          </button>
        )}
      </div>

      {hasFilters && (
        <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap", marginBottom: "1rem" }}>
          {org && (
            <button className="badge" style={{ cursor: "pointer" }} onClick={() => setOrg("")}>
              Org: {org} <X size={11} />
            </button>
          )}
          {category && (
            <button className="badge" style={{ cursor: "pointer" }} onClick={() => setCategory("")}>
              Category: {category} <X size={11} />
            </button>
          )}
          {urgency && (
            <button className="badge" style={{ cursor: "pointer" }} onClick={() => setUrgency("")}>
              Urgency: {urgency} <X size={11} />
            </button>
          )}
          {sourceType && (
            <button className="badge" style={{ cursor: "pointer" }} onClick={() => setSourceType("")}>
              Source: {sourceType} <X size={11} />
            </button>
          )}
          {debouncedSearch && (
            <button className="badge" style={{ cursor: "pointer" }} onClick={() => setSearch("")}>
              Query: "{debouncedSearch}" <X size={11} />
            </button>
          )}
        </div>
      )}

      {error && <div className="error-state">{error}</div>}
      {loading && signals.length === 0 ? (
        <div className="list-stack">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      ) : signals.length === 0 ? (
        <div className="empty-state">
          <p style={{ margin: "0 0 0.75rem 0" }}>No signals match your current filters.</p>
          {hasFilters && (
            <button className="btn" onClick={resetFilters}>
              Clear filters
            </button>
          )}
        </div>
      ) : (
        <div className="list-stack">
          {signals.map((sig) => (
            <SignalCard key={sig.id} signal={sig} onSelect={onSelectSignal} />
          ))}
        </div>
      )}
      {nextCursor && (
        <div style={{ marginTop: "1.25rem", textAlign: "center" }}>
          <button className="btn" onClick={() => loadSignals(nextCursor)} disabled={loading}>
            Load more
          </button>
        </div>
      )}
    </div>
  );
}
