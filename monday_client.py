"""Thin wrapper around the Monday.com GraphQL API (v2)."""
import json
from dataclasses import dataclass, field
from typing import Optional

import requests

import config

API_URL = "https://api.monday.com/v2"
_HEADERS = {
    "Authorization": config.MONDAY_API_TOKEN,
    "Content-Type": "application/json",
    "API-Version": "2024-01",
}


@dataclass
class Asset:
    id: str
    name: str
    public_url: str
    file_extension: str


@dataclass
class Item:
    id: str
    name: str
    status_label: Optional[str]
    jira_key: Optional[str]
    description_text: Optional[str] = None
    essential_label: Optional[str] = None
    category_label: Optional[str] = None
    assets: list = field(default_factory=list)


def _gql(query: str, variables: dict) -> dict:
    resp = requests.post(
        API_URL,
        headers=_HEADERS,
        data=json.dumps({"query": query, "variables": variables}),
        timeout=60,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("errors"):
        raise RuntimeError(f"Monday API error: {payload['errors']}")
    return payload["data"]


# ---- column type lookup (cached) ----
_COLUMNS_QUERY = """
query ($boardId: ID!) { boards(ids: [$boardId]) { columns { id type } } }
"""
_column_types: Optional[dict] = None


def get_column_type(column_id: str) -> Optional[str]:
    """Return a column's Monday type (e.g. 'link', 'status', 'long_text')."""
    global _column_types
    if _column_types is None:
        data = _gql(_COLUMNS_QUERY, {"boardId": config.MONDAY_BOARD_ID})
        boards = data.get("boards") or []
        cols = boards[0]["columns"] if boards else []
        _column_types = {c["id"]: c["type"] for c in cols}
    return _column_types.get(column_id)


# ---- reading items ----
_ITEMS_QUERY = """
query ($boardId: ID!, $cursor: String) {
  boards(ids: [$boardId]) {
    items_page(limit: 100, cursor: $cursor) {
      cursor
      items {
        id
        name
        column_values {
          id
          type
          text
          value
        }
        assets {
          id
          name
          public_url
          file_extension
        }
      }
    }
  }
}
"""


def _extract_jira_key(col: dict) -> Optional[str]:
    """Pull a Jira key from the link/text column used to link issues."""
    if col.get("type") == "link":
        raw = col.get("value")
        if raw:
            try:
                parsed = json.loads(raw)
            except (ValueError, TypeError):
                parsed = {}
            url = (parsed.get("url") or "").strip()
            text = (parsed.get("text") or "").strip()
            if "/browse/" in url:
                return url.rsplit("/browse/", 1)[-1].strip("/").split("?")[0] or None
            if text:
                return text
        return None
    return (col.get("text") or "").strip() or None


def _parse_item(raw: dict) -> Item:
    status_label = None
    jira_key = None
    description_text = None
    essential_label = None
    category_label = None
    file_asset_ids = set()

    for col in raw.get("column_values", []):
        cid = col["id"]
        if cid == config.MONDAY_STATUS_COLUMN_ID:
            status_label = col.get("text") or None
        if cid == config.MONDAY_JIRA_KEY_COLUMN_ID:
            jira_key = _extract_jira_key(col)
        if config.MONDAY_DESCRIPTION_COLUMN_ID and cid == config.MONDAY_DESCRIPTION_COLUMN_ID:
            description_text = (col.get("text") or "").strip() or None
        if config.MONDAY_ESSENTIAL_COLUMN_ID and cid == config.MONDAY_ESSENTIAL_COLUMN_ID:
            essential_label = (col.get("text") or "").strip() or None
        if config.MONDAY_CATEGORY_COLUMN_ID and cid == config.MONDAY_CATEGORY_COLUMN_ID:
            category_label = (col.get("text") or "").strip() or None
        if config.MONDAY_FILES_COLUMN_ID and cid == config.MONDAY_FILES_COLUMN_ID:
            raw_value = col.get("value")
            if raw_value:
                try:
                    parsed = json.loads(raw_value)
                    for f in parsed.get("files", []):
                        if "assetId" in f:
                            file_asset_ids.add(str(f["assetId"]))
                except (ValueError, TypeError):
                    pass

    assets = []
    for a in raw.get("assets", []):
        if config.MONDAY_FILES_COLUMN_ID and str(a["id"]) not in file_asset_ids:
            continue
        assets.append(
            Asset(
                id=str(a["id"]),
                name=a.get("name") or "",
                public_url=a.get("public_url") or "",
                file_extension=(a.get("file_extension") or "").lstrip("."),
            )
        )

    return Item(
        id=str(raw["id"]),
        name=raw.get("name") or "",
        status_label=status_label,
        jira_key=jira_key,
        description_text=description_text,
        essential_label=essential_label,
        category_label=category_label,
        assets=assets,
    )


def get_board_items() -> list:
    """Return every item on the configured board (cursor-paginated)."""
    items = []
    cursor = None
    while True:
        data = _gql(
            _ITEMS_QUERY,
            {"boardId": config.MONDAY_BOARD_ID, "cursor": cursor},
        )
        boards = data.get("boards") or []
        if not boards:
            raise RuntimeError(
                f"Board {config.MONDAY_BOARD_ID} not found or not accessible."
            )
        page = boards[0]["items_page"]
        for raw in page["items"]:
            items.append(_parse_item(raw))
        cursor = page.get("cursor")
        if not cursor:
            break
    return items


# ---- writing ----
_SIMPLE_MUTATION = """
mutation ($boardId: ID!, $itemId: ID!, $columnId: String!, $value: String!) {
  change_simple_column_value(
    board_id: $boardId
    item_id: $itemId
    column_id: $columnId
    value: $value
  ) {
    id
  }
}
"""

_JSON_MUTATION = """
mutation ($boardId: ID!, $itemId: ID!, $columnId: String!, $value: JSON!) {
  change_column_value(
    board_id: $boardId
    item_id: $itemId
    column_id: $columnId
    value: $value
  ) {
    id
  }
}
"""


def set_column_text(item_id: str, column_id: str, text: str) -> None:
    """Write a plain-text value into a text column."""
    _gql(
        _SIMPLE_MUTATION,
        {
            "boardId": config.MONDAY_BOARD_ID,
            "itemId": item_id,
            "columnId": column_id,
            "value": text,
        },
    )


def set_jira_reference(item_id: str, key: str) -> None:
    """Store the Jira key/link on the item's configured link (or text) column."""
    column_id = config.MONDAY_JIRA_KEY_COLUMN_ID
    if get_column_type(column_id) == "link":
        url = f"{config.JIRA_BASE_URL}/browse/{key}"
        value = json.dumps({"url": url, "text": key})
        _gql(
            _JSON_MUTATION,
            {
                "boardId": config.MONDAY_BOARD_ID,
                "itemId": item_id,
                "columnId": column_id,
                "value": value,
            },
        )
    else:
        set_column_text(item_id, column_id, key)


def set_status(item_id: str, column_id: str, label: str) -> None:
    """Set a status column by its label (simple value accepts the label text)."""
    _gql(
        _SIMPLE_MUTATION,
        {
            "boardId": config.MONDAY_BOARD_ID,
            "itemId": item_id,
            "columnId": column_id,
            "value": label,
        },
    )
