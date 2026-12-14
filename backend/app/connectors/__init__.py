"""Connector package initialization and registration."""

from app.connectors.base import BaseConnector, ConnectorRegistry, registry
from app.connectors.discourse import DiscourseConnector
from app.connectors.github import (
    GitHubDiscussionsConnector,
    GitHubIssuesConnector,
    GitHubPullRequestsConnector,
    GitHubReleasesConnector,
    GitHubRepositoryActivityConnector,
    GitHubSecurityAdvisoriesConnector,
)
from app.connectors.gsoc import OfficialGSoCAnnouncementConnector
from app.connectors.pypi import PyPIReleasesConnector
from app.connectors.web_feed import WebFeedConnector


def register_default_connectors(target: ConnectorRegistry = registry) -> None:
    target.register(DiscourseConnector())
    target.register(GitHubDiscussionsConnector())
    target.register(GitHubReleasesConnector())
    target.register(GitHubIssuesConnector())
    target.register(GitHubPullRequestsConnector())
    target.register(GitHubRepositoryActivityConnector())
    target.register(GitHubSecurityAdvisoriesConnector())
    target.register(PyPIReleasesConnector())
    target.register(WebFeedConnector())
    target.register(OfficialGSoCAnnouncementConnector())


register_default_connectors()

__all__ = [
    "BaseConnector",
    "ConnectorRegistry",
    "DiscourseConnector",
    "GitHubDiscussionsConnector",
    "GitHubIssuesConnector",
    "GitHubPullRequestsConnector",
    "GitHubReleasesConnector",
    "GitHubRepositoryActivityConnector",
    "GitHubSecurityAdvisoriesConnector",
    "OfficialGSoCAnnouncementConnector",
    "PyPIReleasesConnector",
    "WebFeedConnector",
    "registry",
]
