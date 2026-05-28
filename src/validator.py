"""Input validation for username and subreddit names."""

from __future__ import annotations

import re

from src.models import ValidationError

# Username: 3-20 characters, letters, numbers, underscores, hyphens
_USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_-]+$")
_USERNAME_MIN_LENGTH = 3
_USERNAME_MAX_LENGTH = 20

# Subreddit: 3-21 characters, letters, numbers, underscores only
_SUBREDDIT_PATTERN = re.compile(r"^[a-zA-Z0-9_]+$")
_SUBREDDIT_MIN_LENGTH = 3
_SUBREDDIT_MAX_LENGTH = 21

# Maximum number of subreddits allowed
_MAX_SUBREDDITS = 25


def validate_username(username: str) -> list[ValidationError]:
    """Validate username format: 3-20 chars, [a-zA-Z0-9_-] only, non-empty/non-whitespace.

    Returns a list of ValidationError instances describing any issues found.
    """
    errors: list[ValidationError] = []

    if not username or username.isspace():
        errors.append(
            ValidationError(
                field="username",
                message="Username is required and cannot be empty or whitespace-only",
            )
        )
        return errors

    if len(username) < _USERNAME_MIN_LENGTH or len(username) > _USERNAME_MAX_LENGTH:
        errors.append(
            ValidationError(
                field="username",
                message=(
                    f"Username must be between {_USERNAME_MIN_LENGTH} and "
                    f"{_USERNAME_MAX_LENGTH} characters, got {len(username)}"
                ),
            )
        )

    if not _USERNAME_PATTERN.match(username):
        errors.append(
            ValidationError(
                field="username",
                message=(
                    "Username must contain only letters, numbers, "
                    "underscores, or hyphens"
                ),
            )
        )

    return errors


def validate_subreddits(subreddits: list[str]) -> list[ValidationError]:
    """Validate subreddit list: 1-25 entries, each 3-21 chars, [a-zA-Z0-9_] only.

    Returns a list of ValidationError instances describing any issues found.
    """
    errors: list[ValidationError] = []

    if not subreddits:
        errors.append(
            ValidationError(
                field="subreddits",
                message="At least one subreddit is required",
            )
        )
        return errors

    if len(subreddits) > _MAX_SUBREDDITS:
        errors.append(
            ValidationError(
                field="subreddits",
                message=(
                    f"Maximum number of subreddits allowed is {_MAX_SUBREDDITS}, "
                    f"got {len(subreddits)}"
                ),
            )
        )

    for subreddit in subreddits:
        if len(subreddit) < _SUBREDDIT_MIN_LENGTH or len(subreddit) > _SUBREDDIT_MAX_LENGTH:
            errors.append(
                ValidationError(
                    field="subreddits",
                    message=(
                        f"Subreddit '{subreddit}' must be between "
                        f"{_SUBREDDIT_MIN_LENGTH} and {_SUBREDDIT_MAX_LENGTH} "
                        f"characters, got {len(subreddit)}"
                    ),
                )
            )
        elif not _SUBREDDIT_PATTERN.match(subreddit):
            errors.append(
                ValidationError(
                    field="subreddits",
                    message=(
                        f"Subreddit '{subreddit}' must contain only letters, "
                        f"numbers, or underscores"
                    ),
                )
            )

    return errors


def validate_input(username: str, subreddits: list[str]) -> list[ValidationError]:
    """Run all validations and return combined errors.

    Validates both the username and subreddit list, returning all errors found.
    """
    errors: list[ValidationError] = []
    errors.extend(validate_username(username))
    errors.extend(validate_subreddits(subreddits))
    return errors
