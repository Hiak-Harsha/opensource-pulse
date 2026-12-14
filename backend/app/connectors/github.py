"""GitHub REST and GraphQL connectors (Discussions, Releases, Issues)."""

import re
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from dateutil import parser as date_parser
from pydantic import BaseModel, Field, field_validator

from app.connectors.base import (
    BaseConnector,
    ConnectorError,
    ConnectorHealth,
    ConnectorMetadata,
    FetchResult,
    NormalizedEvent,
    SourceContext,
)
from app.core.config import get_settings

GITHUB_API_BASE = "https://api.github.com"
GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class GitHubRepoConfig(BaseModel):
    repository: str
    labels: list[str] = Field(default_factory=list)
    per_page: int = Field(default=30, ge=1, le=100)

    @field_validator("repository")
    @classmethod
    def _validate_repo(cls, v: str) -> str:
        v = v.strip()
        if not REPO_PATTERN.match(v):
            raise ValueError("repository must be in 'owner/repo' format")
        return v


def _github_headers(source: SourceContext | None = None) -> dict[str, str]:
    settings = get_settings()
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "opensource-pulse/0.1.0",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    if source and source.etag:
        headers["If-None-Match"] = source.etag
    if source and source.last_modified:
        headers["If-Modified-Since"] = source.last_modified
    return headers


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return date_parser.isoparse(val)
    except Exception:
        return None


def _handle_github_errors(resp: httpx.Response) -> None:
    if resp.status_code in (403, 429):
        retry_after = resp.headers.get("Retry-After")
        reset_hdr = resp.headers.get("X-RateLimit-Reset")
        remaining = resp.headers.get("X-RateLimit-Remaining")
        if remaining == "0" or retry_after or resp.status_code == 429:
            wait = int(retry_after) if retry_after and retry_after.isdigit() else 60
            if reset_hdr and reset_hdr.isdigit():
                wait = max(1, int(reset_hdr) - int(datetime.now(UTC).timestamp()))
            raise ConnectorError(
                f"GitHub rate limit reached (HTTP {resp.status_code})",
                http_status=resp.status_code,
                retryable=True,
                retry_after_seconds=wait,
            )
    if resp.status_code >= 400:
        raise ConnectorError(
            f"GitHub API error HTTP {resp.status_code}: {resp.text[:200]}",
            http_status=resp.status_code,
            retryable=resp.status_code >= 500,
        )


def _extract_rate_limit(resp: httpx.Response) -> tuple[int | None, datetime | None]:
    rem_str = resp.headers.get("X-RateLimit-Remaining")
    reset_str = resp.headers.get("X-RateLimit-Reset")
    rem = int(rem_str) if rem_str and rem_str.isdigit() else None
    reset_at = (
        datetime.fromtimestamp(int(reset_str), tz=UTC)
        if reset_str and reset_str.isdigit()
        else None
    )
    return rem, reset_at


