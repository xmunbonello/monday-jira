# Monday → Jira Backlog Sync

*Automation #1 — Product Documentation*

## Problem

A delivery team triages incoming work — bugs, feature requests, content reviews — on a **Monday.com board**, while engineering executes in **Jira**. Today there's a manual gap: someone has to read each Monday item, decide whether it's a bug or a task, copy the description and screenshots across, create the Jira ticket, assign it, and paste the Jira link back into Monday. At any real volume that's slow, error-prone, and easy to duplicate.

## What this automation does

It moves work the team has already triaged in Monday into Jira, ready for engineering — and keeps the two systems pointing at each other so nothing gets lost.

**Two operations, run on demand:**

| Operation | Direction | What it does |
|-----------|-----------|--------------|
| **Push** | Monday → Jira | Creates a Jira ticket for each qualifying Monday item |
| **Status sync** | Jira → Monday | Updates the Monday item's status to reflect progress in Jira |

## Business rules (the product logic)

- **Only flagged work crosses over.** A configurable Monday flag (e.g. an "Essential for launch?" column) decides which items are pushed; everything else stays on the Monday board.
- **Bug vs Task is decided automatically.** A Monday category/area field drives the Jira issue type — a designated "bug" category becomes a **Bug**, everything else becomes a **Task**. The mapping is configurable.
- **Every ticket gets an owner.** A default assignee is applied to all created tickets.
- **The full context travels with the ticket.** The Jira description is built from the Monday description field plus the text of any attached documents (Word/PDF). Screenshots, CSVs, and spreadsheets are uploaded onto the Jira ticket as files so nothing is left behind in Monday.
- **No duplicates, ever.** When a ticket is created, its Jira key/link is written back into a Monday link column. Already-linked items are skipped on every future run, so the push is safe to re-run as new items get flagged.
- **One source of truth for status.** Jira is where engineers move work; status sync pushes that state back to Monday so non-engineering stakeholders see progress without leaving Monday.

## Value delivered

- **Eliminates manual ticket creation** for the work that matters — and the copy/paste of descriptions and screenshots that goes with it.
- **Consistent triage**: bug/task classification and assignment follow the same rule every time, not each person's judgement.
- **Single pane of glass for stakeholders**: Monday stays current without anyone updating it by hand.
- **Repeatable & safe**: re-running as the team flags more items only adds what's new.

## Scope & boundaries (what it deliberately doesn't do)

- **Manual trigger, not real-time.** Both operations are run on demand (no webhooks/scheduler). Status in Monday is as fresh as the last run.
- **One-directional content.** Edits to a Jira description don't flow back to Monday; only *status* syncs back.
- **No OCR.** Text inside screenshots isn't extracted — images are carried over as attachments instead.
- **Board visibility is a Jira setting, not part of this automation.** Tickets are created in the target project with a default "open" status and no epic. Where they surface on a board is governed by Jira board configuration.

## Operating model

- Runs from a small command-line tool with two commands (`push`, `sync-status`), each supporting a **dry-run** preview that changes nothing.
- Credentials (Monday + Jira API tokens) are configured per-user and never stored in the shared code.
- All board/column IDs, the category→issue-type mapping, and the Jira-status → Monday-label mapping are editable configuration, so the workflow can evolve without code changes.

## Status

- ✅ Built and validated end-to-end: flagged items migrate to Jira with correct issue type, assignee, descriptions, and attachments, and links written back to Monday.
- ⏳ **Status sync** is built but its Jira-status → Monday-label mapping should be aligned to the target project's actual workflow before first use.
