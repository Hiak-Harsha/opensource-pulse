import { useEffect, useState } from "react";
import {
  Activity,
  Building2,
  Compass,
  FileText,
  LayoutDashboard,
  Moon,
  Radio,
  RefreshCw,
  Sun,
} from "lucide-react";
import { api } from "./services/api";
import type {
  DashboardStats,
  HealthResponse,
  Organization,
  Signal,
  Source,
  SyncRun,
} from "./types/api";
import { DashboardPage } from "./pages/DashboardPage";
import { SignalsPage } from "./pages/SignalsPage";
import { OpportunitiesPage } from "./pages/OpportunitiesPage";
import { OrganizationsAndSourcesPage } from "./pages/OrganizationsAndSourcesPage";
import { DigestPage } from "./pages/DigestPage";
import { MonitoringPage } from "./pages/MonitoringPage";

type TabKey = "dashboard" | "signals" | "opportunities" | "orgs" | "digest" | "monitoring";

export function App() {
  const [tab, setTab] = useState<TabKey>("dashboard");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [recentSignals, setRecentSignals] = useState<Signal[]>([]);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, s, o, src, sig, r] = await Promise.all([
        api.getHealth(),
        api.getStats(),
        api.getOrganizations(),
        api.getSources(),
        api.getSignals({ limit: "10" }),
        api.getSyncRuns(),
      ]);
      setHealth(h);
      setStats(s);
      setOrgs(o);
      setSources(src);
      setRecentSignals(sig.items);
      setRuns(r);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to OpenSource Pulse API");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSyncNow = async () => {
    setSyncing(true);
    try {
      await api.triggerSync();
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sync failed");
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <Radio size={20} />
          <span>OpenSource Pulse</span>
        </div>
        <nav className="nav-list" aria-label="Primary navigation">
          <button className={`nav-btn ${tab === "dashboard" ? "active" : ""}`} onClick={() => setTab("dashboard")}>
            <LayoutDashboard size={16} /> Dashboard
          </button>
          <button className={`nav-btn ${tab === "signals" ? "active" : ""}`} onClick={() => setTab("signals")}>
            <Radio size={16} /> Signal Explorer
          </button>
          <button className={`nav-btn ${tab === "opportunities" ? "active" : ""}`} onClick={() => setTab("opportunities")}>
            <Compass size={16} /> Opportunities
          </button>
          <button className={`nav-btn ${tab === "orgs" ? "active" : ""}`} onClick={() => setTab("orgs")}>
            <Building2 size={16} /> Orgs &amp; Sources
          </button>
          <button className={`nav-btn ${tab === "digest" ? "active" : ""}`} onClick={() => setTab("digest")}>
            <FileText size={16} /> Digest
          </button>
          <button className={`nav-btn ${tab === "monitoring" ? "active" : ""}`} onClick={() => setTab("monitoring")}>
            <Activity size={16} /> Monitoring
          </button>
        </nav>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div>
            <strong style={{ fontSize: "1.05rem" }}>Open Source Community Intelligence</strong>
            {health && (
              <span className="mono" style={{ marginLeft: "0.75rem", color: "var(--text-muted)" }}>
                v{health.version}
              </span>
            )}
          </div>
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
            <button className="btn btn-primary" onClick={handleSyncNow} disabled={syncing}>
              <RefreshCw size={15} /> {syncing ? "Syncing..." : "Sync Now"}
            </button>
            <button
              className="btn"
              aria-label="Toggle theme"
              onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            >
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            </button>
          </div>
        </header>

        <main className="content">
          {tab === "dashboard" && (
            <DashboardPage
              stats={stats}
              health={health}
              recentSignals={recentSignals}
              loading={loading}
              error={error}
            />
          )}
          {tab === "signals" && <SignalsPage organizations={orgs} />}
          {tab === "opportunities" && <OpportunitiesPage />}
          {tab === "orgs" && (
            <OrganizationsAndSourcesPage organizations={orgs} sources={sources} onRefresh={loadAll} />
          )}
          {tab === "digest" && <DigestPage />}
          {tab === "monitoring" && <MonitoringPage health={health} runs={runs} />}
        </main>
      </div>
    </div>
  );
}

export default App;
