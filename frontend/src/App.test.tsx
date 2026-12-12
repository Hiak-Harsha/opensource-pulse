import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App";

describe("OpenSource Pulse Dashboard", () => {
  it("renders dashboard metrics, signals, and opens signal inspector drawer", async () => {
    const mockFetch = vi.fn((url: string) => {
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              version: "0.1.0",
              environment: "test",
              database: "healthy",
              scheduler: "running",
              ai_provider: "ollama:llama3.2:latest",
              ai_available: true,
              connectors_registered: ["discourse", "github_releases"],
              last_successful_sync_at: null,
            })
          )
        );
      }
      if (url.endsWith("/dashboard/stats")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              organizations_monitored: 2,
              active_sources: 4,
              failing_sources: 0,
              signals_discovered: 1,
              high_priority_signals: 1,
              open_opportunities: 1,
              latest_sync: null,
            })
          )
        );
      }
      if (url.includes("/signals")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: 1,
                  event_id: 1,
                  external_item_id: "1",
                  organization_id: "sympy",
                  organization_name: "SymPy",
                  source_id: 1,
                  source_type: "discourse",
                  title: "GSoC 2027 Mentor Call",
                  source_url: "https://sympy.org/gsoc",
                  primary_category: "gsoc_2027",
                  categories: ["gsoc_2027"],
                  urgency: "high",
                  relevance_score: 0.9,
                  confidence: 0.85,
                  actionability_score: 0.9,
                  composite_score: 0.88,
                  score_breakdown: { relevance: 0.9, urgency: 0.82 },
                  summary_bullets: ["Mentors needed for GSoC 2027"],
                  next_action: "Review mentor guide",
                  required_skills: ["Python"],
                  deadline: null,
                  evidence: ["Matched GSoC 2027"],
                  reasoning_summary: "Official mentor invitation",
                  processing_mode: "ai",
                  ai_provider: "ollama",
                  status: "active",
                  published_at: null,
                  discovered_at: "2026-12-12T10:00:00Z",
                },
              ],
              next_cursor: null,
              total_matching: 1,
            })
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify([])));
    });

    vi.stubGlobal("fetch", mockFetch);

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("GSoC 2027 Mentor Call")).toBeInTheDocument();
    });
    expect(screen.getByText("Sync Now")).toBeInTheDocument();

    // Click signal card to open Signal Inspector Drawer
    fireEvent.click(screen.getByText("GSoC 2027 Mentor Call"));
    await waitFor(() => {
      expect(screen.getByText("Explainable Score Breakdown")).toBeInTheDocument();
    });
  });
});
