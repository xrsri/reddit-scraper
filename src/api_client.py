"""Reddit API client with rate limiting and retry logic."""

from __future__ import annotations

import os
import time
from typing import Optional

import httpx

from src.models import RateLimitConfig, RateLimitInfo

BASE_URL = "https://www.reddit.com"
OAUTH_BASE_URL = "https://oauth.reddit.com"
USER_AGENT = "reddit-scraper/0.1.0 (Python; httpx)"
TOKEN_URL = "https://www.reddit.com/api/v1/access_token"


def parse_rate_limit_info(headers: httpx.Headers, config: RateLimitConfig) -> RateLimitInfo:
    """Parse rate limit information from response headers.

    Reddit uses x-ratelimit-reset header to indicate seconds until reset.
    If the header is missing or unparseable, defaults to config.default_wait_seconds.
    The wait is capped at config.max_wait_seconds.
    """
    remaining: Optional[int] = None
    reset_seconds: Optional[int] = None

    # Try to parse remaining requests
    remaining_raw = headers.get("x-ratelimit-remaining")
    if remaining_raw is not None:
        try:
            remaining = int(float(remaining_raw))
        except (ValueError, TypeError):
            pass

    # Try to parse reset seconds
    reset_raw = headers.get("x-ratelimit-reset")
    if reset_raw is not None:
        try:
            reset_seconds = int(float(reset_raw))
        except (ValueError, TypeError):
            pass

    # Determine wait seconds
    # Use Retry-After header first, then x-ratelimit-reset
    retry_after_raw = headers.get("retry-after")
    wait_seconds: Optional[int] = None

    if retry_after_raw is not None:
        try:
            wait_seconds = int(float(retry_after_raw))
        except (ValueError, TypeError):
            pass

    if wait_seconds is None and reset_seconds is not None:
        wait_seconds = reset_seconds

    if wait_seconds is None:
        # Unparseable - use default
        wait_seconds = config.default_wait_seconds
    else:
        # Cap at max_wait_seconds
        wait_seconds = min(wait_seconds, config.max_wait_seconds)

    return RateLimitInfo(
        wait_seconds=wait_seconds,
        remaining=remaining,
        reset_seconds=reset_seconds,
    )


class RateLimitExceededError(Exception):
    """Raised when rate limit retries are exhausted."""

    def __init__(self, message: str, partial_results: Optional[dict] = None):
        super().__init__(message)
        self.partial_results = partial_results


