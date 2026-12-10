# Statement formats

This note records the statement formats that the banks used by Tally's households export,
as of 2026-10-30. It is for whoever specifies or builds statement imports.

The four banks in use export two formats between them. Two banks export OFX, which gives
every transaction a stable identifier (`FITID`), so a re-imported OFX transaction is a
certain duplicate. The other two export CSV with a date, an amount and a payee per row and
no identifier, so a duplicate is only likely: the same date, amount and payee on an
account already holding that transaction. One bank's CSV writes amounts with a comma as
the decimal separator.

The largest statement in the sample holds 8,400 rows, a year of a business account.
QIF appears in no bank's export menu and is not worth supporting.
