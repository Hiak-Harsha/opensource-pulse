export interface HealthResponse {
  status: string;
  version: string;
  environment: string;
  database: string;
  scheduler: string;
  ai_provider: string;
  ai_available: boolean;
  connectors_registered: string[];
  last_successful_sync_at: string | null;
}

export interface SyncRun {
  id: string;
  trigger_type: string;
  scope_type: string;
  scope_id: string | null;
  status: string;
  sources_total: number;
  sources_succeeded: number;
  sources_failed: number;
  items_discovered: number;
  items_changed: number;
  items_ignored: number;
  error_summary: Array<{ source_id: number; source_name: string; error: string }>;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
}

export interface DashboardStats {
  organizations_monitored: number;
  active_sources: number;
  failing_sources: number;
  signals_discovered: number;
  high_priority_signals: number;
  open_opportunities: number;
  latest_sync: SyncRun | null;
}

export interface Organization {
  id: string;
  name: string;
  description: string | null;
  website: string | null;
  enabled: boolean;
  tags: string[];
  sources_count: number;
  signals_count: number;
  opportunities_count: number;
}

export interface SourceSyncState {
  last_successful_sync_at: string | null;
  last_attempted_sync_at: string | null;
  last_http_status: number | null;
  consecutive_failures: number;
  error_details: string | null;
  items_discovered: number;
  items_changed: number;
  items_ignored: number;
  last_duration_ms: number | null;
}

export interface Source {
  id: number;
  organization_id: string;
  name: string;
  source_type: string;
  config_json: Record<string, unknown>;
  polling_interval: number;
  reliability_weight: number;
  enabled: boolean;
  sync_state: SourceSyncState | null;
}

export interface Signal {
  id: number;
  event_id: number;
  external_item_id: string;
  organization_id: string;
  organization_name: string | null;
  source_id: number;
  source_type: string;
  title: string;
  source_url: string;
  primary_category: string;
  categories: string[];
  urgency: string;
  relevance_score: number;
  confidence: number;
  actionability_score: number;
  composite_score: number;
  score_breakdown: Record<string, number>;
  summary_bullets: string[];
  next_action: string;
  required_skills: string[];
  deadline: string | null;
  evidence: string[];
  reasoning_summary: string | null;
  processing_mode: string;
  ai_provider: string;
  status: string;
  published_at: string | null;
  discovered_at: string;
}

export interface PaginatedSignals {
  items: Signal[];
  next_cursor: string | null;
  total_matching: number;
}

export interface Opportunity {
  id: number;
  organization_id: string;
  organization_name: string | null;
  title: string;
  description: string;
  opportunity_type: string;
  source_url: string;
  related_ref: string | null;
  required_skills: string[];
  difficulty_estimate: string;
  deadline: string | null;
  evidence: string[];
  confidence: number;
  composite_score: number;
  score_breakdown: Record<string, number>;
  recommended_action: string;
  status: string;
  first_discovered_at: string;
  last_confirmed_at: string;
}

export interface DigestResponse {
  period: string;
  generated_at: string;
  total_signals: number;
  high_priority_count: number;
  gsoc_announcements: Signal[];
  top_opportunities: Opportunity[];
  important_developments: Signal[];
  upcoming_deadlines: Opportunity[];
  organization_activity: Record<string, number>;
}