class GitHubReleasesConnector(BaseConnector):
    connector_type = "github_releases"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="GitHub Releases",
            description="Monitors GitHub repository releases via official REST API.",
            config_schema=GitHubRepoConfig.model_json_schema(),
            requires_auth_optional=True,
        )

    def validate_config(self, config: dict[str, Any]) -> GitHubRepoConfig:
        return GitHubRepoConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        page = int(cursor) if cursor and cursor.isdigit() else 1
        url = f"{GITHUB_API_BASE}/repos/{cfg.repository}/releases"
        headers = _github_headers(source if page == 1 else None)
        resp = await client.get(
            url, params={"per_page": cfg.per_page, "page": page}, headers=headers
        )
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        _handle_github_errors(resp)
        rem, reset_at = _extract_rate_limit(resp)
        items = resp.json()
        if not isinstance(items, list):
            items = []
        return FetchResult(
            items=items,
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
            rate_limit_remaining=rem,
            rate_limit_reset_at=reset_at,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        rel_id = str(raw_item["id"])
        tag = raw_item.get("tag_name") or ""
        name = raw_item.get("name") or tag or f"Release {rel_id}"
        author = (raw_item.get("author") or {}).get("login")
        return NormalizedEvent(
            external_item_id=f"github:release:{rel_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="release",
            title=f"[{source.config.get('repository', '')}] {name}"[:1000],
            body=str(raw_item.get("body") or ""),
            author=author,
            source_url=str(raw_item.get("html_url") or ""),
            published_at=_parse_dt(raw_item.get("published_at") or raw_item.get("created_at")),
            updated_at=_parse_dt(raw_item.get("published_at")),
            raw_metadata={
                "tag_name": tag,
                "prerelease": bool(raw_item.get("prerelease", False)),
                "draft": bool(raw_item.get("draft", False)),
                "repository": source.config.get("repository"),
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        cfg = self.validate_config(source.config)
        t0 = time.monotonic()
        try:
            resp = await client.get(
                f"{GITHUB_API_BASE}/repos/{cfg.repository}",
                headers=_github_headers(),
            )
            latency = int((time.monotonic() - t0) * 1000)
            return ConnectorHealth(
                healthy=resp.status_code == 200,
                http_status=resp.status_code,
                latency_ms=latency,
                message="OK" if resp.status_code == 200 else f"HTTP {resp.status_code}",
            )
        except Exception as exc:
            return ConnectorHealth(
                healthy=False,
                latency_ms=int((time.monotonic() - t0) * 1000),
                message=str(exc),
            )


class GitHubIssuesConnector(BaseConnector):
    connector_type = "github_issues"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="GitHub Issues",
            description="Monitors GitHub repository issues (including newcomer/help-wanted labels).",
            config_schema=GitHubRepoConfig.model_json_schema(),
            requires_auth_optional=True,
        )

    def validate_config(self, config: dict[str, Any]) -> GitHubRepoConfig:
        return GitHubRepoConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        page = int(cursor) if cursor and cursor.isdigit() else 1
        url = f"{GITHUB_API_BASE}/repos/{cfg.repository}/issues"
        params: dict[str, Any] = {
            "state": "open",
            "sort": "updated",
            "direction": "desc",
            "per_page": cfg.per_page,
            "page": page,
        }
        if cfg.labels:
            params["labels"] = ",".join(cfg.labels)

        headers = _github_headers(source if page == 1 else None)
        resp = await client.get(url, params=params, headers=headers)
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        _handle_github_errors(resp)
        rem, reset_at = _extract_rate_limit(resp)
        raw_items = resp.json()
        # Exclude pull requests returned by /issues endpoint
        issues = [
            item
            for item in (raw_items if isinstance(raw_items, list) else [])
            if isinstance(item, dict) and "pull_request" not in item
        ]
        return FetchResult(
            items=issues,
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
            rate_limit_remaining=rem,
            rate_limit_reset_at=reset_at,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        issue_id = str(raw_item["id"])
        number = raw_item.get("number")
        labels = [
            lbl.get("name")
            for lbl in (raw_item.get("labels") or [])
            if isinstance(lbl, dict) and lbl.get("name")
        ]
        author = (raw_item.get("user") or {}).get("login")
        return NormalizedEvent(
            external_item_id=f"github:issue:{issue_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="issue",
            title=f"[{source.config.get('repository', '')}#{number}] {raw_item.get('title', '')}"[
                :1000
            ],
            body=str(raw_item.get("body") or ""),
            author=author,
            source_url=str(raw_item.get("html_url") or ""),
            published_at=_parse_dt(raw_item.get("created_at")),
            updated_at=_parse_dt(raw_item.get("updated_at")),
            raw_metadata={
                "number": number,
                "state": raw_item.get("state"),
                "labels": labels,
                "comments": raw_item.get("comments", 0),
                "repository": source.config.get("repository"),
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        return await GitHubReleasesConnector().health_check(source, client)


class GitHubPullRequestsConnector(BaseConnector):
    connector_type = "github_pull_requests"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="GitHub Pull Requests",
            description=(
                "Monitors open, merged, and recently updated pull requests, "
                "maintainer decisions, and review/testing opportunities via official REST API."
            ),
            config_schema=GitHubRepoConfig.model_json_schema(),
            requires_auth_optional=True,
        )

    def validate_config(self, config: dict[str, Any]) -> GitHubRepoConfig:
        return GitHubRepoConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        page = int(cursor) if cursor and cursor.isdigit() else 1
        url = f"{GITHUB_API_BASE}/repos/{cfg.repository}/pulls"
        params: dict[str, Any] = {
            "state": "all",
            "sort": "updated",
            "direction": "desc",
            "per_page": cfg.per_page,
            "page": page,
        }
        headers = _github_headers(source if page == 1 else None)
        resp = await client.get(url, params=params, headers=headers)
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        _handle_github_errors(resp)
        rem, reset_at = _extract_rate_limit(resp)
        raw_items = resp.json()
        prs = [
            item
            for item in (raw_items if isinstance(raw_items, list) else [])
            if isinstance(item, dict)
        ]
        if cfg.labels:
            wanted = {lbl.lower() for lbl in cfg.labels}
            prs = [
                pr
                for pr in prs
                if any(
                    isinstance(lbl, dict) and str(lbl.get("name", "")).lower() in wanted
                    for lbl in (pr.get("labels") or [])
                )
            ]
        return FetchResult(
            items=prs,
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
            rate_limit_remaining=rem,
            rate_limit_reset_at=reset_at,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        pr_id = str(raw_item["id"])
        number = raw_item.get("number")
        labels = [
            lbl.get("name")
            for lbl in (raw_item.get("labels") or [])
            if isinstance(lbl, dict) and lbl.get("name")
        ]
        author = (raw_item.get("user") or {}).get("login")
        merged_at = raw_item.get("merged_at")
        state = "merged" if merged_at else str(raw_item.get("state") or "open")
        requested_reviewers = [
            r.get("login")
            for r in (raw_item.get("requested_reviewers") or [])
            if isinstance(r, dict) and r.get("login")
        ]
        base_ref = ((raw_item.get("base") or {}).get("ref")) or "main"
        repo = source.config.get("repository", "")
        status_prefix = f"[{repo}#{number} · {state.upper()}]"

        return NormalizedEvent(
            external_item_id=f"github:pr:{pr_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="pull_request",
            title=f"{status_prefix} {raw_item.get('title', '')}"[:1000],
            body=str(raw_item.get("body") or ""),
            author=author,
            source_url=str(raw_item.get("html_url") or ""),
            published_at=_parse_dt(raw_item.get("created_at")),
            updated_at=_parse_dt(merged_at or raw_item.get("updated_at")),
            raw_metadata={
                "number": number,
                "state": state,
                "merged": bool(merged_at),
                "merged_at": merged_at,
                "draft": bool(raw_item.get("draft", False)),
                "labels": labels,
                "base_branch": base_ref,
                "requested_reviewers": requested_reviewers,
                "repository": repo,
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        return await GitHubReleasesConnector().health_check(source, client)


class GitHubRepositoryActivityConnector(BaseConnector):
    connector_type = "github_repo_activity"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="GitHub Repository Activity",
            description=(
                "Monitors public GitHub repository events (PR reviews, review comments, "
                "maintainer issue comments, and merges) via official /events API."
            ),
            config_schema=GitHubRepoConfig.model_json_schema(),
            requires_auth_optional=True,
        )

    def validate_config(self, config: dict[str, Any]) -> GitHubRepoConfig:
        return GitHubRepoConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        page = int(cursor) if cursor and cursor.isdigit() else 1
        url = f"{GITHUB_API_BASE}/repos/{cfg.repository}/events"
        headers = _github_headers(source if page == 1 else None)
        resp = await client.get(
            url, params={"per_page": cfg.per_page, "page": page}, headers=headers
        )
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        _handle_github_errors(resp)
        rem, reset_at = _extract_rate_limit(resp)
        raw_items = resp.json()
        relevant_types = {
            "PullRequestEvent",
            "PullRequestReviewEvent",
            "PullRequestReviewCommentEvent",
            "IssueCommentEvent",
            "IssuesEvent",
            "ReleaseEvent",
        }
        events = [
            ev
            for ev in (raw_items if isinstance(raw_items, list) else [])
            if isinstance(ev, dict) and ev.get("type") in relevant_types
        ]
        return FetchResult(
            items=events,
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
            rate_limit_remaining=rem,
            rate_limit_reset_at=reset_at,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        ev_id = str(raw_item["id"])
        ev_type = str(raw_item.get("type") or "ActivityEvent")
        actor = (raw_item.get("actor") or {}).get("login")
        payload = raw_item.get("payload") or {}
        action = str(payload.get("action") or "")
        repo = source.config.get("repository", "")

        title = f"[{repo}] {ev_type} ({action})"
        body = ""
        url = f"https://github.com/{repo}"

        if ev_type == "PullRequestEvent" and isinstance(payload.get("pull_request"), dict):
            pr = payload["pull_request"]
            merged = bool(pr.get("merged"))
            state_lbl = "merged" if merged else action
            title = f"[{repo}#{pr.get('number')}] PR {state_lbl}: {pr.get('title', '')}"
            body = str(pr.get("body") or "")
            url = str(pr.get("html_url") or url)
        elif ev_type in ("PullRequestReviewEvent", "PullRequestReviewCommentEvent"):
            pr = payload.get("pull_request") or {}
            review = payload.get("review") or payload.get("comment") or {}
            review_state = str(review.get("state") or action)
            author_assoc = str(review.get("author_association") or "")
            title = f"[{repo}#{pr.get('number')}] Review ({review_state}) by {actor}: {pr.get('title', '')}"
            body = f"Author association: {author_assoc}\n\n{review.get('body') or ''}"
            url = str(review.get("html_url") or pr.get("html_url") or url)
        elif ev_type in ("IssueCommentEvent", "IssuesEvent"):
            issue = payload.get("issue") or {}
            comment = payload.get("comment") or {}
            author_assoc = str(comment.get("author_association") or "")
            title = f"[{repo}#{issue.get('number')}] {ev_type} ({action}): {issue.get('title', '')}"
            body = f"Author association: {author_assoc}\n\n{comment.get('body') or issue.get('body') or ''}"
            url = str(comment.get("html_url") or issue.get("html_url") or url)
        elif ev_type == "ReleaseEvent" and isinstance(payload.get("release"), dict):
            rel = payload["release"]
            title = f"[{repo}] Release {action}: {rel.get('name') or rel.get('tag_name', '')}"
            body = str(rel.get("body") or "")
            url = str(rel.get("html_url") or url)

        return NormalizedEvent(
            external_item_id=f"github:event:{ev_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="repo_activity",
            title=title[:1000],
            body=body,
            author=actor,
            source_url=url,
            published_at=_parse_dt(raw_item.get("created_at")),
            updated_at=_parse_dt(raw_item.get("created_at")),
            raw_metadata={
                "github_event_type": ev_type,
                "action": action,
                "repository": repo,
                "author_association": (
                    (payload.get("comment") or payload.get("review") or {}).get(
                        "author_association"
                    )
                ),
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        return await GitHubReleasesConnector().health_check(source, client)


class GitHubDiscussionsConnector(BaseConnector):
    connector_type = "github_discussions"

    _GRAPHQL_QUERY = """
    query($owner: String!, $name: String!, $first: Int!, $after: String) {
      repository(owner: $owner, name: $name) {
        discussions(first: $first, after: $after, orderBy: {field: UPDATED_AT, direction: DESC}) {
          pageInfo {
            hasNextPage
            endCursor
          }
          nodes {
            id
            number
            title
            body
            url
            createdAt
            updatedAt
            author { login }
            category { name }
            comments { totalCount }
            labels(first: 10) { nodes { name } }
          }
        }
      }
    }
    """

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="GitHub Discussions",
            description="Monitors GitHub repository discussions via official GraphQL API.",
            config_schema=GitHubRepoConfig.model_json_schema(),
            supports_conditional_requests=False,
            requires_auth_optional=True,
        )

    def validate_config(self, config: dict[str, Any]) -> GitHubRepoConfig:
        return GitHubRepoConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        settings = get_settings()
        if not settings.github_token:
            raise ConnectorError(
                "GitHub GraphQL API requires GITHUB_TOKEN for github_discussions",
                http_status=401,
                retryable=False,
            )

        owner, name = cfg.repository.split("/", 1)
        payload = {
            "query": self._GRAPHQL_QUERY,
            "variables": {
                "owner": owner,
                "name": name,
                "first": min(cfg.per_page, 50),
                "after": cursor,
            },
        }
        resp = await client.post(GITHUB_GRAPHQL_URL, json=payload, headers=_github_headers())
        _handle_github_errors(resp)
        body = resp.json()
        if body.get("errors"):
            msg = "; ".join(str(e.get("message", e)) for e in body["errors"])
            raise ConnectorError(f"GitHub GraphQL error: {msg}", http_status=400, retryable=False)

        disc = ((body.get("data") or {}).get("repository") or {}).get("discussions") or {}
        nodes = disc.get("nodes") or []
        page_info = disc.get("pageInfo") or {}
        next_cursor = page_info.get("endCursor") if page_info.get("hasNextPage") else None
        rem, reset_at = _extract_rate_limit(resp)

        return FetchResult(
            items=[n for n in nodes if isinstance(n, dict)],
            next_cursor=next_cursor,
            http_status=resp.status_code,
            rate_limit_remaining=rem,
            rate_limit_reset_at=reset_at,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        disc_id = str(raw_item["id"])
        number = raw_item.get("number")
        labels = [
            n.get("name")
            for n in ((raw_item.get("labels") or {}).get("nodes") or [])
            if isinstance(n, dict) and n.get("name")
        ]
        category = (raw_item.get("category") or {}).get("name")
        author = (raw_item.get("author") or {}).get("login")
        return NormalizedEvent(
            external_item_id=f"github:discussion:{disc_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="discussion",
            title=f"[{source.config.get('repository', '')}#{number}] {raw_item.get('title', '')}"[
                :1000
            ],
            body=str(raw_item.get("body") or ""),
            author=author,
            source_url=str(raw_item.get("url") or ""),
            published_at=_parse_dt(raw_item.get("createdAt")),
            updated_at=_parse_dt(raw_item.get("updatedAt")),
            raw_metadata={
                "number": number,
                "category": category,
                "labels": labels,
                "comments_count": (raw_item.get("comments") or {}).get("totalCount", 0),
                "repository": source.config.get("repository"),
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        return await GitHubReleasesConnector().health_check(source, client)


class GitHubSecurityAdvisoriesConnector(BaseConnector):
    connector_type = "github_security_advisories"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="GitHub Security Advisories",
            description="Monitors official public GitHub Security Advisories (/security-advisories) for a repository.",
            config_schema=GitHubRepoConfig.model_json_schema(),
            requires_auth_optional=True,
        )

    def validate_config(self, config: dict[str, Any]) -> GitHubRepoConfig:
        return GitHubRepoConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        url = f"{GITHUB_API_BASE}/repos/{cfg.repository}/security-advisories"
        headers = _github_headers(source)
        resp = await client.get(url, params={"per_page": cfg.per_page}, headers=headers)
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        _handle_github_errors(resp)
        rem, reset_at = _extract_rate_limit(resp)
        raw_items = resp.json()
        advisories = [
            item
            for item in (raw_items if isinstance(raw_items, list) else [])
            if isinstance(item, dict)
        ]
        return FetchResult(
            items=advisories,
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
            rate_limit_remaining=rem,
            rate_limit_reset_at=reset_at,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        ghsa_id = str(raw_item.get("ghsa_id") or raw_item.get("id") or "")
        cve_id = raw_item.get("cve_id")
        severity = str(raw_item.get("severity") or "high").lower()
        repo = source.config.get("repository", "")
        summary = str(raw_item.get("summary") or f"Security Advisory {ghsa_id}")
        desc = str(raw_item.get("description") or "")

        return NormalizedEvent(
            external_item_id=f"github:ghsa:{ghsa_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="security_advisory",
            title=f"[{repo} · {severity.upper()}] {cve_id or ghsa_id}: {summary}"[:1000],
            body=desc,
            author=(raw_item.get("author") or {}).get("login"),
            source_url=str(
                raw_item.get("html_url")
                or f"https://github.com/{repo}/security/advisories/{ghsa_id}"
            ),
            published_at=_parse_dt(raw_item.get("published_at")),
            updated_at=_parse_dt(raw_item.get("updated_at")),
            raw_metadata={
                "ghsa_id": ghsa_id,
                "cve_id": cve_id,
                "severity": severity,
                "repository": repo,
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        return await GitHubReleasesConnector().health_check(source, client)
