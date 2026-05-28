"""Report generation and formatting."""

from __future__ import annotations

from src.models import ProfileStats, Report, SubredditResult


def format_profile_section(stats: ProfileStats) -> str:
    """Format the Profile_Stats section.

    Includes account age in days, total comment count, and total post count.

    Args:
        stats: ProfileStats instance with account metadata.

    Returns:
        Formatted string for the Profile_Stats section.
    """
    lines = [
        "=== Profile_Stats ===",
        f"Username: {stats.username}",
        f"Account Age: {stats.account_age_days} days",
        f"Total Comments: {stats.comment_count}",
        f"Total Posts: {stats.post_count}",
    ]
    return "\n".join(lines)


def format_account_dump_section(stats: ProfileStats) -> str:
    """Format the Account_Dump section.

    Outputs the complete account status information from the Reddit API.

    Args:
        stats: ProfileStats instance containing the account_dump dict.

    Returns:
        Formatted string for the Account_Dump section.
    """
    lines = ["=== Account_Dump ==="]
    if stats.account_dump:
        for key, value in sorted(stats.account_dump.items()):
            lines.append(f"  {key}: {value}")
    else:
        lines.append("  No account dump data available.")
    return "\n".join(lines)


def format_content_section(
    results: list[SubredditResult],
    content_type: str,
) -> str:
    """Format posts or comments section, grouped alphabetically by subreddit.

    Groups permalink URLs by subreddit name in alphabetical order.
    Only includes subreddits that have content of the specified type.

    Args:
        results: List of SubredditResult instances.
        content_type: Either "post" or "comment".

    Returns:
        Formatted string for the posts or comments section.
    """
    section_label = "Posts" if content_type == "post" else "Comments"
    lines = [f"=== {section_label} ==="]

    # Collect subreddits that have content of this type, sorted alphabetically
    subreddit_items: dict[str, list[str]] = {}
    for result in results:
        items = result.posts if content_type == "post" else result.comments
        if items:
            sub_name = result.subreddit
            permalinks = sorted(item.permalink for item in items)
            subreddit_items[sub_name] = permalinks

    if not subreddit_items:
        lines.append(f"  No {content_type}s found.")
        return "\n".join(lines)

    for subreddit in sorted(subreddit_items.keys(), key=str.lower):
        lines.append(f"  r/{subreddit}:")
        for permalink in subreddit_items[subreddit]:
            lines.append(f"    {permalink}")

    return "\n".join(lines)


def format_summary_section(results: list[SubredditResult]) -> str:
    """Format summary counts per subreddit.

    Shows the number of posts and comments found for each subreddit.

    Args:
        results: List of SubredditResult instances.

    Returns:
        Formatted string for the summary section.
    """
    lines = ["=== Summary ==="]

    # Sort subreddits alphabetically (case-insensitive)
    sorted_results = sorted(results, key=lambda r: r.subreddit.lower())

    for result in sorted_results:
        post_count = len(result.posts)
        comment_count = len(result.comments)
        lines.append(
            f"  r/{result.subreddit}: {post_count} posts, {comment_count} comments"
        )

    return "\n".join(lines)


def format_failed_subreddits_section(failed_subreddits: list[str]) -> str:
    """Format the failed subreddits indication.

    Args:
        failed_subreddits: List of subreddit names that failed during retrieval.

    Returns:
        Formatted string indicating which subreddits failed.
    """
    lines = ["=== Failed Subreddits ==="]
    if failed_subreddits:
        for sub in sorted(failed_subreddits, key=str.lower):
            lines.append(f"  r/{sub}: retrieval failed")
    else:
        lines.append("  None")
    return "\n".join(lines)


def generate_report(report: Report) -> str:
    """Generate human-readable report string.

    Produces a complete report with labeled sections for Profile_Stats,
    Account_Dump, Posts, Comments, Summary, and Failed Subreddits.

    Handles the empty results case by showing profile stats and a message
    indicating zero posts and zero comments were found.

    Args:
        report: Report instance containing profile stats and subreddit results.

    Returns:
        Complete formatted report as a string.
    """
    sections: list[str] = []

    # Profile Stats section (always included)
    sections.append(format_profile_section(report.profile_stats))

    # Account Dump section (always included)
    sections.append(format_account_dump_section(report.profile_stats))

    # Check if there are any results at all
    total_posts = sum(len(r.posts) for r in report.subreddit_results)
    total_comments = sum(len(r.comments) for r in report.subreddit_results)

    if total_posts == 0 and total_comments == 0:
        sections.append(
            "=== Results ===\n"
            "  Zero posts and zero comments were found across all specified subreddits."
        )
    else:
        # Posts section
        sections.append(
            format_content_section(report.subreddit_results, "post")
        )

        # Comments section
        sections.append(
            format_content_section(report.subreddit_results, "comment")
        )

    # Summary section
    sections.append(format_summary_section(report.subreddit_results))

    # Failed subreddits section (only if there are failures)
    if report.failed_subreddits:
        sections.append(
            format_failed_subreddits_section(report.failed_subreddits)
        )

    return "\n\n".join(sections) + "\n"
