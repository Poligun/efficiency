# Screen map: web

This map records Tally's browser app as built on 2026-11-20, with the regions that the
requirements of epic 12 add on 2026-12-08. The scope vocabulary is in `.claude/design.md`.
No region breaks UX-10.

```text
# region-id | parent-id | scope | source | description [| rules]
web | - | none | web/src/App.tsx | The browser app's shell with its top navigation.
home | web | household | web/src/home/HomePage.tsx | The household dashboard, the landing page after sign-in.
account-switcher | home | household | web/src/home/AccountSwitcher.tsx | The household's accounts, whose selection sets the account panel.
account-panel | home | account | web/src/home/AccountPanel.tsx | The selected account's balance above its tabs.
transactions-tab | account-panel | account | web/src/home/TransactionsTab.tsx | The selected account's transactions, with a date filter and a search field.
rules-tab | account-panel | account | web/src/home/RulesTab.tsx | The categorisation rules of the selected account.
statement-retention | account-panel | account | - | How long uploaded statement files are kept.
imports | web | household | - | The household's statement imports page.
import-upload | imports | household | - | The upload of one statement file, the choice of its account and, for a CSV file, the mapping of its columns.
import-review | imports | account | - | One statement's parsed transactions before the commit, with likely duplicates marked.
import-history | imports | household | - | Every import of the household, newest first, with filters, a search and undo.
settings | web | instance | web/src/settings/SettingsPage.tsx | The settings of the whole installation.
backups | settings | instance | web/src/settings/Backups.tsx | The backup schedule and the result of the last backup.
users | settings | instance | web/src/settings/Users.tsx | The installation's sign-in accounts and their households.
```
