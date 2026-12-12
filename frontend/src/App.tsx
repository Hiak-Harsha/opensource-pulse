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
  Search,
  Sun,
  Zap,
} from "lucide-react";
import { api } from "./services/api";
import type {
  DashboardStats,
  HealthResponse,
  Opportunity,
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
import { SignalInspectorDrawer } from "./components/SignalInspectorDrawer";
import { CommandPalette, type CommandItem } from "./components/CommandPalette";

type TabKey = "dashboard" | "signals" | "opportunities" | "orgs" | "digest" | "monitoring";

export function App() {
  const [tab, setTab] = useState<TabKey>("dashboard");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [sources, setSources] = useState<Source[]>([]);
  const [recentSignals, setRecentSignals] = useState<Signal[]>([]);
  const [topOpportunities, setTopOpportunities] = useState<Opportunity[]>([]);
  const [runs, setRuns] = useState<SyncRun[]>([]);
  const [selectedSignal, setSelectedSignal] = useState<Signal | null>(null);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
      } else if (e.key === "Escape") {
        setSelectedSignal(null);
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [h, s, o, src, sig, opp, r] = await Promise.all([
        api.getHealth(),
        api.getStats(),
        api.getOrganizations(),
        api.getSources(),
        api.getSignals({ limit: "10" }),
        api.getOpportunities({ limit: "6" }),
        api.getSyncRuns(),
      ]);
      setHealth(h);
      setStats(s);
      setOrgs(o);
      setSources(src);
      setRecentSignals(sig.items);
      setTopOpportunities(opp);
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

  const commands: CommandItem[] = [
    { id: "dashboard", label: "Go to Overview", hint: "Dashboard", action: () => setTab("dashboard") },
    { id: "signals", label: "Explore Signals", hint: "Filter & inspect", action: () => setTab("signals") },
    { id: "opportunities", label: "Explore Opportunities", hint: "Ranked tasks", action: () => setTab("opportunities") },
    { id: "orgs", label: "Manage Orgs & Sources", hint: "Connectors", action: () => setTab("orgs") },
    { id: "digest", label: "Open Intelligence Digest", hint: "Daily / Weekly", action: () => setTab("digest") },
    { id: "monitoring", label: "System Monitoring", hint: "Health & runs", action: () => setTab("monitoring") },
    { id: "sync", label: "Trigger Sync Now", hint: "Run ingestion", action: handleSyncNow },
    {
      id: "theme",
      label: `Switch to ${theme === "dark" ? "Light" : "Dark"} Mode`,
      hint: "Appearance",
      action: () => setTheme((t) => (t === "dark" ? "light" : "dark")),
    },
  ];

  return (
    <>
      <div className="ambient-bg" />
      <div className="app-shell">
        <aside className="sidebar">
          <div className="brand">
            <div className="brand-mark">
              <Zap size={16} />
            </div>
            <div>
              <div>OpenSource Pulse</div>
              <div className="mono" style={{ fontSize: "0.68rem", color: "var(--text-muted)", fontWeight: 500 }}>
                {health ? `v${health.version}` : "Intelligence"}
              </div>
            </div>
          </div>

          <div>
            <div className="nav-section-label">Intelligence</div>
            <nav className="nav-list" aria-label="Primary navigation">
              <button className={`nav-btn ${tab === "dashboard" ? "active" : ""}`} onClick={() => setTab("dashboard")}>
                <span className="nav-btn-inner"><LayoutDashboard size={15} /> Overview</span>
              </button>
              <button className={`nav-btn ${tab === "signals" ? "active" : ""}`} onClick={() => setTab("signals")}>
                <span className="nav-btn-inner"><Radio size={15} /> Signals</span>
                <span className="nav-count">{stats?.signals_discovered ?? 0}</span>
              </button>
              <button className={`nav-btn ${tab === "opportunities" ? "active" : ""}`} onClick={() => setTab("opportunities")}>
                <span className="nav-btn-inner"><Compass size={15} /> Opportunities</span>
                <span className="nav-count">{stats?.open_opportunities ?? 0}</span>
              </button>
              <button className={`nav-btn ${tab === "digest" ? "active" : ""}`} onClick={() => setTab("digest")}>
                <span className="nav-btn-inner"><FileText size={15} /> Digest</span>
              </button>
            </nav>
          </div>

          <div>
            <div className="nav-section-label">Infrastructure</div>
            <nav className="nav-list" aria-label="Infrastructure navigation">
              <button className={`nav-btn ${tab === "orgs" ? "active" : ""}`} onClick={() => setTab("orgs")}>
                <span className="nav-btn-inner"><Building2 size={15} /> Orgs &amp; Sources</span>
                <span className="nav-count">{stats?.active_sources ?? 0}</span>
              </button>
              <button className={`nav-btn ${tab === "monitoring" ? "active" : ""}`} onClick={() => setTab("monitoring")}>
                <span className="nav-btn-inner"><Activity size={15} /> Monitoring</span>
              </button>
            </nav>
          </div>

          <div className="sidebar-footer">
            <div style={{ display: "flex", alignItems: "center", gap: "0.45rem", marginBottom: "0.25rem", color: "var(--text)" }}>
              <span className={`dot ${health?.database === "healthy" ? "dot-ok" : "dot-danger"}`} />
              <strong>System {health?.status === "ok" ? "Operational" : "Checking"}</strong>
            </div>
            <div>{health?.connectors_registered.length ?? 0} connectors active</div>
          </div>
        </aside>

        <div className="main-area">
          <header className="topbar">
            <button className="cmd-trigger" onClick={() => setCmdOpen(true)}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
                <Search size={14} /> Quick jump or action...
              </span>
              <span className="kbd">⌘K</span>
            </button>

            <div style={{ display: "flex", gap: "0.55rem", alignItems: "center" }}>
              <button className="btn btn-primary" onClick={handleSyncNow} disabled={syncing}>
                <RefreshCw size={14} /> {syncing ? "Syncing..." : "Sync Now"}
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
                topOpportunities={topOpportunities}
                loading={loading}
                error={error}
                onSelectSignal={setSelectedSignal}
                onSyncNow={handleSyncNow}
                onNavigateOpportunities={() => setTab("opportunities")}
              />
            )}
            {tab === "signals" && (
              <SignalsPage organizations={orgs} onSelectSignal={setSelectedSignal} />
            )}
            {tab === "opportunities" && <OpportunitiesPage />}
            {tab === "orgs" && (
              <OrganizationsAndSourcesPage organizations={orgs} sources={sources} onRefresh={loadAll} />
            )}
            {tab === "digest" && <DigestPage />}
            {tab === "monitoring" && <MonitoringPage health={health} runs={runs} />}
          </main>
        </div>
      </div>

      <SignalInspectorDrawer signal={selectedSignal} onClose={() => setSelectedSignal(null)} />
      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} commands={commands} />
    </>
  );
}

export default App;
