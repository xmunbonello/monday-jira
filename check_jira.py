"""Read-only Jira check: verify credentials, list projects, and find Simon
Bonello's accountId. Makes NO changes. Safe to delete."""
import sys

import requests

import config

AUTH = (config.JIRA_EMAIL, config.JIRA_API_TOKEN)
HEADERS = {"Accept": "application/json"}


def _url(path: str) -> str:
    return f"{config.JIRA_BASE_URL}{path}"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    for name in ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"):
        if not getattr(config, name):
            print(f"{name} is not set in .env - fill it in and re-run.")
            return 1

    # 1) Authentication: who am I?
    r = requests.get(_url("/rest/api/3/myself"), headers=HEADERS, auth=AUTH, timeout=60)
    print(f"GET /myself -> HTTP {r.status_code}")
    if r.status_code == 401:
        print("  Auth failed: check JIRA_EMAIL / JIRA_API_TOKEN.")
        return 1
    if r.status_code == 404:
        print("  Not found: check JIRA_BASE_URL (should be https://<site>.atlassian.net).")
        return 1
    r.raise_for_status()
    me = r.json()
    print(f"  Authenticated as: {me.get('displayName')} <{me.get('emailAddress')}>")

    # 2) Projects visible to this account.
    r = requests.get(
        _url("/rest/api/3/project/search"),
        headers=HEADERS,
        auth=AUTH,
        params={"maxResults": 50},
        timeout=60,
    )
    if r.status_code < 400:
        projects = r.json().get("values", [])
        print(f"\nProjects you can see ({len(projects)}):")
        for p in projects:
            marker = "  <- JIRA_PROJECT_KEY" if p["key"] == config.JIRA_PROJECT_KEY else ""
            print(f"  {p['key']:<10} {p['name']}{marker}")

    # 3) Find Simon Bonello's accountId.
    r = requests.get(
        _url("/rest/api/3/user/search"),
        headers=HEADERS,
        auth=AUTH,
        params={"query": "Simon Bonello"},
        timeout=60,
    )
    print("\nUser search for 'Simon Bonello':")
    if r.status_code >= 400:
        print(f"  HTTP {r.status_code}: {r.text}")
        return 1
    users = r.json()
    if not users:
        print("  No match. Try a different spelling or search by email.")
    for u in users:
        print(
            f"  accountId={u['accountId']}  "
            f"name={u.get('displayName')!r}  "
            f"email={u.get('emailAddress', '(hidden)')!r}  "
            f"active={u.get('active')}"
        )
        print(f"    -> put this in .env:  JIRA_ASSIGNEE_ACCOUNT_ID={u['accountId']}")

    # 4) If a project key is set, confirm its issue types include Bug/Task.
    if config.JIRA_PROJECT_KEY:
        r = requests.get(
            _url(f"/rest/api/3/project/{config.JIRA_PROJECT_KEY}"),
            headers=HEADERS,
            auth=AUTH,
            timeout=60,
        )
        if r.status_code < 400:
            names = [t["name"] for t in r.json().get("issueTypes", [])]
            print(f"\nIssue types in {config.JIRA_PROJECT_KEY}: {names}")
            for needed in {config.JIRA_ISSUE_TYPE, "Bug"}:
                ok = "OK" if needed in names else "MISSING"
                print(f"  {needed}: {ok}")
        else:
            print(f"\nCould not read project {config.JIRA_PROJECT_KEY}: HTTP {r.status_code}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
