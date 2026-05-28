"""Content retrieval and filtering logic.

Uses a dual strategy:
1. First tries fetching from the user's profile endpoints (fast but may be
   blocked for NSFW/hidden profiles).
2. If the profile returns no results, falls back to searching each subreddit
   directly using Reddit's search API with author:username queries.
"""

from __future__ import annotations

import sys

from src.api_client import RedditAPIClient, RedditAPIError, RateLimitExceededError
from src.models import ContentItem, SubredditResult


def filter_by_subreddit_and_time(
    items: list[dict],
    target_subreddits: set[str],
    cutoff_timestamp: float,
) -> list[ContentItem]:
    """Filter raw API items by subreddit membership and time window.

    Includes items whose subreddit matches one of the target subreddits
    (case-insensitive) AND whose created_utc is >= cutoff_timestamp.

    Args:
        items: Raw item dicts from the Reddit API.
        target_subreddits: Set of subreddit names to match (case-insensitive).
        cutoff_timestamp: Unix timestamp; items with created_utc < this are excluded.

    Returns:
        List of ContentItem instances that pass both filters.
    """
    target_lower = {s.lower() for s in target_subreddits}
    result: list[ContentItem] = []

    for item in items:
        data = item.get("data", item) if isinstance(item, dict) else item

        subreddit = data.get("subreddit", "")
        created_utc = float(data.get("created_utc", 0.0))
        permalink = data.get("permalink", "")
        kind = item.get("kind", "")

        if kind == "t1":
            content_type = "comment"
        elif kind == "t3":
            content_type = "post"
        else:
            content_type = data.get("content_type", "comment")

        if subreddit.lower() not in target_lower:
            continue

        if created_utc < cutoff_timestamp:
            continue

        result.append(
            ContentItem(
                permalink=permalink,
                subreddit=subreddit,
                created_utc=created_utc,
                content_type=content_type,
            )
        )

    return result


def filter_by_author_and_time(
    items: list[dict],
    username: str,
    cutoff_timestamp: float,
    content_type: str,
) -> list[ContentItem]:
    """Filter raw API items by author and time window.

    Args:
        items: Raw item dicts from the Reddit API.
        username: Target username to match (case-insensitive).
        cutoff_timestamp: Unix timestamp; items older than this are excluded.
        content_type: "post" or "comment".

    Returns:
        List of ContentItem instances matching the author and time window.
    """
    username_lower = username.lower()
    result: list[ContentItem] = []

    for item in items:
        data = item.get("data", item) if isinstance(item, dict) else item

        author = data.get("author", "")
        created_utc = float(data.get("created_utc", 0.0))
        permalink = data.get("permalink", "")
        subreddit = data.get("subreddit", "")

        if author.lower() != username_lower:
            continue

        if created_utc < cutoff_timestamp:
            continue

        result.append(
            ContentItem(
                permalink=permalink,
                subreddit=subreddit,
                created_utc=created_utc,
                content_type=content_type,
            )
        )

    return result


def _fetch_all_user_items(
    client: RedditAPIClient,
    username: str,
    fetch_fn: str,
    target_subreddits: set[str],
    cutoff_timestamp: float,
) -> list[ContentItem]:
    """Paginate through user profile endpoints and filter items."""
    all_items: list[ContentItem] = []
    after: str | None = None
    method = getattr(client, fetch_fn)

    while True:
        response = method(username, after=after)
        listing_data = response.get("data", {})
        children = listing_data.get("children", [])

        if not children:
            break

        filtered = filter_by_subreddit_and_time(
            children, target_subreddits, cutoff_timestamp
        )
        all_items.extend(filtered)

        oldest_on_page = min(
            (child.get("data", {}).get("created_utc", 0.0) for child in children),
            default=0.0,
        )
        if oldest_on_page < cutoff_timestamp:
            break

        after = listing_data.get("after")
        if after is None:
            break

    return all_items


