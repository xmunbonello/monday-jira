"""Thin wrapper around the Jira Cloud REST API (v3)."""
import io
from typing import Optional

import requests

import config

_AUTH = (config.JIRA_EMAIL, config.JIRA_API_TOKEN)
_HEADERS = {"Accept": "application/json", "Content-Type": "application/json"}

# Jira's description field accepts only ADF; plain strings are rejected. Cap the
# size so a huge document doesn't blow past Jira's field limit (~32k chars).
_MAX_DESCRIPTION_CHARS = 30000


def _url(path: str) -> str:
    return f"{config.JIRA_BASE_URL}{path}"


def _text_to_adf(text: str) -> dict:
    """Convert plain text to a minimal ADF document: one paragraph per line."""
    text = (text or "").strip()
    if len(text) > _MAX_DESCRIPTION_CHARS:
        text = text[:_MAX_DESCRIPTION_CHARS] + "\n\n[...truncated]"

    content = []
    for line in text.split("\n"):
        if line.strip():
            content.append(
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": line}],
                }
            )
        else:
            content.append({"type": "paragraph", "content": []})
    if not content:
        content = [{"type": "paragraph", "content": []}]

    return {"type": "doc", "version": 1, "content": content}


def create_issue(
    summary: str,
    description_text: str,
    assignee_account_id: Optional[str],
    issue_type: Optional[str] = None,
) -> str:
    """Create an issue in the configured project; return its key (e.g. ENG-123)."""
    fields = {
        "project": {"key": config.JIRA_PROJECT_KEY},
        "summary": summary[:255] if summary else "(no title)",
        "issuetype": {"name": issue_type or config.JIRA_ISSUE_TYPE},
        "description": _text_to_adf(description_text),
    }
    if assignee_account_id:
        fields["assignee"] = {"accountId": assignee_account_id}

    resp = requests.post(
        _url("/rest/api/3/issue"),
        headers=_HEADERS,
        auth=_AUTH,
        json={"fields": fields},
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Jira create_issue failed ({resp.status_code}): {resp.text}")
    return resp.json()["key"]


def transition_to(issue_key: str, status_name: str) -> bool:
    """Transition an issue to the named status if such a transition is available.

    Returns True if a transition was performed, False if no matching transition
    exists (e.g. the issue is already in that status).
    """
    resp = requests.get(
        _url(f"/rest/api/3/issue/{issue_key}/transitions"),
        headers=_HEADERS,
        auth=_AUTH,
        timeout=60,
    )
    resp.raise_for_status()
    transitions = resp.json().get("transitions", [])

    target = status_name.strip().lower()
    match = next(
        (t for t in transitions if t.get("to", {}).get("name", "").lower() == target),
        None,
    )
    if not match:
        return False

    resp = requests.post(
        _url(f"/rest/api/3/issue/{issue_key}/transitions"),
        headers=_HEADERS,
        auth=_AUTH,
        json={"transition": {"id": match["id"]}},
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Jira transition failed ({resp.status_code}): {resp.text}"
        )
    return True


def add_attachment(issue_key: str, filename: str, data: bytes) -> None:
    """Attach a file (image, etc.) to an existing issue."""
    # Multipart upload: do NOT set Content-Type (requests builds the boundary);
    # the X-Atlassian-Token header is required to bypass XSRF checks.
    headers = {"Accept": "application/json", "X-Atlassian-Token": "no-check"}
    files = {"file": (filename or "attachment", io.BytesIO(data))}
    resp = requests.post(
        _url(f"/rest/api/3/issue/{issue_key}/attachments"),
        headers=headers,
        auth=_AUTH,
        files=files,
        timeout=120,
    )
    if resp.status_code >= 400:
        raise RuntimeError(
            f"Jira add_attachment failed ({resp.status_code}): {resp.text}"
        )


def get_status(issue_key: str) -> str:
    """Return the current status name of an issue (e.g. 'In Progress')."""
    resp = requests.get(
        _url(f"/rest/api/3/issue/{issue_key}"),
        headers=_HEADERS,
        auth=_AUTH,
        params={"fields": "status"},
        timeout=60,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Jira get_status failed ({resp.status_code}): {resp.text}")
    return resp.json()["fields"]["status"]["name"]
