"""Quick read-only check: connect, list columns, and preview parsed items.

Safe to delete. Makes NO writes to Monday or Jira.
"""
import json

import requests

import config
import monday_client

API_URL = "https://api.monday.com/v2"
HEADERS = {
    "Authorization": config.MONDAY_API_TOKEN,
    "Content-Type": "application/json",
    "API-Version": "2024-01",
}

BOARD_QUERY = """
query ($boardId: ID!) {
  boards(ids: [$boardId]) {
    id
    name
    items_count
    columns { id title type }
  }
}
"""


def main() -> int:
    if not config.MONDAY_API_TOKEN or not config.MONDAY_BOARD_ID:
        print("MONDAY_API_TOKEN / MONDAY_BOARD_ID not set in .env")
        return 1

    resp = requests.post(
        API_URL,
        headers=HEADERS,
        data=json.dumps({"query": BOARD_QUERY, "variables": {"boardId": config.MONDAY_BOARD_ID}}),
        timeout=60,
    )
    print(f"HTTP {resp.status_code}")
    payload = resp.json()
    if payload.get("errors"):
        print("API errors:", json.dumps(payload["errors"], indent=2))
        return 1

    boards = payload.get("data", {}).get("boards") or []
    if not boards:
        print(f"Board {config.MONDAY_BOARD_ID} not found / not accessible.")
        return 1
    b = boards[0]
    print(f"\nBoard: '{b['name']}' (id {b['id']}) - {b['items_count']} items")

    print("\nResolved column mapping from .env:")
    print(f"  status      = {config.MONDAY_STATUS_COLUMN_ID}")
    print(f"  jira link   = {config.MONDAY_JIRA_KEY_COLUMN_ID} "
          f"(type {monday_client.get_column_type(config.MONDAY_JIRA_KEY_COLUMN_ID)})")
    print(f"  files       = {config.MONDAY_FILES_COLUMN_ID}")
    print(f"  description = {config.MONDAY_DESCRIPTION_COLUMN_ID}")

    print("\nParsing items (read-only)...")
    items = monday_client.get_board_items()
    linked = sum(1 for i in items if i.jira_key)
    with_files = sum(1 for i in items if i.assets)
    with_desc = sum(1 for i in items if i.description_text)
    print(f"  total={len(items)} already-linked={linked} "
          f"with-attachments={with_files} with-description={with_desc}")

    print("\nFirst 5 items preview:")
    for i in items[:5]:
        exts = ", ".join(a.file_extension or "?" for a in i.assets) or "-"
        desc_len = len(i.description_text or "")
        print(f"  - {i.name[:50]!r}")
        print(f"      status={i.status_label!r} jira={i.jira_key!r} "
              f"attachments=[{exts}] desc_chars={desc_len}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