def _search_subreddit_for_user_posts(
    client: RedditAPIClient,
    subreddit: str,
    username: str,
    cutoff_timestamp: float,
    time_filter: str = "all",
) -> list[ContentItem]:
    """Search a subreddit for posts by a specific user.

    Uses two approaches:
    1. Reddit's search API with author:username query.
    2. Scanning the subreddit's /new feed directly (catches NSFW posts
       that search may not index).

    Paginates through all results within the time window.
    Deduplicates by permalink.
    """
    all_posts: list[ContentItem] = []
    seen_permalinks: set[str] = set()
    after: str | None = None
    query = f"author:{username}"

    # Approach 1: Search API
    while True:
        response = client.search_subreddit(
            subreddit, query, after=after, sort="new", time_filter=time_filter
        )
        listing_data = response.get("data", {})
        children = listing_data.get("children", [])

        if not children:
            break

        for child in children:
            data = child.get("data", {})
            created_utc = float(data.get("created_utc", 0.0))
            permalink = data.get("permalink", "")

            if created_utc < cutoff_timestamp:
                continue

            if permalink not in seen_permalinks:
                seen_permalinks.add(permalink)
                all_posts.append(
                    ContentItem(
                        permalink=permalink,
                        subreddit=data.get("subreddit", subreddit),
                        created_utc=created_utc,
                        content_type="post",
                    )
                )

        oldest_on_page = min(
            (child.get("data", {}).get("created_utc", 0.0) for child in children),
            default=0.0,
        )
        if oldest_on_page < cutoff_timestamp:
            break

        after = listing_data.get("after")
        if after is None:
            break

    # Approach 2: Scan /new feed directly
    after = None
    pages_scanned = 0
    max_pages = 3  # Limit to ~300 posts per subreddit
    while True:
        response = client.get_subreddit_new(subreddit, after=after)
        listing_data = response.get("data", {})
        children = listing_data.get("children", [])

        if not children:
            break

        pages_scanned += 1

        for child in children:
            data = child.get("data", {})
            author = data.get("author", "")
            created_utc = float(data.get("created_utc", 0.0))
            permalink = data.get("permalink", "")

            if author.lower() != username.lower():
                continue

            if created_utc < cutoff_timestamp:
                continue

            if permalink not in seen_permalinks:
                seen_permalinks.add(permalink)
                all_posts.append(
                    ContentItem(
                        permalink=permalink,
                        subreddit=data.get("subreddit", subreddit),
                        created_utc=created_utc,
                        content_type="post",
                    )
                )

        oldest_on_page = min(
            (child.get("data", {}).get("created_utc", 0.0) for child in children),
            default=0.0,
        )
        if oldest_on_page < cutoff_timestamp:
            break

        if pages_scanned >= max_pages:
            break

        after = listing_data.get("after")
        if after is None:
            break

    return all_posts


def _scan_subreddit_comments_for_user(
    client: RedditAPIClient,
    subreddit: str,
    username: str,
    cutoff_timestamp: float,
) -> list[ContentItem]:
    """Scan a subreddit's comment stream for comments by a specific user.

    Paginates through /r/{subreddit}/comments.json looking for the target user.
    Stops when items are older than the cutoff or after max pages.
    """
    all_comments: list[ContentItem] = []
    after: str | None = None
    pages_scanned = 0
    max_pages = 3  # Limit to ~300 comments per subreddit

    while True:
        response = client.get_subreddit_comments(subreddit, after=after)
        listing_data = response.get("data", {})
        children = listing_data.get("children", [])

        if not children:
            break

        pages_scanned += 1

        filtered = filter_by_author_and_time(
            children, username, cutoff_timestamp, "comment"
        )
        all_comments.extend(filtered)

        oldest_on_page = min(
            (child.get("data", {}).get("created_utc", 0.0) for child in children),
            default=0.0,
        )
        if oldest_on_page < cutoff_timestamp:
            break

        if pages_scanned >= max_pages:
            break

        after = listing_data.get("after")
        if after is None:
            break

    return all_comments


