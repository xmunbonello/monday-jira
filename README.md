# Monday.com → Jira sync

Two manually-run commands:

- **`push`** — creates a Jira backlog issue for every Monday board item that
  isn't yet linked. The Jira description is built from the Monday **Description**
  column plus the text of any **document attachments** (PDF/DOCX/text). Other
  attachments (screenshots/images, etc.) are **uploaded onto the Jira issue** as
  files. The new Jira key/link is written back into the Monday "Link to Jira Task"
  column, and the default assignee is **Simon Bonello**.
- **`sync-status`** — for items already linked to a Jira issue, reads the current
  Jira status and updates the Monday status column accordingly.

There is no fuzzy matching: the link between a Monday item and a Jira issue is the
Jira key stored in `MONDAY_JIRA_KEY_COLUMN_ID`. Items that already have a key are
skipped by `push`, so re-running it will not create duplicates.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # then fill it in
```

### Filling in `.env`

| Variable | How to find it |
| --- | --- |
| `MONDAY_API_TOKEN` | Monday avatar → Developers → My Access Tokens |
| `MONDAY_BOARD_ID` | numeric id in the board URL `/boards/<id>` |
| `MONDAY_STATUS_COLUMN_ID` | column **id** (not title) — see below |
| `MONDAY_JIRA_KEY_COLUMN_ID` | id of a **link** (or text) column to hold the Jira link |
| `MONDAY_FILES_COLUMN_ID` | (optional) limit attachments to one Files column |
| `MONDAY_DESCRIPTION_COLUMN_ID` | (optional) long-text column used as the description body |
| `MONDAY_ESSENTIAL_COLUMN_ID` | (optional) only push items where this column == `MONDAY_ESSENTIAL_LABEL` |
| `MONDAY_ESSENTIAL_LABEL` | the value that marks an item for launch (default `YES`) |
| `MONDAY_CATEGORY_COLUMN_ID` | (optional) "Category/Area" column used to pick the Jira issue type |
| `JIRA_BASE_URL` | `https://yoursite.atlassian.net` |
| `JIRA_EMAIL` | your Atlassian login email |
| `JIRA_API_TOKEN` | https://id.atlassian.com/manage-profile/security/api-tokens |
| `JIRA_PROJECT_KEY` | e.g. `ENG` |
| `JIRA_ASSIGNEE_ACCOUNT_ID` | Simon Bonello's accountId — see below |
| `JIRA_BACKLOG_STATUS` | (optional) status name to transition new issues to |

#### Find Monday column ids

```graphql
# Run in Monday's API playground (Developers → try it), or via the API:
query { boards(ids: [YOUR_BOARD_ID]) { columns { id title type } } }
```

Use the `id` values (e.g. `status`, `text_1`) — not the human titles.

#### Find Simon's Jira accountId

```bash
curl -u "you@example.com:API_TOKEN" \
  "https://yoursite.atlassian.net/rest/api/3/user/search?query=Simon%20Bonello"
```

Copy the `accountId` from the response into `JIRA_ASSIGNEE_ACCOUNT_ID`.

## Run

```powershell
python check_connection.py         # read-only: verify board access + column mapping

python sync.py push --dry-run      # preview every item, change nothing (Monday creds only)
python sync.py push                # create Jira issues, upload files, write links back

python sync.py sync-status --dry-run
python sync.py sync-status         # push Jira statuses to Monday
```

`push --dry-run` needs only the Monday variables, so you can preview before adding
Jira credentials. `push` (real) and `sync-status` need the Jira variables too.

## Status mapping

`sync-status` maps Jira status names to Monday status **labels** via the
`STATUS_MAP` dict in `config.py`. Edit it to match your board's labels exactly
(labels are case-sensitive). A Jira status not listed there is logged and skipped
rather than guessed.

## Issue type (Bug vs Task)

When `MONDAY_CATEGORY_COLUMN_ID` is set, the item's Category/Area label decides the
Jira issue type via `CATEGORY_ISSUETYPE_MAP` in `config.py` (default:
`Incident / Bug Report` → **Bug**; everything else falls back to
`JIRA_ISSUE_TYPE`, i.e. **Task**). Edit that map to add more categories.

## Notes

- **Attachments**: PDF, DOCX, and plain-text (`.txt/.md/.log`) are extracted
  into the description. Everything else (PNG/JPG screenshots, CSV, Excel
  spreadsheets, etc.) is uploaded onto the Jira issue as a file attachment.
  Scanned/image-only PDFs yield no text (no OCR).
- **Backlog**: a Jira issue created without a sprint is in the backlog by default.
  If your workflow has an explicit `Backlog` status, set `JIRA_BACKLOG_STATUS` and
  `push` will transition new issues to it.
- Description is capped at ~30k characters to stay within Jira's field limit.
