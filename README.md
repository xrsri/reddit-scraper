# Reddit Scraper

A CLI tool that scrapes a Reddit user's activity across specified subreddits. Given a username and a list of subreddits, it retrieves profile statistics and collects all posts and comments made by that user within those communities — even when the user's profile is hidden (NSFW/private).

## Features

- Retrieves full account profile stats (age, karma, account dump)
- Collects all user posts and comments from specified subreddits
- **Dual retrieval strategy**: tries user profile first, falls back to scanning subreddits directly when profile is hidden/NSFW
- Time-bounds the search (by account age or custom `--days` flag)
- Handles Reddit API rate limiting with automatic retries
- Graceful degradation — failures in one subreddit don't block others
- Human-readable report output with permalinks grouped by subreddit
- No OAuth or API keys required

## Requirements

- Python 3.10+
- [conda](https://docs.conda.io/) (recommended) or venv for environment management

## Setup

### With conda

> **Important**: You must specify a Python version when creating the conda env, otherwise `pip` won't be available.

```bash
# Create env WITH Python (required for pip to work)
conda create --name redditscraper python=3.10 -y
conda activate redditscraper

# If you already created an env without Python and get "command not found: pip":
conda install -n redditscraper python=3.10 -y
conda activate redditscraper
```

### Install the package

```bash
# Install in editable mode (recommended for development)
pip install -e .

# Or install with dev dependencies (pytest, hypothesis)
pip install -e ".[dev]"
```

### Without conda (using venv)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Running without installing

If you don't want to install the package, you can run directly:

```bash
python3 -m src.main --username <reddit_username> --subreddits <sub1> <sub2> ...
```

## Usage

```bash
reddit-scraper --username <reddit_username> --subreddits <sub1> <sub2> ... [--days N]
```

### Options

| Flag | Required | Description |
|------|----------|-------------|
| `--username` | Yes | Reddit username to analyze (without `u/` prefix) |
| `--subreddits` | Yes | One or more subreddit names (without `r/` prefix) |
| `--days` | No | Limit search to the last N days (default: account age) |

### Examples

```bash
# Single subreddit, default time window (account age)
reddit-scraper --username spez --subreddits announcements

# Multiple subreddits
reddit-scraper --username some_user --subreddits python programming learnpython

# Limit to last 30 days
reddit-scraper --username some_user --subreddits python rust golang --days 30

# Many subreddits (up to 25)
reddit-scraper --username some_user --subreddits sub1 sub2 sub3 sub4 sub5
```

## Output

The tool outputs a structured report to stdout with the following sections:

1. **Profile_Stats** — Account age, total comments, total posts
2. **Account_Dump** — All available account metadata from Reddit
3. **Posts** — Permalink URLs for all posts found, grouped by subreddit (alphabetical)
4. **Comments** — Permalink URLs for all comments found, grouped by subreddit (alphabetical)
5. **Summary** — Post and comment counts per subreddit
6. **Failed Subreddits** — Any subreddits that couldn't be accessed (if applicable)

Progress messages are written to stderr. Exit code is 0 on success, 1 on fatal error.

### Saving output to a file

```bash
# Report to file, progress to terminal
reddit-scraper --username some_user --subreddits python --days 30 > report.txt

# Suppress progress messages
reddit-scraper --username some_user --subreddits python --days 30 2>/dev/null
```

## Input Constraints

| Parameter | Rules |
|-----------|-------|
| Username | 3–20 characters, letters/numbers/underscores/hyphens only |
| Subreddits | 1–25 entries, each 3–21 characters, letters/numbers/underscores only |

## How It Works

1. **Validates inputs** — Checks username and subreddit formats
2. **Fetches profile** — Gets account metadata from Reddit's JSON API
3. **Computes search window** — Uses account creation date (or `--days` flag) as the time boundary
4. **Retrieves content** — Uses a dual strategy:
   - **Strategy 1**: Fetches from the user's profile endpoints (fast, but fails for hidden/NSFW profiles)
   - **Strategy 2**: If profile returns nothing, scans each subreddit directly — searches posts via `author:username` query AND scans the `/new` feed and comment stream
5. **Generates report** — Formats and outputs the results

The scraper uses Reddit's public JSON API (appending `.json` to URLs) — no OAuth or API keys required.

## Limitations

- **Reddit API pagination limit**: Reddit only exposes the most recent ~1000 items per endpoint. Very active users may have older content that's inaccessible.
- **Subreddit scanning depth**: When falling back to subreddit scanning (hidden profiles), the tool scans up to ~300 posts and ~300 comments per subreddit. Very high-volume subreddits may have activity that falls outside this window.
- **Rate limiting**: Unauthenticated requests are limited to ~100 per 10 minutes. Scanning 10 subreddits typically takes 1-3 minutes.
- **NSFW subreddits**: Some NSFW content may not appear in Reddit's search API but will be found via the `/new` feed scan.

## Rate Limiting

The tool automatically handles Reddit's rate limits:
- Waits for the duration specified in rate limit headers (capped at 120 seconds)
- Falls back to a 60-second wait if headers are unparseable
- Aborts after 10 consecutive rate limit responses

## Troubleshooting

### `zsh: command not found: pip`
Your conda environment was created without Python. Fix with:
```bash
conda install -n redditscraper python=3.10 -y
conda deactivate && conda activate redditscraper
```

### `zsh: command not found: reddit-scraper`
The package isn't installed in your current environment. Either:
```bash
pip install -e .
```
Or run directly:
```bash
python3 -m src.main --username ... --subreddits ...
```

### `ModuleNotFoundError: No module named 'src'`
Reinstall the package:
```bash
pip install -e .
```

### Scraper returns zero results for a user you know is active
The user's profile is likely hidden (NSFW/over_18). The scraper will automatically fall back to scanning subreddits directly. If you still see zero results, the posts may be older than the `--days` window or beyond the 300-post scan depth per subreddit.

## Running Tests

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run all tests
pytest

# Run with verbose output
pytest -v

# Run a specific test file
pytest tests/test_profile.py
```

## Project Structure

```
reddit-scraper/
├── src/
│   ├── __init__.py
│   ├── main.py          # CLI entry point
│   ├── models.py        # Shared data models
│   ├── validator.py     # Input validation
│   ├── api_client.py    # Reddit API client with rate limiting
│   ├── profile.py       # Profile fetching & search window calculation
│   ├── retriever.py     # Content retrieval & filtering (dual strategy)
│   └── report.py        # Report generation & formatting
├── tests/
│   ├── test_profile.py
│   ├── test_report.py
│   ├── test_retriever.py
│   └── ...
├── pyproject.toml
└── README.md
```

## License

MIT
