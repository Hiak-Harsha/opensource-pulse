import { useEffect, useState } from "react";
import { ExternalLink, RotateCcw } from "lucide-react";
import { api } from "../services/api";
import type { Opportunity } from "../types/api";

export function OpportunitiesPage() {
  const [items, setItems] = useState<Opportunity[]>([]);
  const [difficulty, setDifficulty] = useState("");
  const [skills, setSkills] = useState("");
  const [debouncedSkills, setDebouncedSkills] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSkills(skills), 280);
    return () => clearTimeout(t);
  }, [skills]);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getOpportunities({
        difficulty: difficulty || undefined,
        skills: debouncedSkills || undefined,
      });
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load opportunities");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [difficulty, debouncedSkills]);

  return (
    <div>
      <div className="hero-header">
        <div>
          <h1 className="page-title">Contributor Opportunities</h1>
          <p className="page-subtitle">
            Actionable newcomer tasks, PR reviews, and GSoC calls ranked by fit and urgency.
          </p>
        </div>
        <span className="mono" style={{ color: "var(--text-muted)" }}>
          {items.length} opportunities
        </span>
      </div>

      <div className="filter-bar">
        <input
          className="input"
          placeholder="Match your skills (e.g. Python, TypeScript, Docker)..."
          value={skills}
          onChange={(e) => setSkills(e.target.value)}
          style={{ flex: 1, minWidth: "240px" }}
        />
        <select className="select" value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
          <option value="">All difficulties</option>
          <option value="beginner">Beginner</option>
          <option value="medium">Medium</option>
          <option value="advanced">Advanced</option>
        </select>
        {(difficulty || skills) && (
          <button
            className="btn"
            onClick={() => {
              setDifficulty("");
              setSkills("");
              setDebouncedSkills("");
            }}
          >
            <RotateCcw size={14} /> Reset
          </button>
        )}
      </div>

      {loading && (
        <div className="list-stack">
          <div className="skeleton" />
          <div className="skeleton" />
        </div>
      )}
      {error && <div className="error-state">{error}</div>}
      {!loading && !error && items.length === 0 && (
        <div className="empty-state">No open opportunities match your filters.</div>
      )}

      <div className="list-stack">
        {items.map((o) => (
          <article key={o.id} className="card">
            <div style={{ display: "flex", justifyContent: "space-between", gap: "0.75rem", flexWrap: "wrap" }}>
              <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                <span className="badge badge-ok">{o.status}</span>
                <span className="badge">{o.difficulty_estimate}</span>
                <span className="badge">{o.organization_name || o.organization_id}</span>
                <span className="badge mono">score {(o.composite_score * 100).toFixed(0)}%</span>
                {o.score_breakdown.skill_match !== undefined && (
                  <span className="badge badge-medium mono">
                    skill match {(o.score_breakdown.skill_match * 100).toFixed(0)}%
                  </span>
                )}
              </div>
              <a href={o.source_url} target="_blank" rel="noreferrer" style={{ display: "inline-flex", alignItems: "center", gap: "0.3rem" }}>
                Open Source <ExternalLink size={14} />
              </a>
            </div>
            <h3 style={{ margin: "0.65rem 0 0.35rem 0" }}>{o.title}</h3>
            <p style={{ margin: "0 0 0.5rem 0", color: "var(--text-muted)", fontSize: "0.9rem" }}>{o.description}</p>
            <div style={{ fontSize: "0.88rem" }}>
              <strong>Recommended action:</strong> {o.recommended_action}
            </div>
            {o.required_skills.length > 0 && (
              <div style={{ marginTop: "0.55rem", display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                {o.required_skills.map((s) => (
                  <span key={s} className="badge">{s}</span>
                ))}
              </div>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
