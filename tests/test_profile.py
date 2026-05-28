"""Tests for profile fetching and time computation."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.models import ProfileStats
from src.profile import (
    ProfileError,
    compute_account_age_days,
    compute_search_window_cutoff,
    fetch_profile,
)


class TestComputeSearchWindowCutoff:
    """Tests for compute_search_window_cutoff."""

    def test_rounds_down_to_start_of_day(self):
        # 2024-01-15 14:30:00 UTC -> 2024-01-15 00:00:00 UTC
        # 2024-01-15 14:30:00 UTC = 1705325400.0
        # 2024-01-15 00:00:00 UTC = 1705276800.0
        timestamp = 1705325400.0  # 2024-01-15 14:30:00 UTC
        cutoff = compute_search_window_cutoff(timestamp)
        assert cutoff == 1705276800.0  # 2024-01-15 00:00:00 UTC

    def test_already_at_start_of_day(self):
        # 2024-01-15 00:00:00 UTC should remain unchanged
        timestamp = 1705276800.0
        cutoff = compute_search_window_cutoff(timestamp)
        assert cutoff == timestamp

    def test_just_before_midnight(self):
        # 2024-01-15 23:59:59 UTC -> 2024-01-15 00:00:00 UTC
        timestamp = 1705363199.0  # 2024-01-15 23:59:59 UTC
        cutoff = compute_search_window_cutoff(timestamp)
        assert cutoff == 1705276800.0  # 2024-01-15 00:00:00 UTC

    def test_cutoff_is_less_than_or_equal_to_original(self):
        timestamp = 1705325400.0
        cutoff = compute_search_window_cutoff(timestamp)
        assert cutoff <= timestamp


class TestComputeAccountAgeDays:
    """Tests for compute_account_age_days."""

    def test_exactly_one_day(self):
        created = 1000000.0
        now = created + 86400.0  # Exactly 1 day later
        assert compute_account_age_days(created, now) == 1

    def test_partial_day_rounds_up(self):
        created = 1000000.0
        now = created + 100.0  # Just 100 seconds later
        assert compute_account_age_days(created, now) == 1

    def test_one_day_plus_one_second(self):
        created = 1000000.0
        now = created + 86401.0  # 1 day + 1 second
        assert compute_account_age_days(created, now) == 2

    def test_multiple_days(self):
        created = 1000000.0
        now = created + (5 * 86400.0)  # Exactly 5 days
        assert compute_account_age_days(created, now) == 5

    def test_multiple_days_partial(self):
        created = 1000000.0
        now = created + (5.5 * 86400.0)  # 5.5 days -> ceil = 6
        assert compute_account_age_days(created, now) == 6


class TestFetchProfile:
    """Tests for fetch_profile."""

    def _make_client(self, response=None, exception=None):
        """Create a mock client."""
        client = MagicMock()
        if exception:
            client.get_user_about.side_effect = exception
        else:
            client.get_user_about.return_value = response
        return client

    def test_successful_fetch(self):
        response = {
            "kind": "t2",
            "data": {
                "name": "testuser",
                "created_utc": 1700000000.0,
                "comment_karma": 150,
                "link_karma": 42,
                "is_gold": False,
            },
        }
        client = self._make_client(response=response)
        result = fetch_profile(client, "testuser")

        assert isinstance(result, ProfileStats)
        assert result.username == "testuser"
        assert result.created_utc == 1700000000.0
        assert result.comment_count == 150
        assert result.post_count == 42
        assert result.account_dump == response["data"]
        assert result.account_age_days >= 1

    def test_account_not_found_404(self):
        client = self._make_client(exception=Exception("HTTP 404: Not Found"))
        with pytest.raises(ProfileError, match="Account not found"):
            fetch_profile(client, "nonexistent_user")

    def test_api_error(self):
        client = self._make_client(exception=Exception("HTTP 500: Internal Server Error"))
        with pytest.raises(ProfileError, match="API error"):
            fetch_profile(client, "testuser")

    def test_missing_creation_date(self):
        response = {
            "kind": "t2",
            "data": {
                "name": "testuser",
                "comment_karma": 10,
                "link_karma": 5,
            },
        }
        client = self._make_client(response=response)
        with pytest.raises(ProfileError, match="Missing creation date"):
            fetch_profile(client, "testuser")

    def test_flat_response_without_data_key(self):
        """Test handling when API returns flat dict without 'data' wrapper."""
        response = {
            "name": "testuser",
            "created_utc": 1700000000.0,
            "comment_karma": 10,
            "link_karma": 5,
        }
        client = self._make_client(response=response)
        result = fetch_profile(client, "testuser")

        assert result.username == "testuser"
        assert result.created_utc == 1700000000.0
        assert result.comment_count == 10
        assert result.post_count == 5

    def test_zero_karma_values(self):
        response = {
            "data": {
                "name": "newuser",
                "created_utc": 1700000000.0,
                "comment_karma": 0,
                "link_karma": 0,
            },
        }
        client = self._make_client(response=response)
        result = fetch_profile(client, "newuser")

        assert result.comment_count == 0
        assert result.post_count == 0
