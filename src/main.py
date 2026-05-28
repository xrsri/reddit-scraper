"""CLI entry point for the Reddit Scraper."""

from __future__ import annotations

import argparse
import sys
import time

from src.api_client import RedditAPIClient, RateLimitExceededError, RedditAPIError
from src.models import Report
from src.profile import ProfileError, compute_search_window_cutoff, fetch_profile
from src.report import generate_report
from src.retriever import retrieve_user_content
from src.validator import validate_input


def _build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser."""
    parser = argparse.ArgumentParser(
        prog="reddit-scraper",
        description="Scrape a Reddit user's activity across specified subreddits.",
    )
    parser.add_argument(
        "--username",
        required=True,
        help="Reddit username to analyze (without u/ prefix)",
    )
    parser.add_argument(
        "--subreddits",
        required=True,
        nargs="+",
        help="One or more subreddit names to search (without r/ prefix)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Limit search to the last N days (default: account age)",
    )
    return parser


def main() -> int:
    """Entry point. Returns exit code 0 on success, 1 on fatal error."""
    parser = _build_parser()
    args = parser.parse_args()

    username: str = args.username
    subreddits: list[str] = args.subreddits
    days_limit: int | None = args.days

    # Step 1: Validate inputs
    errors = validate_input(username, subreddits)
    if errors:
        for error in errors:
            print(f"Error: Invalid input - {error.message}", file=sys.stderr)
        return 1

    # Step 2: Fetch profile
    try:
        with RedditAPIClient() as client:
            profile_stats = fetch_profile(client, username)

            # Step 3: Compute search window cutoff
            if days_limit is not None:
                # Use explicit days limit instead of account age
                cutoff = time.time() - (days_limit * 86400)
            else:
                cutoff = compute_search_window_cutoff(profile_stats.created_utc)

            # Step 4: Retrieve content
            subreddit_results = retrieve_user_content(
                client, username, subreddits, cutoff
            )
    except ProfileError as e:
        print(str(e), file=sys.stderr)
        return 1
    except RateLimitExceededError as e:
        print(f"Error: Rate limit exceeded - {e}", file=sys.stderr)
        return 1
    except RedditAPIError as e:
        print(f"Error: API error - {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error: Unexpected error - {e}", file=sys.stderr)
        return 1

    # Step 5: Determine failed subreddits (graceful degradation)
    failed_subreddits = [
        result.subreddit
        for result in subreddit_results
        if result.error is not None
    ]

    # Step 6: Generate and output report
    report = Report(
        profile_stats=profile_stats,
        subreddit_results=subreddit_results,
        failed_subreddits=failed_subreddits,
    )

    report_text = generate_report(report)
    print(report_text, end="")

    return 0


if __name__ == "__main__":
    sys.exit(main())
