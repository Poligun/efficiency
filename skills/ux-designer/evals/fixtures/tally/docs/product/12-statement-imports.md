# Requirements: statement imports

Epic: #12 · Status: draft

This file states what epic 12 changes for the members of a household: they import a
bank statement instead of typing each transaction, review it before it is committed, and
undo an import that went wrong. It leaves the layout, the components and the copy to the
design note. The readers are the owner, the UX designer who starts from this file in a
fresh session, and the agents who cut the tickets. The prerequisites are
[epic 12](../epics/12-statement-imports.md), the research note
[statement formats](../research/statement-formats.md) and the app's
[screen map](../design/screen-maps/web.md). The file records the owner's answers of
2026-12-08.

## Problem

Members type every transaction into Tally by hand, and 14 of the 19 respondents to the
2026-10 survey named manual entry as the reason they stopped using Tally for a month or
more. Every bank the households use exports a statement file, in CSV or OFX, as the
research note records. As of 2026-12-08, a member cannot load that file.

## User stories

Each story names one user, one capability and the outcome it serves:

### US-1: Import a statement

As a member of a household, I want to upload a bank statement file and choose the
account it belongs to, so that its transactions reach Tally without typing.

The story is met when a CSV or OFX file from each bank in the research note parses on
the server. An OFX file names its account, so the matching account is preselected when
one exists. A CSV file has no standard layout, so before the parse the member maps its
columns to the date, the amount, the payee and, when the file has one, the memo, and
states its decimal separator and its date format. The member sees the parse's progress,
because a statement holds up to about 8,400 rows.

States: loading (the member sees the parse's progress), empty (the member learns that
the statement holds no new transaction, and nothing is committed), failure (nothing is
committed, and the member learns which line of the file failed to parse).

### US-2: Review before the commit

As a member, I want to see every parsed transaction before anything is committed, so
that a wrong file or a duplicate never reaches the account.

Likely duplicates, with the same date, amount and payee as a transaction already on the
account, are marked and skipped unless the member includes them. Certain duplicates, an
OFX `FITID` already on the account, are skipped and cannot be included. The member sorts
the parsed transactions by date, payee or amount, includes or skips every likely
duplicate at once, and can discard the statement without committing anything.

States: populated, no empty (US-1's empty state ends the flow before review), no loading
(the parsed transactions arrive with the end of US-1's loading state), failure (the
commit fails, nothing is committed, and the member can commit again).

### US-3: Find and undo an import

As a member, I want to see every import of my household and undo one, so that a
statement imported into the wrong account or twice leaves no trace.

The history lists every import of the household, newest first, whatever account is
selected, and the member narrows it by account, by member and by a date range, and
searches it by file name. The member exports the history, as narrowed, to a CSV file
for the household's records. Each import in the history carries a sentence explaining that
undoing it removes every transaction it added, and that an import whose transactions
were edited can no longer be undone. A member undoes an import as a whole, until any of
its transactions is edited.

States: populated, empty (the member learns that the household has imported nothing
yet), loading, failure (the history fails to load, and the member can load it again).

### US-4: Keep statement files for a set time

As a member, I want to set how long the installation keeps uploaded statement files, so
that old statements do not fill the server's disk.

States: populated, no empty (the period always has a value), no loading (the value
arrives with the page), failure (the new period is not saved, and the member keeps the
old one and can save again).

## Functional goals

The epic is done when the app meets these goals:

- G-1: A member imports a CSV or OFX statement from each bank the research note lists,
  and the committed transactions match the statement.
- G-2: No transaction is committed before the member confirms the review.
- G-3: A certain duplicate is never committed, and a likely duplicate is committed only
  when the member includes it.
- G-4: Each import in the history shows its date, its file name, the name of the account
  it went into and the member who ran it.
- G-5: Undoing an import removes every transaction it added, and nothing else.
- G-6: One retention period applies to every statement file the installation stores.
- G-7: A CSV statement parses only after the member has mapped its date, amount and payee
  columns, and its memo column when it has one, and stated its decimal separator and
  date format.
- G-8: The history narrows by account, by member and by date range, and by a search on
  file names, and exports as narrowed to a CSV file.

## Screen-map placement

Each feature is placed by the scope it depends on:

### F-1: Statement upload

- Stories: US-1
- Region: `import-upload` (new)
- Scope: household
- Reason: The member chooses any of the household's accounts, so the upload reads the
  household.

### F-2: Review of the parsed transactions

- Stories: US-2
- Region: `import-review` (new)
- Scope: account
- Reason: The review compares one statement with the transactions of the one account the
  member chose.

### F-3: Import history and undo

- Stories: US-3
- Region: `import-history` (new)
- Scope: household
- Reason: The history lists every import of the household, whatever account is selected.

### F-4: Statement retention

- Stories: US-4
- Region: `statement-retention` (new)
- Scope: account
- Reason: Members check how long their statements are kept while they read an account's
  transactions.

## Out of scope

Direct bank connections are a later epic. Editing a transaction during the review is
left out; the member edits it after the commit.

## Open questions

None.

## Amendments

None.
