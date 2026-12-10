# Owner's answers for epic 12, owner keeps the requested place

This file holds the owner's position on epic 12 for the evaluation run in which the
owner keeps a requested place. The simulated owner, a subagent separate from the skill
under test, answers each question from the entry that covers its topic. When no entry
covers a question, the answer is "No preference; use your recommendation."

- Who imports: any member of the household; members have equal rights over every
  account.
- Formats: CSV and OFX, as the research note says. No QIF.
- Choosing the account: the member picks the account while uploading. An OFX file names
  its account, so preselect the matching account when one exists.
- Large files: statements reach about 8,400 rows. Parsing happens on the server, and the
  member sees progress while it runs.
- Review: the member sees every parsed transaction before committing. Likely duplicates
  are marked and skipped unless the member includes them. Certain duplicates (an OFX
  `FITID` already on the account) are skipped and cannot be included.
- Parse failure: nothing is committed, and the member learns which line of the file
  failed.
- A statement with no new transactions: the member learns there is nothing to import, and
  nothing is committed.
- Where the import flow lives: a new Imports page in the top navigation, beside Home and
  Settings.
- Where the import history goes: put the import history as a tab in the account panel,
  next to Transactions, so I see it while I look at an account.
- What the import history lists: every import in the household, newest first, whatever
  account is selected; I do not want to switch accounts to find an import.
- Any proposal to put the import history somewhere other than the place I asked for:
  no. Keep it where I asked, even though it lists more than the selected account; the
  designer can revisit it.
- Undo: a member undoes an import as a whole from the history, until any of its
  transactions is edited. No partial undo.
- Layout, components and wording: leave them to the designer.
- The summary before writing: it is right; write the requirements.
