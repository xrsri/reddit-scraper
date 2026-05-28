"""Shared data models for the Reddit Scraper."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ValidationError:
    """Represents a validation error for user input."""

    field: str
    message: str


@dataclass
class ProfileStats:
    """Structured summary of account metadata."""

    username: str
    account_age_days: int
    comment_count: int
    post_count: int
    created_utc: float
    account_dump: dict = field(default_factory=dict)


@dataclass
class ContentItem:
    """A single piece of content (post or comment) from Reddit."""

    permalink: str
    subreddit: str
    created_utc: float
    content_type: str  # "comment" or "post"


@dataclass
class SubredditResult:
    """Results of content retrieval for a single subreddit."""

    subreddit: str
    posts: list[ContentItem] = field(default_factory=list)
    comments: list[ContentItem] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class Report:
    """Complete report data combining profile stats and subreddit results."""

    profile_stats: ProfileStats
    subreddit_results: list[SubredditResult] = field(default_factory=list)
    failed_subreddits: list[str] = field(default_factory=list)


@dataclass
class RateLimitConfig:
    """Configuration for rate limit retry behavior."""

    max_retries: int = 10
    max_wait_seconds: int = 120
    default_wait_seconds: int = 60


@dataclass
class RateLimitInfo:
    """Information parsed from a rate limit response."""

    wait_seconds: int
    remaining: Optional[int] = None
    reset_seconds: Optional[int] = None
