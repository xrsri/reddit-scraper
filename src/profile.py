"""Profile fetching and search window calculation."""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone

from src.models import ProfileStats


class ProfileError(Exception):
    """Raised when profile fetching fails."""

    pass


def compute_search_window_cutoff(created_utc: float) -> float:
    """Compute cutoff timestamp: account creation date rounded down to start of day UTC.

    The cutoff is the beginning of the calendar day (00:00:00 UTC) on which the
    account was created. This ensures the search window covers the full day of
    account creation.

    Args:
        created_utc: Unix timestamp of account creation.

    Returns:
        Unix timestamp representing 00:00:00 UTC of the creation day.
    """
    dt = datetime.fromtimestamp(created_utc, tz=timezone.utc)
    start_of_day = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_of_day.timestamp()


def compute_account_age_days(created_utc: float, now: float | None = None) -> int:
    """Calculate account age as the ceiling of days since creation.

    Args:
        created_utc: Unix timestamp of account creation.
        now: Current Unix timestamp. Defaults to time.time() if not provided.

    Returns:
        Account age in whole days, rounded up (ceiling).
    """
    if now is None:
        now = time.time()
    seconds_since_creation = now - created_utc
    days = seconds_since_creation / 86400.0
    return math.ceil(days)


def fetch_profile(client, username: str) -> ProfileStats:
    """Fetch user profile from Reddit API and compute stats.

    Args:
        client: A RedditAPIClient instance with a get_user_about method.
        username: The Reddit username to look up.

    Returns:
        ProfileStats with account metadata and statistics.

    Raises:
        ProfileError: If the account is not found, creation date is missing,
            or the API returns an error.
    """
    try:
        data = client.get_user_about(username)
    except Exception as e:
        error_msg = str(e)
        if "404" in error_msg or "not found" in error_msg.lower():
            raise ProfileError(
                f"Error: Account not found - No Reddit account exists with username '{username}'"
            ) from e
        raise ProfileError(
            f"Error: API error - Could not retrieve account statistics for '{username}': {error_msg}"
        ) from e

    # Extract the user data from the response
    # Reddit API returns {"kind": "t2", "data": {...}}
    if isinstance(data, dict) and "data" in data:
        user_data = data["data"]
    else:
        user_data = data

    # Validate that creation date is present
    created_utc = user_data.get("created_utc")
    if created_utc is None:
        raise ProfileError(
            "Error: Missing creation date - Account age could not be established "
            f"for '{username}'"
        )

    created_utc = float(created_utc)

    # Extract comment and post counts
    comment_count = int(user_data.get("comment_karma", 0))
    post_count = int(user_data.get("link_karma", 0))

    # Calculate account age
    account_age_days = compute_account_age_days(created_utc)

    return ProfileStats(
        username=username,
        account_age_days=account_age_days,
        comment_count=comment_count,
        post_count=post_count,
        created_utc=created_utc,
        account_dump=user_data,
    )