def retrieve_user_content(
    client: RedditAPIClient,
    username: str,
    subreddits: list[str],
    cutoff_timestamp: float,
) -> list[SubredditResult]:
    """Retrieve all posts and comments for a user in specified subreddits.

    Uses a dual strategy:
    1. First tries the user's profile endpoints (fast).
    2. If profile returns nothing (hidden/NSFW), falls back to scanning
       each subreddit directly using search and comment streams.

    Each subreddit is processed independently; errors in one don't block others.

    Args:
        client: RedditAPIClient instance.
        username: Reddit username.
        subreddits: List of subreddit names to search.
        cutoff_timestamp: Unix timestamp; content older than this is excluded.

    Returns:
        List of SubredditResult, one per requested subreddit.
    """
    target_subreddits = set(subreddits)

    # Strategy 1: Try user profile endpoints first
    profile_comments: list[ContentItem] = []
    profile_posts: list[ContentItem] = []
    profile_accessible = True

    try:
        profile_posts = _fetch_all_user_items(
            client, username, "get_user_posts",
            target_subreddits, cutoff_timestamp,
        )
        profile_comments = _fetch_all_user_items(
            client, username, "get_user_comments",
            target_subreddits, cutoff_timestamp,
        )
    except (RedditAPIError, RateLimitExceededError):
        profile_accessible = False

    # If profile returned results, use them
    if profile_posts or profile_comments:
        print("  [Using user profile data]", file=sys.stderr)
        results: list[SubredditResult] = []
        for subreddit in subreddits:
            sub_lower = subreddit.lower()
            sub_posts = [i for i in profile_posts if i.subreddit.lower() == sub_lower]
            sub_comments = [i for i in profile_comments if i.subreddit.lower() == sub_lower]
            results.append(SubredditResult(
                subreddit=subreddit, posts=sub_posts, comments=sub_comments, error=None
            ))
        return results

    # Strategy 2: Profile returned nothing — scan subreddits directly
    print("  [Profile hidden/empty — scanning subreddits directly]", file=sys.stderr)
    results = []

    for subreddit in subreddits:
        sub_posts: list[ContentItem] = []
        sub_comments: list[ContentItem] = []
        error: str | None = None

        # Search for posts by this user in the subreddit
        try:
            print(f"  Searching r/{subreddit} for posts by u/{username}...", file=sys.stderr)
            sub_posts = _search_subreddit_for_user_posts(
                client, subreddit, username, cutoff_timestamp, time_filter="all"
            )
        except RedditAPIError as e:
            error = f"Error searching posts in r/{subreddit}: {e}"
        except RateLimitExceededError as e:
            error = f"Rate limit during post search in r/{subreddit}: {e}"
        except Exception as e:
            error = f"Error searching posts in r/{subreddit}: {e}"

        # Scan comments in the subreddit for this user
        try:
            print(f"  Scanning r/{subreddit} comments for u/{username}...", file=sys.stderr)
            sub_comments = _scan_subreddit_comments_for_user(
                client, subreddit, username, cutoff_timestamp
            )
        except RedditAPIError as e:
            err_msg = f"Error scanning comments in r/{subreddit}: {e}"
            error = f"{error}; {err_msg}" if error else err_msg
        except RateLimitExceededError as e:
            err_msg = f"Rate limit during comment scan in r/{subreddit}: {e}"
            error = f"{error}; {err_msg}" if error else err_msg
        except Exception as e:
            err_msg = f"Error scanning comments in r/{subreddit}: {e}"
            error = f"{error}; {err_msg}" if error else err_msg

        results.append(SubredditResult(
            subreddit=subreddit,
            posts=sub_posts,
            comments=sub_comments,
            error=error,
        ))

    return results