class RedditAPIError(Exception):
    """Raised when the Reddit API returns an unexpected error."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class RedditAPIClient:
    """HTTP client for Reddit's public JSON API with rate limit handling."""

    def __init__(self, config: RateLimitConfig | None = None):
        self.config = config or RateLimitConfig()
        self._client = httpx.Client(
            headers={"User-Agent": USER_AGENT},
            follow_redirects=True,
            timeout=30.0,
        )

    def close(self) -> None:
        """Close the underlying HTTP client."""
        self._client.close()

    def __enter__(self) -> "RedditAPIClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _request_with_rate_limit(self, url: str, params: Optional[dict] = None) -> dict:
        """Execute a GET request with rate limit retry logic.

        Uses exponential backoff when rate limited (HTTP 429).
        Parses rate limit headers to determine wait duration.
        Caps wait at config.max_wait_seconds (120s).
        Defaults to config.default_wait_seconds (60s) if headers are unparseable.
        Aborts after config.max_retries (10) consecutive rate limit responses.

        Returns:
            Parsed JSON response as a dict.

        Raises:
            RateLimitExceededError: After max_retries consecutive 429 responses.
            RedditAPIError: For non-rate-limit HTTP errors.
        """
        consecutive_rate_limits = 0

        while True:
            response = self._client.get(url, params=params)

            if response.status_code == 429:
                consecutive_rate_limits += 1

                if consecutive_rate_limits > self.config.max_retries:
                    raise RateLimitExceededError(
                        f"Rate limit exceeded - Reddit API rate limiting prevented "
                        f"completion after {self.config.max_retries} retries"
                    )

                rate_limit_info = parse_rate_limit_info(
                    response.headers, self.config
                )
                time.sleep(rate_limit_info.wait_seconds)
                continue

            # Reset consecutive counter on non-429 response
            consecutive_rate_limits = 0

            if response.status_code == 404:
                raise RedditAPIError(
                    f"Not found: {url}",
                    status_code=404,
                )

            if response.status_code == 403:
                raise RedditAPIError(
                    f"Forbidden/inaccessible: {url}",
                    status_code=403,
                )

            if response.status_code >= 400:
                raise RedditAPIError(
                    f"HTTP {response.status_code} error for {url}",
                    status_code=response.status_code,
                )

            return response.json()

    def get_user_about(self, username: str) -> dict:
        """Fetch user profile information.

        Args:
            username: Reddit username (without u/ prefix).

        Returns:
            Parsed JSON response from /user/{username}/about.json

        Raises:
            RedditAPIError: If the user is not found or API returns an error.
            RateLimitExceededError: If rate limit retries are exhausted.
        """
        url = f"{BASE_URL}/user/{username}/about.json"
        return self._request_with_rate_limit(url)

    def get_user_comments(
        self, username: str, after: Optional[str] = None
    ) -> dict:
        """Fetch user comments with pagination support.

        Args:
            username: Reddit username (without u/ prefix).
            after: Pagination cursor (fullname of last item from previous page).

        Returns:
            Parsed JSON response from /user/{username}/comments.json

        Raises:
            RedditAPIError: If the API returns an error.
            RateLimitExceededError: If rate limit retries are exhausted.
        """
        url = f"{BASE_URL}/user/{username}/comments.json"
        params: dict = {"limit": "100", "raw_json": "1"}
        if after is not None:
            params["after"] = after
        return self._request_with_rate_limit(url, params=params)

    def get_user_posts(
        self, username: str, after: Optional[str] = None
    ) -> dict:
        """Fetch user posts (submissions) with pagination support.

        Args:
            username: Reddit username (without u/ prefix).
            after: Pagination cursor (fullname of last item from previous page).

        Returns:
            Parsed JSON response from /user/{username}/submitted.json

        Raises:
            RedditAPIError: If the API returns an error.
            RateLimitExceededError: If rate limit retries are exhausted.
        """
        url = f"{BASE_URL}/user/{username}/submitted.json"
        params: dict = {"limit": "100", "raw_json": "1"}
        if after is not None:
            params["after"] = after
        return self._request_with_rate_limit(url, params=params)

    def get_subreddit_new(
        self, subreddit: str, after: Optional[str] = None
    ) -> dict:
        """Fetch new posts from a subreddit with pagination.

        Args:
            subreddit: Subreddit name (without r/ prefix).
            after: Pagination cursor.

        Returns:
            Parsed JSON listing response.
        """
        url = f"{BASE_URL}/r/{subreddit}/new.json"
        params: dict = {"limit": "100", "raw_json": "1"}
        if after is not None:
            params["after"] = after
        return self._request_with_rate_limit(url, params=params)

    def get_subreddit_comments(
        self, subreddit: str, after: Optional[str] = None
    ) -> dict:
        """Fetch recent comments from a subreddit with pagination.

        Args:
            subreddit: Subreddit name (without r/ prefix).
            after: Pagination cursor.

        Returns:
            Parsed JSON listing response.
        """
        url = f"{BASE_URL}/r/{subreddit}/comments.json"
        params: dict = {"limit": "100", "raw_json": "1"}
        if after is not None:
            params["after"] = after
        return self._request_with_rate_limit(url, params=params)

    def search_subreddit(
        self, subreddit: str, query: str, after: Optional[str] = None,
        sort: str = "new", time_filter: str = "month",
    ) -> dict:
        """Search within a subreddit.

        Args:
            subreddit: Subreddit name (without r/ prefix).
            query: Search query string (e.g. author:username).
            after: Pagination cursor.
            sort: Sort order (new, relevance, hot, top, comments).
            time_filter: Time filter (hour, day, week, month, year, all).

        Returns:
            Parsed JSON listing response.
        """
        url = f"{BASE_URL}/r/{subreddit}/search.json"
        params: dict = {
            "q": query,
            "restrict_sr": "1",
            "sort": sort,
            "t": time_filter,
            "limit": "100",
            "raw_json": "1",
        }
        if after is not None:
            params["after"] = after
        return self._request_with_rate_limit(url, params=params)
