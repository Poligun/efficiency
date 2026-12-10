# [Epic] transactions: typed dates in the date filter

Epic: #13 · Priority: P3 · Status: needs-tickets

## Problem

The date filter in the Transactions tab accepts a date only through its calendar picker.
Members who know the date they want, such as the first of a month two years back, click
through the picker month by month.

## Scope

- The date filter's input accepts a typed date in ISO form (`2024-03-01`) and in the
  browser locale's short form.
- An unparseable typed date leaves the filter unchanged and marks the input invalid.

## Left out

- Date ranges and every other filter.

## Done when

- A member types a date into the filter and the transaction list filters to it.
