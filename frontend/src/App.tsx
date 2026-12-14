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
  const [theme, setTheme] = useState<"light" | "dark">("light");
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
  const [toast, setToast] = useState<string | null>(null);

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? null : cur)), 3500);
  };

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
    if (typeof EventSource === "undefined") return;
    const es = new EventSource("/api/v1/stream");
    es.addEventListener("maintainer.decision_detected", (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent).data);
        notify(`Maintainer decision: ${data.title}`);
        loadAll();
      } catch {
        // ignore malformed SSE event
      }
    });
    es.addEventListener("sync.completed", (evt) => {
      try {
        const data = JSON.parse((evt as MessageEvent).data);
        if (data.items_discovered > 0 || data.items_changed > 0) {
          notify(`Live sync: ${data.items_discovered} new, ${data.items_changed} updated`);
          loadAll();
        }
      } catch {
        // ignore
      }
    });
    return () => es.close();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSyncNow = async () => {
    setSyncing(true);
    try {
      const run = await api.triggerSync();
      notify(`Sync ${run.status}: ${run.items_discovered} new, ${run.items_changed} updated.`);
      await loadAll();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Sync failed";
      setError(msg);
      notify(msg);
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
      label: `Switch to ${theme === "light" ? "Dark" : "Light"} Mode`,
      hint: "Appearance",
      action: () => setTheme((t) => (t === "light" ? "dark" : "light")),
    },
  ];

  return (
    <div className="app-shell">
      <header className="topbar">
        <div style={{ display: "flex", alignItems: "center", gap: "1.5rem", flexWrap: "wrap" }}>
          <div className="brand">
            <div className="brand-mark">
              <Zap size={15} />
            </div>
            <span>OpenSource Pulse</span>
          </div>

          <nav className="top-nav" aria-label="Primary navigation">
            <button className={`nav-pill ${tab === "dashboard" ? "active" : ""}`} onClick={() => setTab("dashboard")}>
              <LayoutDashboard size={14} /> Overview
            </button>
            <button className={`nav-pill ${tab === "signals" ? "active" : ""}`} onClick={() => setTab("signals")}>
              <Radio size={14} /> Signals <span className="nav-count">{stats?.signals_discovered ?? 0}</span>
            </button>
            <button className={`nav-pill ${tab === "opportunities" ? "active" : ""}`} onClick={() => setTab("opportunities")}>
              <Compass size={14} /> Opportunities <span className="nav-count">{stats?.open_opportunities ?? 0}</span>
            </button>
            <button className={`nav-pill ${tab === "orgs" ? "active" : ""}`} onClick={() => setTab("orgs")}>
              <Building2 size={14} /> Orgs &amp; Sources
            </button>
            <button className={`nav-pill ${tab === "digest" ? "active" : ""}`} onClick={() => setTab("digest")}>
              <FileText size={14} /> Digest
            </button>
            <button className={`nav-pill ${tab === "monitoring" ? "active" : ""}`} onClick={() => setTab("monitoring")}>
              <Activity size={14} /> Monitoring
            </button>
          </nav>
        </div>

        <div style={{ display: "flex", gap: "0.55rem", alignItems: "center" }}>
          <button className="cmd-trigger" onClick={() => setCmdOpen(true)}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.45rem" }}>
              <Search size={13} /> Jump or search...
            </span>
            <span className="kbd">⌘K</span>
          </button>
          <button className="btn btn-primary" onClick={handleSyncNow} disabled={syncing}>
            <RefreshCw size={14} /> {syncing ? "Syncing..." : "Sync Now"}
          </button>
          <button
            className="btn"
            aria-label="Toggle theme"
            onClick={() => setTheme((t) => (t === "light" ? "dark" : "light"))}
          >
            {theme === "light" ? <Moon size={15} /> : <Sun size={15} />}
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
          <OrganizationsAndSourcesPage
            organizations={orgs}
            sources={sources}
            onRefresh={() => {
              loadAll();
              notify("Configuration updated.");
            }}
          />
        )}
        {tab === "digest" && <DigestPage />}
        {tab === "monitoring" && <MonitoringPage health={health} runs={runs} />}
      </main>

      <SignalInspectorDrawer signal={selectedSignal} onClose={() => setSelectedSignal(null)} />
      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} commands={commands} />
      {toast && <div className="toast" role="status">{toast}</div>}
    </div>
  );
}

export default App;
