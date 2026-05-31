"""CLI to sync Monday.com tickets into Jira and Jira statuses back to Monday.

Usage:
    python sync.py push          # create Jira issues for Monday items (one-way)
    python sync.py sync-status   # update Monday status from Jira (one-way)
    python sync.py push --dry-run
"""
import argparse
import sys

import config
import documents
import jira_client
import monday_client


def cmd_push(dry_run: bool, limit: int = 0) -> int:
    config.validate(require_jira=not dry_run)
    items = monday_client.get_board_items()
    print(f"Found {len(items)} item(s) on board {config.MONDAY_BOARD_ID}.")
    if config.MONDAY_ESSENTIAL_COLUMN_ID:
        print(
            f"Filtering to items where '{config.MONDAY_ESSENTIAL_COLUMN_ID}' "
            f"== {config.MONDAY_ESSENTIAL_LABEL!r}."
        )
    if limit:
        print(f"Limiting to the first {limit} item(s) that would be created.")

    created = skipped = not_essential = failed = 0
    for item in items:
        if limit and created >= limit:
            break
        if config.MONDAY_ESSENTIAL_COLUMN_ID and (
            (item.essential_label or "").strip().casefold()
            != config.MONDAY_ESSENTIAL_LABEL.strip().casefold()
        ):
            not_essential += 1
            continue

        if item.jira_key:
            print(f"  SKIP  '{item.name}' (already linked to {item.jira_key})")
            skipped += 1
            continue

        try:
            text_assets = [a for a in item.assets if documents.is_text_asset(a)]
            file_assets = [a for a in item.assets if not documents.is_text_asset(a)]

            parts = []
            if item.description_text:
                parts.append(item.description_text)
            attachment_text = documents.extract_text_from_assets(text_assets)
            if attachment_text:
                parts.append(attachment_text)
            description = "\n\n".join(parts).strip()
            if not description:
                description = f"Imported from Monday.com item {item.id}."

            issue_type = config.resolve_issue_type(item.category_label)

            if dry_run:
                print(
                    f"  DRY   would create [{issue_type}] '{item.name}' "
                    f"(category={item.category_label!r}, desc {len(description)} chars, "
                    f"{len(text_assets)} doc + {len(file_assets)} file attachment(s))"
                )
                created += 1
                continue

            key = jira_client.create_issue(
                summary=item.name,
                description_text=description,
                assignee_account_id=config.JIRA_ASSIGNEE_ACCOUNT_ID,
                issue_type=issue_type,
            )

            if config.JIRA_BACKLOG_STATUS:
                moved = jira_client.transition_to(key, config.JIRA_BACKLOG_STATUS)
                if not moved:
                    print(
                        f"        note: no transition to "
                        f"'{config.JIRA_BACKLOG_STATUS}' for {key}"
                    )

            for asset in file_assets:
                try:
                    data = documents.download_asset(asset)
                    jira_client.add_attachment(key, asset.name, data)
                except Exception as exc:  # noqa: BLE001 - keep the issue, log the file
                    print(
                        f"        note: could not attach '{asset.name}' to {key}: {exc}",
                        file=sys.stderr,
                    )

            monday_client.set_jira_reference(item.id, key)
            n_files = len(file_assets)
            print(f"  OK    '{item.name}' -> {key} ({n_files} file(s) attached)")
            created += 1
        except Exception as exc:  # noqa: BLE001 - keep going through the batch
            print(f"  FAIL  '{item.name}': {exc}", file=sys.stderr)
            failed += 1

    print(
        f"\nDone. created={created} skipped={skipped} "
        f"not_essential={not_essential} failed={failed}"
    )
    return 1 if failed else 0


def cmd_sync_status(dry_run: bool) -> int:
    config.validate()
    items = [i for i in monday_client.get_board_items() if i.jira_key]
    print(f"{len(items)} linked item(s) to check.")

    updated = unchanged = unmapped = failed = 0
    for item in items:
        try:
            jira_status = jira_client.get_status(item.jira_key)
            monday_label = config.STATUS_MAP.get(jira_status)

            if monday_label is None:
                print(
                    f"  UNMAPPED  {item.jira_key} status '{jira_status}' "
                    f"not in STATUS_MAP -> skipping"
                )
                unmapped += 1
                continue

            if item.status_label == monday_label:
                unchanged += 1
                continue

            if dry_run:
                print(
                    f"  DRY   '{item.name}' {item.status_label!r} -> "
                    f"{monday_label!r} (Jira {jira_status})"
                )
                updated += 1
                continue

            monday_client.set_status(
                item.id, config.MONDAY_STATUS_COLUMN_ID, monday_label
            )
            print(
                f"  OK    '{item.name}' -> {monday_label!r} "
                f"(Jira {item.jira_key}: {jira_status})"
            )
            updated += 1
        except Exception as exc:  # noqa: BLE001
            print(f"  FAIL  '{item.name}' ({item.jira_key}): {exc}", file=sys.stderr)
            failed += 1

    print(
        f"\nDone. updated={updated} unchanged={unchanged} "
        f"unmapped={unmapped} failed={failed}"
    )
    return 1 if failed else 0


def _force_utf8_console() -> None:
    # Windows consoles default to cp1252 and crash printing e.g. '≤'. Item names
    # are arbitrary UTF-8, so make stdout/stderr tolerant.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main() -> int:
    _force_utf8_console()
    parser = argparse.ArgumentParser(description="Monday.com <-> Jira sync")
    sub = parser.add_subparsers(dest="command", required=True)

    p_push = sub.add_parser("push", help="create Jira issues from Monday items")
    p_push.add_argument(
        "--dry-run", action="store_true", help="show what would happen, change nothing"
    )
    p_push.add_argument(
        "--limit",
        type=int,
        default=0,
        metavar="N",
        help="stop after creating N issues (0 = no limit). Useful for a smoke test.",
    )

    p_sync = sub.add_parser(
        "sync-status", help="update Monday status from linked Jira issues"
    )
    p_sync.add_argument(
        "--dry-run", action="store_true", help="show what would happen, change nothing"
    )

    args = parser.parse_args()
    if args.command == "push":
        return cmd_push(args.dry_run, args.limit)
    if args.command == "sync-status":
        return cmd_sync_status(args.dry_run)
    parser.error(f"unknown command {args.command!r}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
