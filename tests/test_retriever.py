"""Tests for content retrieval and filtering."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.api_client import RedditAPIError, RateLimitExceededError
from src.models import ContentItem, SubredditResult
from src.retriever import filter_by_subreddit_and_time, retrieve_user_content


class TestFilterBySubredditAndTime:
    """Tests for filter_by_subreddit_and_time function."""

    def test_includes_item_matching_subreddit_and_time(self):
        """Items matching both subreddit and time filters are included."""
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 1000.0, "permalink": "/r/python/comments/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert len(result) == 1
        assert result[0].subreddit == "python"
        assert result[0].permalink == "/r/python/comments/abc"
        assert result[0].content_type == "comment"

    def test_excludes_item_not_in_target_subreddits(self):
        """Items from non-target subreddits are excluded."""
        items = [
            {"kind": "t1", "data": {"subreddit": "javascript", "created_utc": 1000.0, "permalink": "/r/javascript/comments/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert len(result) == 0

    def test_excludes_item_before_cutoff(self):
        """Items with created_utc < cutoff are excluded."""
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 400.0, "permalink": "/r/python/comments/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert len(result) == 0

    def test_includes_item_at_exact_cutoff(self):
        """Items with created_utc == cutoff are included (>= comparison)."""
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 500.0, "permalink": "/r/python/comments/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert len(result) == 1

    def test_case_insensitive_subreddit_matching(self):
        """Subreddit matching is case-insensitive."""
        items = [
            {"kind": "t1", "data": {"subreddit": "Python", "created_utc": 1000.0, "permalink": "/r/Python/comments/abc"}},
            {"kind": "t3", "data": {"subreddit": "PYTHON", "created_utc": 1000.0, "permalink": "/r/PYTHON/posts/def"}},
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert len(result) == 2

    def test_identifies_comments_as_t1(self):
        """Items with kind 't1' are classified as comments."""
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 1000.0, "permalink": "/r/python/comments/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert result[0].content_type == "comment"

    def test_identifies_posts_as_t3(self):
        """Items with kind 't3' are classified as posts."""
        items = [
            {"kind": "t3", "data": {"subreddit": "python", "created_utc": 1000.0, "permalink": "/r/python/posts/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert result[0].content_type == "post"

    def test_preserves_permalink_unchanged(self):
        """Permalink URLs are preserved exactly as received."""
        permalink = "/r/python/comments/abc123/some_title/def456/"
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 1000.0, "permalink": permalink}}
        ]
        result = filter_by_subreddit_and_time(items, {"python"}, 500.0)
        assert result[0].permalink == permalink

    def test_multiple_target_subreddits(self):
        """Items from any of the target subreddits are included."""
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 1000.0, "permalink": "/r/python/comments/a"}},
            {"kind": "t1", "data": {"subreddit": "rust", "created_utc": 1000.0, "permalink": "/r/rust/comments/b"}},
            {"kind": "t1", "data": {"subreddit": "java", "created_utc": 1000.0, "permalink": "/r/java/comments/c"}},
        ]
        result = filter_by_subreddit_and_time(items, {"python", "rust"}, 500.0)
        assert len(result) == 2
        subreddits = {item.subreddit for item in result}
        assert subreddits == {"python", "rust"}

    def test_empty_items_list(self):
        """Empty input returns empty output."""
        result = filter_by_subreddit_and_time([], {"python"}, 500.0)
        assert result == []

    def test_empty_target_subreddits(self):
        """Empty target set returns no items."""
        items = [
            {"kind": "t1", "data": {"subreddit": "python", "created_utc": 1000.0, "permalink": "/r/python/comments/abc"}}
        ]
        result = filter_by_subreddit_and_time(items, set(), 500.0)
        assert result == []


class TestRetrieveUserContent:
    """Tests for retrieve_user_content function."""

    def _make_listing(self, children: list[dict], after: str | None = None) -> dict:
        """Helper to create a Reddit API listing response."""
        return {
            "kind": "Listing",
            "data": {
                "children": children,
                "after": after,
            },
        }

    def _make_comment(self, subreddit: str, created_utc: float, permalink: str) -> dict:
        """Helper to create a comment item."""
        return {
            "kind": "t1",
            "data": {
                "subreddit": subreddit,
                "created_utc": created_utc,
                "permalink": permalink,
            },
        }

    def _make_post(self, subreddit: str, created_utc: float, permalink: str) -> dict:
        """Helper to create a post item."""
        return {
            "kind": "t3",
            "data": {
                "subreddit": subreddit,
                "created_utc": created_utc,
                "permalink": permalink,
            },
        }

    def test_retrieves_comments_and_posts_for_subreddit(self):
        """Successfully retrieves and groups comments and posts by subreddit."""
        client = MagicMock()
        client.get_user_comments.return_value = self._make_listing([
            self._make_comment("python", 1000.0, "/r/python/comments/a"),
            self._make_comment("python", 1100.0, "/r/python/comments/b"),
        ])
        client.get_user_posts.return_value = self._make_listing([
            self._make_post("python", 1050.0, "/r/python/posts/c"),
        ])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results) == 1
        assert results[0].subreddit == "python"
        assert len(results[0].comments) == 2
        assert len(results[0].posts) == 1
        assert results[0].error is None

    def test_filters_by_time_window(self):
        """Content before cutoff timestamp is excluded."""
        client = MagicMock()
        client.get_user_comments.return_value = self._make_listing([
            self._make_comment("python", 1000.0, "/r/python/comments/a"),
            self._make_comment("python", 400.0, "/r/python/comments/b"),
        ])
        client.get_user_posts.return_value = self._make_listing([])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results[0].comments) == 1
        assert results[0].comments[0].permalink == "/r/python/comments/a"

    def test_filters_by_subreddit(self):
        """Only content from target subreddits is included."""
        client = MagicMock()
        client.get_user_comments.return_value = self._make_listing([
            self._make_comment("python", 1000.0, "/r/python/comments/a"),
            self._make_comment("javascript", 1000.0, "/r/javascript/comments/b"),
        ])
        client.get_user_posts.return_value = self._make_listing([])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results) == 1
        assert results[0].subreddit == "python"
        assert len(results[0].comments) == 1

    def test_multiple_subreddits_grouped_independently(self):
        """Results are grouped by subreddit independently."""
        client = MagicMock()
        client.get_user_comments.return_value = self._make_listing([
            self._make_comment("python", 1000.0, "/r/python/comments/a"),
            self._make_comment("rust", 1000.0, "/r/rust/comments/b"),
        ])
        client.get_user_posts.return_value = self._make_listing([
            self._make_post("python", 1000.0, "/r/python/posts/c"),
            self._make_post("rust", 1000.0, "/r/rust/posts/d"),
        ])

        results = retrieve_user_content(client, "testuser", ["python", "rust"], 500.0)

        assert len(results) == 2
        python_result = next(r for r in results if r.subreddit == "python")
        rust_result = next(r for r in results if r.subreddit == "rust")
        assert len(python_result.comments) == 1
        assert len(python_result.posts) == 1
        assert len(rust_result.comments) == 1
        assert len(rust_result.posts) == 1

    def test_handles_pagination(self):
        """Paginates through multiple pages of results."""
        client = MagicMock()
        # First page has after cursor, second page doesn't
        client.get_user_comments.side_effect = [
            self._make_listing(
                [self._make_comment("python", 2000.0, "/r/python/comments/a")],
                after="cursor1",
            ),
            self._make_listing(
                [self._make_comment("python", 1500.0, "/r/python/comments/b")],
                after=None,
            ),
        ]
        client.get_user_posts.return_value = self._make_listing([])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results[0].comments) == 2
        assert client.get_user_comments.call_count == 2

    def test_stops_pagination_when_past_cutoff(self):
        """Stops fetching pages when oldest item is before cutoff."""
        client = MagicMock()
        # Page has items both before and after cutoff
        client.get_user_comments.return_value = self._make_listing(
            [
                self._make_comment("python", 1000.0, "/r/python/comments/a"),
                self._make_comment("python", 300.0, "/r/python/comments/b"),
            ],
            after="cursor1",
        )
        client.get_user_posts.return_value = self._make_listing([])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        # Should not fetch second page since oldest item (300) < cutoff (500)
        assert client.get_user_comments.call_count == 1
        assert len(results[0].comments) == 1

    def test_records_error_on_api_failure(self):
        """API errors during both profile and subreddit scanning are recorded."""
        client = MagicMock()
        client.get_user_comments.side_effect = RedditAPIError("Server error", status_code=500)
        client.get_user_posts.side_effect = RedditAPIError("Server error", status_code=500)
        # Subreddit fallback also fails
        client.search_subreddit.side_effect = RedditAPIError("Server error", status_code=500)
        client.get_subreddit_new.side_effect = RedditAPIError("Server error", status_code=500)
        client.get_subreddit_comments.side_effect = RedditAPIError("Server error", status_code=500)

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results) == 1
        assert results[0].error is not None

    def test_records_error_on_rate_limit_exceeded(self):
        """Rate limit errors are recorded without halting."""
        client = MagicMock()
        client.get_user_comments.side_effect = RateLimitExceededError("Rate limited")
        client.get_user_posts.side_effect = RateLimitExceededError("Rate limited")
        # Subreddit fallback also rate limited
        client.search_subreddit.side_effect = RateLimitExceededError("Rate limited")
        client.get_subreddit_new.side_effect = RateLimitExceededError("Rate limited")
        client.get_subreddit_comments.side_effect = RateLimitExceededError("Rate limited")

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert results[0].error is not None
        assert "rate limit" in results[0].error.lower()

    def test_no_content_found_returns_empty_results(self):
        """When no content matches, returns empty lists without error."""
        client = MagicMock()
        client.get_user_comments.return_value = self._make_listing([])
        client.get_user_posts.return_value = self._make_listing([])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results) == 1
        assert results[0].subreddit == "python"
        assert results[0].posts == []
        assert results[0].comments == []
        assert results[0].error is None

    def test_case_insensitive_subreddit_grouping(self):
        """Subreddit grouping is case-insensitive."""
        client = MagicMock()
        client.get_user_comments.return_value = self._make_listing([
            self._make_comment("Python", 1000.0, "/r/Python/comments/a"),
            self._make_comment("PYTHON", 1100.0, "/r/PYTHON/comments/b"),
        ])
        client.get_user_posts.return_value = self._make_listing([])

        results = retrieve_user_content(client, "testuser", ["python"], 500.0)

        assert len(results[0].comments) == 2
