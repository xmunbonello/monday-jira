"""Configuration: load environment variables and the Jira->Monday status map.

Values are read at import time but only *validated* when `validate()` is called
(at the start of a command), so `python sync.py --help` works without a filled-in
.env.
"""
import os

from dotenv import load_dotenv

load_dotenv()

# ---- Monday ----
MONDAY_API_TOKEN = os.getenv("MONDAY_API_TOKEN", "")
MONDAY_BOARD_ID = os.getenv("MONDAY_BOARD_ID", "")
MONDAY_STATUS_COLUMN_ID = os.getenv("MONDAY_STATUS_COLUMN_ID", "status")
MONDAY_JIRA_KEY_COLUMN_ID = os.getenv("MONDAY_JIRA_KEY_COLUMN_ID", "")
# Optional: blank means "read attachments from all file columns".
MONDAY_FILES_COLUMN_ID = os.getenv("MONDAY_FILES_COLUMN_ID") or None
# Optional: a long-text/text column whose contents become the Jira description
# body (attachment text is appended after it). Blank = attachments only.
MONDAY_DESCRIPTION_COLUMN_ID = os.getenv("MONDAY_DESCRIPTION_COLUMN_ID") or None
# Optional: only push items whose this status column equals MONDAY_ESSENTIAL_LABEL
# (e.g. the "Essential for launch?" column). Blank = push every item.
MONDAY_ESSENTIAL_COLUMN_ID = os.getenv("MONDAY_ESSENTIAL_COLUMN_ID") or None
MONDAY_ESSENTIAL_LABEL = os.getenv("MONDAY_ESSENTIAL_LABEL") or "YES"
# Optional: a status column (e.g. "Category/Area") whose label decides the Jira
# issue type via CATEGORY_ISSUETYPE_MAP. Blank = always use JIRA_ISSUE_TYPE.
MONDAY_CATEGORY_COLUMN_ID = os.getenv("MONDAY_CATEGORY_COLUMN_ID") or None

# ---- Jira ----
JIRA_BASE_URL = (os.getenv("JIRA_BASE_URL", "")).rstrip("/")
JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY", "")
# Fallback issue type when the Category/Area doesn't map to anything below.
JIRA_ISSUE_TYPE = os.getenv("JIRA_ISSUE_TYPE") or "Task"
JIRA_ASSIGNEE_ACCOUNT_ID = os.getenv("JIRA_ASSIGNEE_ACCOUNT_ID", "")
# Optional.
JIRA_BACKLOG_STATUS = os.getenv("JIRA_BACKLOG_STATUS") or None

# Always needed (Monday reads/writes).
_REQUIRED_MONDAY = [
    "MONDAY_API_TOKEN",
    "MONDAY_BOARD_ID",
    "MONDAY_STATUS_COLUMN_ID",
    "MONDAY_JIRA_KEY_COLUMN_ID",
]
# Needed once we actually talk to Jira (not for a dry run).
_REQUIRED_JIRA = [
    "JIRA_BASE_URL",
    "JIRA_EMAIL",
    "JIRA_API_TOKEN",
    "JIRA_PROJECT_KEY",
    "JIRA_ASSIGNEE_ACCOUNT_ID",
]
# Back-compat alias.
_REQUIRED = _REQUIRED_MONDAY + _REQUIRED_JIRA


def validate(require_jira: bool = True) -> None:
    """Raise if any required environment variable is missing."""
    names = _REQUIRED_MONDAY + (_REQUIRED_JIRA if require_jira else [])
    missing = [name for name in names if not globals().get(name)]
    if missing:
        raise RuntimeError(
            "Missing required environment variable(s): "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill it in."
        )


# Maps a Monday "Category/Area" label -> Jira issue type. Labels not listed here
# (Feature Request, Others, Content Review, Casino Request, ...) fall back to
# JIRA_ISSUE_TYPE ("Task"). Matching is case-insensitive.
CATEGORY_ISSUETYPE_MAP = {
    "Incident / Bug Report": "Bug",
}
_CATEGORY_LOOKUP = {k.casefold(): v for k, v in CATEGORY_ISSUETYPE_MAP.items()}


def resolve_issue_type(category_label) -> str:
    """Pick the Jira issue type for a Monday item from its Category/Area label."""
    if category_label:
        mapped = _CATEGORY_LOOKUP.get(category_label.strip().casefold())
        if mapped:
            return mapped
    return JIRA_ISSUE_TYPE


# Maps a Jira status name -> the Monday status label to set during `sync-status`.
# Edit this to match your board's labels exactly (labels are case-sensitive on
# Monday). Statuses not listed here are skipped (and logged) rather than guessed.
# Left = Jira workflow status name, right = a real Monday label on this board
# (To Do / In Development / Waiting for approval / Done / Stuck / Rejected /
# Qualifications / Not Approved). Adjust the left side to match your Jira
# project's actual workflow statuses.
STATUS_MAP = {
    "Backlog": "To Do",
    "To Do": "To Do",
    "Selected for Development": "To Do",
    "In Progress": "In Development",
    "In Development": "In Development",
    "In Review": "Waiting for approval",
    "Done": "Done",
    "Closed": "Done",
    "Rejected": "Rejected",
}
