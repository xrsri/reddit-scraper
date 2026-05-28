"""Tests for report generation."""

from src.models import ContentItem, ProfileStats, Report, SubredditResult
from src.report import (
    format_account_dump_section,
    format_content_section,
    format_failed_subreddits_section,
    format_profile_section,
    format_summary_section,
    generate_report,
)


def _make_profile_stats(**kwargs) -> ProfileStats:
    """Helper to create ProfileStats with defaults."""
    defaults = {
        "username": "testuser",
        "account_age_days": 365,
        "comment_count": 100,
        "post_count": 50,
        "created_utc": 1600000000.0,
        "account_dump": {"id": "abc123", "name": "testuser"},
    }
    defaults.update(kwargs)
    return ProfileStats(**defaults)


def _make_content_item(permalink: str, subreddit: str, content_type: str) -> ContentItem:
    """Helper to create a ContentItem."""
    return ContentItem(
        permalink=permalink,
        subreddit=subreddit,
        created_utc=1700000000.0,
        content_type=content_type,
    )


class TestFormatProfileSection:
    def test_includes_username(self):
        stats = _make_profile_stats(username="john_doe")
        result = format_profile_section(stats)
        assert "Username: john_doe" in result

    def test_includes_account_age(self):
        stats = _make_profile_stats(account_age_days=42)
        result = format_profile_section(stats)
        assert "Account Age: 42 days" in result

    def test_includes_comment_count(self):
        stats = _make_profile_stats(comment_count=200)
        result = format_profile_section(stats)
        assert "Total Comments: 200" in result

    def test_includes_post_count(self):
        stats = _make_profile_stats(post_count=75)
        result = format_profile_section(stats)
        assert "Total Posts: 75" in result

    def test_has_section_header(self):
        stats = _make_profile_stats()
        result = format_profile_section(stats)
        assert "=== Profile_Stats ===" in result


class TestFormatAccountDumpSection:
    def test_has_section_header(self):
        stats = _make_profile_stats()
        result = format_account_dump_section(stats)
        assert "=== Account_Dump ===" in result

    def test_includes_dump_data(self):
        stats = _make_profile_stats(account_dump={"id": "xyz", "karma": 1000})
        result = format_account_dump_section(stats)
        assert "id: xyz" in result
        assert "karma: 1000" in result

    def test_empty_dump(self):
        stats = _make_profile_stats(account_dump={})
        result = format_account_dump_section(stats)
        assert "No account dump data available." in result


class TestFormatContentSection:
    def test_posts_section_header(self):
        results = []
        output = format_content_section(results, "post")
        assert "=== Posts ===" in output

    def test_comments_section_header(self):
        results = []
        output = format_content_section(results, "comment")
        assert "=== Comments ===" in output

    def test_groups_by_subreddit_alphabetically(self):
        results = [
            SubredditResult(
                subreddit="python",
                posts=[_make_content_item("/r/python/post1", "python", "post")],
                comments=[],
            ),
            SubredditResult(
                subreddit="AskReddit",
                posts=[_make_content_item("/r/AskReddit/post1", "AskReddit", "post")],
                comments=[],
            ),
        ]
        output = format_content_section(results, "post")
        ask_pos = output.index("r/AskReddit")
        python_pos = output.index("r/python")
        assert ask_pos < python_pos

    def test_no_content_message(self):
        results = [
            SubredditResult(subreddit="python", posts=[], comments=[]),
        ]
        output = format_content_section(results, "post")
        assert "No posts found." in output

    def test_permalinks_listed(self):
        results = [
            SubredditResult(
                subreddit="python",
                posts=[
                    _make_content_item("/r/python/comments/abc/my_post", "python", "post"),
                ],
                comments=[],
            ),
        ]
        output = format_content_section(results, "post")
        assert "/r/python/comments/abc/my_post" in output


class TestFormatSummarySection:
    def test_has_section_header(self):
        output = format_summary_section([])
        assert "=== Summary ===" in output

    def test_counts_posts_and_comments(self):
        results = [
            SubredditResult(
                subreddit="python",
                posts=[
                    _make_content_item("/r/python/post1", "python", "post"),
                    _make_content_item("/r/python/post2", "python", "post"),
                ],
                comments=[
                    _make_content_item("/r/python/comment1", "python", "comment"),
                ],
            ),
        ]
        output = format_summary_section(results)
        assert "r/python: 2 posts, 1 comments" in output

    def test_sorted_alphabetically(self):
        results = [
            SubredditResult(subreddit="zebra", posts=[], comments=[]),
            SubredditResult(subreddit="alpha", posts=[], comments=[]),
        ]
        output = format_summary_section(results)
        alpha_pos = output.index("r/alpha")
        zebra_pos = output.index("r/zebra")
        assert alpha_pos < zebra_pos


class TestFormatFailedSubredditsSection:
    def test_has_section_header(self):
        output = format_failed_subreddits_section([])
        assert "=== Failed Subreddits ===" in output

    def test_no_failures(self):
        output = format_failed_subreddits_section([])
        assert "None" in output

    def test_lists_failed_subreddits(self):
        output = format_failed_subreddits_section(["private_sub", "banned_sub"])
        assert "r/banned_sub: retrieval failed" in output
        assert "r/private_sub: retrieval failed" in output


class TestGenerateReport:
    def test_includes_profile_section(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[],
        )
        output = generate_report(report)
        assert "=== Profile_Stats ===" in output

    def test_includes_account_dump_section(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[],
        )
        output = generate_report(report)
        assert "=== Account_Dump ===" in output

    def test_empty_results_shows_zero_message(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[
                SubredditResult(subreddit="python", posts=[], comments=[]),
            ],
        )
        output = generate_report(report)
        assert "Zero posts and zero comments were found" in output

    def test_with_content_shows_posts_and_comments_sections(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[
                SubredditResult(
                    subreddit="python",
                    posts=[_make_content_item("/r/python/post1", "python", "post")],
                    comments=[_make_content_item("/r/python/comment1", "python", "comment")],
                ),
            ],
        )
        output = generate_report(report)
        assert "=== Posts ===" in output
        assert "=== Comments ===" in output
        assert "/r/python/post1" in output
        assert "/r/python/comment1" in output

    def test_includes_summary_section(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[
                SubredditResult(
                    subreddit="python",
                    posts=[_make_content_item("/r/python/post1", "python", "post")],
                    comments=[],
                ),
            ],
        )
        output = generate_report(report)
        assert "=== Summary ===" in output

    def test_includes_failed_subreddits_when_present(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[],
            failed_subreddits=["private_sub"],
        )
        output = generate_report(report)
        assert "=== Failed Subreddits ===" in output
        assert "r/private_sub: retrieval failed" in output

    def test_no_failed_section_when_no_failures(self):
        report = Report(
            profile_stats=_make_profile_stats(),
            subreddit_results=[],
            failed_subreddits=[],
        )
        output = generate_report(report)
        assert "=== Failed Subreddits ===" not in output

    def test_empty_results_still_shows_profile_stats(self):
        """Requirement 6.8: empty results still output profile stats."""
        stats = _make_profile_stats(
            username="empty_user",
            account_age_days=10,
            comment_count=0,
            post_count=0,
        )
        report = Report(
            profile_stats=stats,
            subreddit_results=[],
        )
        output = generate_report(report)
        assert "=== Profile_Stats ===" in output
        assert "Username: empty_user" in output
        assert "Account Age: 10 days" in output
        assert "=== Account_Dump ===" in output
