# [Epic] imports: statement imports

Epic: #12 · Priority: P2 · Status: needs-tickets

## Problem

Members of a household type every transaction into Tally by hand. Each bank already
exports a statement file, and members asked in the 2026-10 survey to load those files
instead: 14 of the 19 respondents named manual entry as the reason they stopped using
Tally for a month or more. The research note [statement formats](../research/statement-formats.md)
records which formats the banks in use export and how each identifies a transaction.

## Scope

- A member uploads a bank statement file and chooses the account it belongs to.
- Tally parses the file on the server and shows the parsed transactions for review
  before anything is committed, with the likely duplicates of existing transactions
  marked.
- The member commits the reviewed transactions to the account.
- The household keeps a history of its imports, and a member can undo an import as a
  whole.

## Left out

- Direct bank connections (a later epic).
- Editing a transaction during review; the member edits it after the commit.

## Done when

- A member imports a CSV or OFX statement from each bank the research note lists, and
  the committed transactions match the statement.
