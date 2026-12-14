import { useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "../services/api";
import type { Organization, Source } from "../types/api";

interface Props {
  organizations: Organization[];
  sources: Source[];
  onRefresh: () => void;
}

export function OrganizationsAndSourcesPage({ organizations, sources, onRefresh }: Props) {
  const [modalMode, setModalMode] = useState<"org" | "source" | null>(null);
  const [orgId, setOrgId] = useState("");
  const [orgName, setOrgName] = useState("");
  const [orgWebsite, setOrgWebsite] = useState("");
  const [srcOrgId, setSrcOrgId] = useState("");
  const [srcName, setSrcName] = useState("");
  const [srcType, setSrcType] = useState("github_pull_requests");
  const [srcTarget, setSrcTarget] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const handleAddOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    try {
      await api.createOrganization({
        id: orgId.trim().toLowerCase(),
        name: orgName.trim(),
        website: orgWebsite.trim() || undefined,
        tags: ["oss"],
      });
      setOrgId("");
      setOrgName("");
      setOrgWebsite("");
      setModalMode(null);
      onRefresh();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to create organization");
    }
  };

  const handleAddSource = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg(null);
    const config_json =
      srcType === "discourse"
        ? { base_url: srcTarget.trim() }
        : srcType === "pypi_releases"
          ? { package: srcTarget.trim() }
          : srcType === "web_feed" || srcType === "gsoc_announcements"
            ? { url: srcTarget.trim() }
            : { repository: srcTarget.trim() };
    try {
      await api.createSource({
        organization_id: srcOrgId || organizations[0]?.id || "",
        name: srcName.trim(),
        source_type: srcType,
        config_json,
        polling_interval: 600,
      });
      setSrcName("");
      setSrcTarget("");
      setModalMode(null);
      onRefresh();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to create source");
    }
  };

  return (
    <div className="list-stack">
      <div className="hero-header">
        <div>
          <h1 className="page-title">Organizations &amp; Sources</h1>
          <p className="page-subtitle">
            Configure monitored open-source communities, GitHub repositories, and official feeds.
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button className="btn" onClick={() => setModalMode("org")}>
            <Plus size={14} /> Add Organization
          </button>
          <button className="btn btn-primary" onClick={() => setModalMode("source")} disabled={organizations.length === 0}>
            <Plus size={14} /> Add Source
          </button>
        </div>
      </div>

      {statusMsg && <div className="card">{statusMsg}</div>}

      <h2 style={{ fontFamily: "var(--font-serif)", fontSize: "1.25rem", margin: "0.25rem 0" }}>
        Monitored Organizations ({organizations.length})
      </h2>
      <div className="grid-cards">
        {organizations.map((o) => (
          <div key={o.id} className="card">
            <h3 style={{ margin: "0 0 0.25rem 0" }}>{o.name}</h3>
            <p className="mono" style={{ color: "var(--text-muted)", margin: "0 0 0.65rem 0" }}>{o.id}</p>
            <div style={{ display: "flex", gap: "0.4rem", flexWrap: "wrap" }}>
              <span className="badge">{o.sources_count} sources</span>
              <span className="badge">{o.signals_count} signals</span>
              <span className="badge">{o.opportunities_count} opps</span>
            </div>
          </div>
        ))}
      </div>

      <h2 style={{ fontFamily: "var(--font-serif)", fontSize: "1.25rem", margin: "0.5rem 0 0.25rem" }}>
        Configured Sources ({sources.length})
      </h2>
      <div className="list-stack">
        {sources.map((s) => (
          <div key={s.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
            <div>
              <strong>{s.name}</strong> <span className="badge mono">{s.source_type}</span>{" "}
              <span className={`badge ${s.sync_state?.consecutive_failures ? "badge-critical" : "badge-ok"}`}>
                {s.sync_state?.consecutive_failures ? `${s.sync_state.consecutive_failures} failures` : "healthy"}
              </span>
              {s.sync_state?.error_details && (
                <div style={{ color: "var(--danger)", fontSize: "0.82rem", marginTop: "0.25rem" }}>
                  {s.sync_state.error_details}
                </div>
              )}
            </div>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                className="btn"
                onClick={async () => {
                  const res = await api.validateSource(s.id);
                  setStatusMsg(`${s.name}: ${res.healthy ? "Healthy" : "Failed"} (${res.message})`);
                }}
              >
                Validate
              </button>
              <button
                className="btn"
                onClick={async () => {
                  await api.toggleSource(s.id, !s.enabled);
                  onRefresh();
                }}
              >
                {s.enabled ? "Disable" : "Enable"}
              </button>
            </div>
          </div>
        ))}
      </div>

      {modalMode && (
        <div className="modal-backdrop" onClick={() => setModalMode(null)} role="dialog" aria-modal="true">
          <div className="modal-panel" style={{ padding: "1.5rem" }} onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
              <h3 style={{ margin: 0, fontFamily: "var(--font-serif)", fontSize: "1.3rem" }}>
                {modalMode === "org" ? "Add Organization" : "Add Source"}
              </h3>
              <button className="btn" onClick={() => setModalMode(null)} aria-label="Close modal">
                <X size={15} />
              </button>
            </div>

            {modalMode === "org" ? (
              <form onSubmit={handleAddOrg} className="list-stack">
                <input className="input" placeholder="slug-id (e.g. sympy)" value={orgId} onChange={(e) => setOrgId(e.target.value)} required />
                <input className="input" placeholder="Display Name" value={orgName} onChange={(e) => setOrgName(e.target.value)} required />
                <input className="input" placeholder="https://example.org" value={orgWebsite} onChange={(e) => setOrgWebsite(e.target.value)} />
                <button className="btn btn-primary" type="submit">Create Organization</button>
              </form>
            ) : (
              <form onSubmit={handleAddSource} className="list-stack">
                <select className="select" value={srcOrgId || organizations[0]?.id || ""} onChange={(e) => setSrcOrgId(e.target.value)}>
                  {organizations.map((o) => (
                    <option key={o.id} value={o.id}>{o.name}</option>
                  ))}
                </select>
                <input className="input" placeholder="Source Name" value={srcName} onChange={(e) => setSrcName(e.target.value)} required />
                <select className="select" value={srcType} onChange={(e) => setSrcType(e.target.value)}>
                  <option value="github_pull_requests">github_pull_requests</option>
                  <option value="github_repo_activity">github_repo_activity</option>
                  <option value="github_security_advisories">github_security_advisories</option>
                  <option value="github_releases">github_releases</option>
                  <option value="github_issues">github_issues</option>
                  <option value="github_discussions">github_discussions</option>
                  <option value="pypi_releases">pypi_releases</option>
                  <option value="discourse">discourse</option>
                  <option value="web_feed">web_feed</option>
                  <option value="gsoc_announcements">gsoc_announcements</option>
                </select>
                <input
                  className="input"
                  placeholder={
                    srcType === "discourse"
                      ? "https://discuss.python.org"
                      : srcType === "pypi_releases"
                        ? "fastapi"
                        : srcType.includes("github")
                          ? "owner/repo"
                          : "https://example.org/feed.xml"
                  }
                  value={srcTarget}
                  onChange={(e) => setSrcTarget(e.target.value)}
                  required
                />
                <button className="btn btn-primary" type="submit">Add Source</button>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
