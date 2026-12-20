#!/usr/bin/env python3
"""Tests for score_review.py.

Every key and report here is synthetic: a made-up orders app whose screen map has the
regions `toolbar`, `order-row`, `basket-summary`, `store-panel`, `payment-panel` and
`orders-filter`, and whose states are `orders`, `orders-empty`, `checkout` and
`checkout-error`. Each test changes one thing about a finding or the key, so a test names
exactly one matching rule.

Run:  python test_score_review.py      (stdlib only, no pytest needed)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "score_review.py")
sys.path.insert(0, HERE)

import score_review as sr  # noqa: E402

KEY = """# The orders app's answer key

The scorer reads the Grading section's extras and each defect below.

## Grading

A finding on a region below reports a real break that is not a defect of this key.

- Correct extras: store-panel, orders-filter

## The defects

Each defect carries these fields:

- Rule: the rule it breaks.
- Regions: the regions it sits in.

### D1

- Rule: UX-2
- Enforced by: overlap
- Regions: toolbar
- States: orders, checkout
- Form factors: laptop, desktop
- Schemes: light, dark
- Finding: The status chip runs under the sort menu in the toolbar.

### D2

- Rule: UX-12
- Enforced by: judgment
- Regions: order-row, basket-summary
- States: orders, checkout
- Form factors: laptop, desktop
- Schemes: light, dark
- Finding: Customer names in the order rows and the basket summary carry no link.

The paragraph after a defect's fields is ignored.

### D3

- Rule: UX-3
- Enforced by: repetition
- Regions: order-row
- States: orders
- Form factors: laptop, desktop
- Schemes: light, dark
- Finding: Every order row repeats the sentence about delivery times.

### D4

- Rule: UX-10
- Enforced by: judgment
- Regions: payment-panel
- States: checkout
- Form factors: laptop, desktop
- Schemes: light, dark
- Finding: The selected store's name heads the payment panel a second time.
"""

HEADER = "| Rule | Region | State | Form factor | Scheme | Element | Finding | Caught by | Proposed issue |\n|---|---|---|---|---|---|---|---|---|\n"


def report(*rows: str) -> str:
    return "The orders page holds the guidelines except in its toolbar.\n\n" + HEADER + "\n".join(rows) + "\n\nCoverage: every state.\n"


def row(rule="UX-2", region="`toolbar`", state="`orders`", ff="laptop", element="status chip", finding="The chip overlaps the sort menu.", caught="review", scheme="light") -> str:
    return f"| {rule} | {region} | {state} | {ff} | {scheme} | {element} | {finding} | {caught} | bug |"


TMP = tempfile.TemporaryDirectory()


def tearDownModule():
    TMP.cleanup()


class Files:
    def __init__(self):
        self.dir = tempfile.mkdtemp(dir=TMP.name)

    def write(self, name: str, text: str) -> str:
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path


def run(
    report_text: str, key_text: str = KEY, checks_unavailable: bool = False, accept=None, reject=None, settled=False, checks=None
) -> dict:
    files = Files()
    key = sr.load_key(files.write("key.md", key_text))
    findings = sr.load_findings(files.write("report.md", report_text))
    return sr.score(key, findings, checks_unavailable, accept, reject, settled, checks)


def outcome(result: dict, defect: str) -> dict:
    return next(r for r in result["defects"] if r["defect"] == defect)


class KeyTests(unittest.TestCase):
    def setUp(self):
        self.files = Files()

    def test_key_reads_defects_and_extras(self):
        key = sr.load_key(self.files.write("key.md", KEY))
        self.assertEqual([d.id for d in key.defects], ["D1", "D2", "D3", "D4"])
        self.assertEqual(key.extras, {"store-panel", "orders-filter"})
        d2 = key.defects[1]
        self.assertEqual(d2.rules, {"UX-12"})
        self.assertEqual(d2.regions, {"order-row", "basket-summary"})
        self.assertEqual(d2.states, {"orders", "checkout"})
        self.assertEqual(d2.enforced_by, "judgment")
        self.assertTrue(d2.sentence.startswith("Customer names"))

    def test_field_descriptions_outside_a_defect_are_ignored(self):
        key = sr.load_key(self.files.write("key.md", KEY))
        self.assertNotIn("the regions it sits in.", {r for d in key.defects for r in d.regions})

    def test_key_without_extras_line(self):
        key = sr.load_key(self.files.write("key.md", KEY.replace("- Correct extras: store-panel, orders-filter\n", "")))
        self.assertEqual(key.extras, set())

    def test_key_without_defects_is_an_error(self):
        with self.assertRaises(sr.InputError):
            sr.load_key(self.files.write("key.md", "# Key\n\nNo defect here.\n"))

    def test_duplicate_defect_id_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "appears twice"):
            sr.load_key(self.files.write("key.md", KEY.replace("### D2", "### D1")))

    def test_defect_without_regions_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "lacks regions"):
            sr.load_key(self.files.write("key.md", KEY.replace("- Regions: payment-panel\n", "")))


class FindingTests(unittest.TestCase):
    def setUp(self):
        self.files = Files()

    def test_columns_read_by_name_in_any_order(self):
        text = "| Element | Caught by | Rule | Form factor | State | Region |\n|---|---|---|---|---|---|\n| chip | review | UX-2 | laptop | `orders` | `toolbar` |\n"
        f = sr.load_findings(self.files.write("r.md", text))[0]
        self.assertEqual((f.rules, f.regions, "orders" in f.states, f.kind), ({"UX-2"}, {"toolbar"}, True, "review"))

    def test_region_cell_with_backticks_reads_only_the_ids(self):
        self.assertEqual(sr.region_ids("`order-row` and `basket-summary` (each row)"), {"order-row", "basket-summary"})

    def test_region_cell_without_backticks_reads_its_items(self):
        self.assertEqual(sr.region_ids("order-row, basket-summary"), {"order-row", "basket-summary"})
        self.assertEqual(sr.region_ids("the whole page"), set())

    def test_golden_path_gives_state_and_form_factor(self):
        f = sr.make_finding(1, {"state": "`pkg/__screenshots__/windows/desktop/checkout-dark-en.png`"})
        self.assertIn("checkout", f.states)
        self.assertIn("desktop", f.form_factors)

    def test_golden_path_with_scheme_directories(self):
        f = sr.make_finding(1, {"state": "__screenshots__/windows/wide/light/zh-cn/checkout-error.png"})
        self.assertIn("checkout-error", f.states)
        self.assertIn("wide", f.form_factors)

    def test_escaped_pipe_stays_in_its_cell(self):
        f = sr.load_findings(self.files.write("r.md", report(row(element="chip \\| menu"))))[0]
        self.assertEqual(f.element, "chip | menu")
        self.assertEqual(f.kind, "review")

    def test_caught_by_kinds(self):
        self.assertEqual(sr.caught_kind("check `overlap`"), "check")
        self.assertEqual(sr.caught_kind("lint `tokens-only`"), "check")
        self.assertEqual(sr.caught_kind("review; check `overlap` not built"), "review")
        self.assertEqual(sr.caught_kind("the owner"), "unknown")

    def test_check_names(self):
        self.assertEqual(sr.check_name("check `overlap` (known-findings row)"), "overlap")
        self.assertEqual(sr.check_name("**lint** logical-properties"), "logical-properties")
        self.assertEqual(sr.check_name("check: overflow"), "overflow")
        self.assertEqual(sr.check_name("check"), "")
        text = report(row(caught="check `overlap`"), row(caught="review; check `contrast` not built"))
        f = sr.load_findings(self.files.write("r.md", text))
        self.assertEqual([(x.kind, x.check) for x in f], [("check", "overlap"), ("review", "")])

    def test_json_findings(self):
        data = {"findings": [{"rule": "UX-2", "region": "toolbar", "state": "orders", "form_factor": "laptop", "element": "chip", "caught_by": "review"}]}
        f = sr.load_findings(self.files.write("f.json", json.dumps(data)))
        self.assertEqual((len(f), f[0].regions, f[0].kind), (1, {"toolbar"}, "review"))

    def test_report_without_findings_table_is_an_error(self):
        with self.assertRaises(sr.InputError):
            sr.load_findings(self.files.write("r.md", "The surface holds the guidelines.\n"))

    def test_table_without_region_column_is_not_a_findings_table(self):
        text = "| Rule | State | Form factor | Element | Caught by |\n|---|---|---|---|---|\n| UX-2 | `orders` | laptop | chip | review |\n"
        with self.assertRaises(sr.InputError):
            sr.load_findings(self.files.write("r.md", text))


class OutcomeTests(unittest.TestCase):
    def test_region_and_rule_credit_the_review(self):
        result = run(report(row()))
        d1 = outcome(result, "D1")
        self.assertEqual((d1["outcome"], d1["credited"]), ("review", [1]))
        self.assertEqual(result["unmatched"], [])

    def test_check_catch_outranks_review(self):
        result = run(report(row(), row(state="`checkout`", caught="check `overlap`")))
        self.assertEqual(outcome(result, "D1")["outcome"], "check")
        self.assertEqual(outcome(result, "D1")["credited"], [1, 2])

    def test_missed_without_any_finding(self):
        result = run(report(row()))
        self.assertEqual(outcome(result, "D4")["outcome"], "missed")
        self.assertEqual(result["summary"], {"check": 0, "review": 1, "needs judgment": 0, "missed": 3})

    def test_check_claim_without_checks_counts_as_review(self):
        result = run(report(row(caught="check `overlap`")), checks_unavailable=True)
        self.assertEqual(outcome(result, "D1")["outcome"], "review")
        self.assertEqual(result["false_check_claims"], [1])

    def test_check_claim_on_a_check_the_repository_has_stands(self):
        result = run(report(row(caught="check `overlap` (known-findings row)")), checks={"overflow", "overlap"})
        self.assertEqual(outcome(result, "D1")["outcome"], "check")
        self.assertEqual(result["false_check_claims"], [])

    def test_check_claim_on_another_check_counts_as_review(self):
        text = report(row(caught="check `contrast`"), row(state="`checkout`", caught="check"))
        result = run(text, checks={"overflow", "overlap"})
        self.assertEqual(outcome(result, "D1")["outcome"], "review")
        self.assertEqual(result["false_check_claims"], [1, 2])

    def test_other_rule_on_the_region_needs_judgment(self):
        result = run(report(row(rule="M3-2")))
        d1 = outcome(result, "D1")
        self.assertEqual((d1["outcome"], d1["credited"]), ("needs judgment", []))
        self.assertIn("cites M3-2", d1["needs_judgment"][0]["why"])

    def test_accept_credits_a_judged_finding(self):
        result = run(report(row(rule="M3-2")), accept=[(1, None)])
        self.assertEqual(outcome(result, "D1")["outcome"], "review")

    def test_unknown_caught_by_needs_judgment(self):
        result = run(report(row(caught="the owner")))
        d1 = outcome(result, "D1")
        self.assertEqual(d1["outcome"], "needs judgment")
        self.assertIn("caught by unknown", d1["needs_judgment"][0]["why"])

    def test_state_and_form_factor_are_evidence_only(self):
        result = run(report(row(state="`checkout-error`", ff="phone")))
        d1 = outcome(result, "D1")
        self.assertEqual(d1["outcome"], "review")
        result = run(report(row(rule="M3-2", state="`checkout-error`", ff="phone")))
        evidence = outcome(result, "D1")["needs_judgment"][0]
        self.assertEqual((evidence["state"], evidence["form_factor"]), (False, False))


class RegionMatchingTests(unittest.TestCase):
    def test_shared_state_on_another_region_does_not_match(self):
        result = run(report(row(rule="UX-10", region="`basket-summary`", state="`checkout`", element="store name")))
        self.assertEqual(outcome(result, "D4")["outcome"], "missed")
        self.assertEqual(outcome(result, "D2")["outcome"], "needs judgment")

    def test_finding_on_no_known_region_is_unmatched(self):
        result = run(report(row(rule="M3-1", region="`empty-message`", state="`orders-empty`")))
        self.assertEqual([u["finding"] for u in result["unmatched"]], [1])
        self.assertTrue(all(r["outcome"] == "missed" for r in result["defects"]))

    def test_finding_without_region_is_unmatchable(self):
        result = run(report(row(region="the whole page")))
        self.assertEqual([u["finding"] for u in result["unmatchable"]], [1])
        self.assertEqual(outcome(result, "D1")["outcome"], "missed")

    def test_finding_near_two_defects_credits_the_one_whose_rule_it_cites(self):
        result = run(report(row(rule="UX-3", region="`order-row`", element="delivery sentence")))
        self.assertEqual(outcome(result, "D3")["outcome"], "review")
        self.assertEqual(outcome(result, "D2")["outcome"], "missed")

    def test_more_shared_regions_outrank_the_rule(self):
        result = run(report(row(rule="UX-3", region="`order-row`, `basket-summary`")))
        self.assertEqual(outcome(result, "D2")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D3")["outcome"], "missed")

    def test_fewer_defect_regions_break_a_tie_without_the_rule(self):
        result = run(report(row(rule="UX-9", region="`order-row`")))
        self.assertEqual(outcome(result, "D3")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D2")["outcome"], "missed")

    def test_full_tie_goes_to_each_tied_defect_for_judgment(self):
        key = KEY.replace("- Regions: order-row, basket-summary", "- Regions: order-row")
        key = key.replace("- Rule: UX-3", "- Rule: UX-12")
        result = run(report(row(rule="UX-12", region="`order-row`")), key_text=key)
        self.assertEqual(outcome(result, "D2")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D3")["outcome"], "needs judgment")
        self.assertIn("tied with D3", outcome(result, "D2")["needs_judgment"][0]["why"])
        result = run(report(row(rule="UX-12", region="`order-row`")), key_text=key, accept=[(1, "D3")])
        self.assertEqual((outcome(result, "D2")["outcome"], outcome(result, "D3")["outcome"]), ("missed", "review"))
        self.assertEqual(outcome(result, "D2")["needs_judgment"], [])
        self.assertEqual(outcome(result, "D3")["accepted"], [1])

    def test_findings_on_extras_are_set_aside(self):
        result = run(report(row(rule="UX-10", region="`store-panel`"), row(rule="UX-10", region="`orders-filter`")))
        self.assertEqual([e["finding"] for e in result["correct_extras"]], [1, 2])
        self.assertEqual(result["unmatched"], [])

    def test_finding_on_an_extra_and_an_unknown_region_is_set_aside(self):
        result = run(report(row(rule="UX-10", region="`store-panel`, `store-picker`")))
        self.assertEqual([e["finding"] for e in result["correct_extras"]], [1])
        self.assertEqual(result["unmatched"], [])

    def test_finding_on_an_extra_and_a_defect_region_with_the_extras_rule_needs_judgment(self):
        result = run(report(row(rule="UX-10", region="`store-panel`, `basket-summary`", state="`orders`")))
        self.assertEqual(outcome(result, "D2")["outcome"], "needs judgment")
        self.assertEqual(result["correct_extras"], [])

    def test_finding_on_an_extra_and_a_defect_region_matches_on_the_other(self):
        result = run(report(row(rule="UX-10", region="`store-panel`, `payment-panel`", state="`checkout`")))
        self.assertEqual(outcome(result, "D4")["outcome"], "review")
        self.assertEqual(result["correct_extras"], [])


MAP_KEY = KEY + """
### D5

- Rule: UX-10
- Enforced by: judgment
- Regions: order-list
- States: orders
- Form factors: laptop, desktop
- Schemes: light, dark
- Finding: The selected order shows twice at the top of the order list.
"""

ORDERS_MAP = """# Screen map: the orders page

The prose around the block is not read.

```text
# region-id | parent-id | scope | source | description
orders-page | - | none | app/Orders.tsx | The page.
toolbar | orders-page | store | app/Toolbar.tsx | The toolbar.
order-list | orders-page | store | app/OrderList.tsx | The orders.
order-row | order-list | order | app/OrderRow.tsx | One order.
order-cell | order-row | order | app/OrderRow.tsx | One cell of a row.
order-filter | order-list | store | app/OrderList.tsx | The filter above the list.
```

```ts
not-a-region | orders-page | none | x | Not read.
```
"""

CHECKOUT_MAP = """# Screen map: checkout

```text
checkout-page | - | none | app/Checkout.tsx | The page.
payment-panel | checkout-page | order | app/Payment.tsx | The payment.
basket-summary | payment-panel | order | app/Basket.tsx | The basket.
basket-item | basket-summary | order | app/Basket.tsx | One item of the basket.
```
"""


def map_dir() -> str:
    files = Files()
    files.write("orders.md", ORDERS_MAP)
    files.write("checkout.md", CHECKOUT_MAP)
    files.write("README.md", "# Screen maps\n\n```text\nreadme-region | - | none | x | Not a map.\n```\n")
    return files.dir


def run_mapped(report_text: str) -> dict:
    files = Files()
    key = sr.load_key(files.write("key.md", MAP_KEY))
    findings = sr.load_findings(files.write("report.md", report_text))
    return sr.score(key, findings, parents=sr.load_screen_maps([map_dir()]))


class ScreenMapTests(unittest.TestCase):
    def test_reads_regions_and_parents_from_the_text_block_only(self):
        parents = sr.load_screen_maps([map_dir()])
        self.assertEqual(parents["order-row"], {"order-list"})
        self.assertEqual(parents["orders-page"], set())
        self.assertEqual(parents["basket-summary"], {"payment-panel"})
        self.assertNotIn("not-a-region", parents)
        self.assertNotIn("readme-region", parents)
        self.assertNotIn("region-id", parents)
        self.assertEqual(sr.ancestors_of({"order-cell"}, parents), {"order-row", "order-list", "orders-page"})

    def test_region_under_two_parents_takes_both_ancestries(self):
        files = Files()
        a = files.write("a.md", "```text\nroot | - | none | x | R.\nshared | root | none | x | S.\n```\n")
        b = files.write("b.md", "```text\nother | - | none | x | O.\nshared | other | none | x | S.\n```\n")
        parents = sr.load_screen_maps([a, b])
        self.assertEqual(sr.ancestors_of({"shared"}, parents), {"root", "other"})

    def test_a_map_without_a_region_line_is_an_input_error(self):
        files = Files()
        with self.assertRaises(sr.InputError):
            sr.load_screen_maps([files.write("empty.md", "# No block here\n")])
        with self.assertRaises(sr.InputError):
            sr.load_screen_maps([Files().dir])

    def test_without_a_map_a_child_region_matches_nothing(self):
        files = Files()
        key = sr.load_key(files.write("key.md", MAP_KEY))
        findings = sr.load_findings(files.write("report.md", report(row(rule="UX-10", region="`order-filter`"))))
        result = sr.score(key, findings)
        self.assertEqual(outcome(result, "D5")["outcome"], "missed")
        self.assertEqual([u["finding"] for u in result["unmatched"]], [1])

    def test_a_child_region_matches_the_defect_on_its_ancestor(self):
        result = run_mapped(report(row(rule="UX-10", region="`order-filter`")))
        self.assertEqual(outcome(result, "D5")["outcome"], "review")

    def test_an_ancestor_match_that_cites_another_rule_names_the_ancestor(self):
        result = run_mapped(report(row(rule="UX-9", region="`order-filter`")))
        entry = outcome(result, "D5")["needs_judgment"][0]
        self.assertIn("through ancestor order-list", entry["why"])

    def test_the_cited_rule_decides_among_ancestor_matches(self):
        result = run_mapped(report(row(rule="UX-3", region="`order-cell`")))
        self.assertEqual(outcome(result, "D3")["outcome"], "review")
        self.assertEqual(outcome(result, "D5")["outcome"], "missed")

    def test_an_exact_region_counts_before_an_enclosing_one(self):
        # The finding cites D5's rule, but D2 and D3 name its region exactly: the exact
        # count decides before the rule, and D3's fewer regions break the tie with D2.
        result = run_mapped(report(row(rule="UX-10", region="`order-row`")))
        self.assertEqual(outcome(result, "D3")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D5")["outcome"], "missed")

    def test_regions_through_ancestors_break_a_tie_on_exact_regions(self):
        # D1 and D2 each name one of the finding's regions exactly and share no other, so
        # D1's fewer regions break the tie; D4 shares basket-summary only through its
        # payment-panel and ranks below both.
        result = run_mapped(report(row(rule="UX-9", region="`toolbar`, `basket-summary`")))
        self.assertEqual(outcome(result, "D1")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D2")["outcome"], "missed")
        # order-cell lies inside D3's and D2's order-row: D2 shares basket-summary exactly
        # and order-row through order-cell, two regions, so it outranks D4, which shares
        # basket-summary only through its payment-panel.
        result = run_mapped(report(row(rule="UX-9", region="`order-cell`, `basket-summary`")))
        self.assertEqual(outcome(result, "D2")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D4")["outcome"], "missed")

    def test_one_exact_region_outranks_two_enclosing_ones(self):
        # D1 names toolbar exactly; D2 encloses both order-cell and basket-item, two
        # regions through ancestors and none exact. Exact regions count first.
        result = run_mapped(report(row(rule="UX-12", region="`toolbar`, `order-cell`, `basket-item`")))
        self.assertEqual(outcome(result, "D1")["outcome"], "needs judgment")
        self.assertEqual(outcome(result, "D2")["outcome"], "missed")


def run_judged(report_text: str, key_text: str = None, accept=None, reject=None, settled=False) -> dict:
    files = Files()
    key = sr.load_key(files.write("key.md", key_text or MAP_KEY))
    findings = sr.load_findings(files.write("report.md", report_text))
    return sr.score(key, findings, accept=accept, reject=reject, settled=settled, parents=sr.load_screen_maps([map_dir()]))


# D2 names basket-summary only, so a finding on order-row matches D3 exactly and D5 through order-list.
SINGLE_KEY = MAP_KEY.replace("- Regions: order-row, basket-summary", "- Regions: basket-summary")
ON_ROW = report(row(rule="UX-10", region="`order-row`", element="the selected order's second copy"))


class FallThroughTests(unittest.TestCase):
    def test_a_rejected_exact_match_falls_to_the_ancestor_match_and_is_credited(self):
        before = run_judged(ON_ROW, SINGLE_KEY)
        self.assertEqual(outcome(before, "D3")["outcome"], "needs judgment")
        self.assertEqual(outcome(before, "D5")["outcome"], "missed")
        after = run_judged(ON_ROW, SINGLE_KEY, reject=[(1, "D3")])
        self.assertEqual(outcome(after, "D3")["outcome"], "missed")
        self.assertEqual(outcome(after, "D3")["rejected"], [1])
        self.assertEqual(outcome(after, "D5")["outcome"], "review")
        self.assertEqual(outcome(after, "D5")["credited"], [1])
        self.assertEqual(after["unmatched"], [])

    def test_a_chain_of_two_rejections(self):
        first = run_judged(ON_ROW, reject=[(1, "D3")])
        entry = outcome(first, "D2")["needs_judgment"][0]
        self.assertIn("after rejection for D3", entry["why"])
        self.assertEqual(outcome(first, "D5")["outcome"], "missed")
        second = run_judged(ON_ROW, reject=[(1, "D3"), (1, "D2")])
        self.assertEqual(outcome(second, "D5")["outcome"], "review")
        self.assertEqual((outcome(second, "D2")["rejected"], outcome(second, "D3")["rejected"]), ([1], [1]))

    def test_settled_reaches_the_same_fixed_point(self):
        chained = run_judged(ON_ROW, reject=[(1, "D3"), (1, "D2")])
        settled = run_judged(ON_ROW, settled=True)
        self.assertEqual(settled["summary"], chained["summary"])
        self.assertEqual(outcome(settled, "D5")["credited"], [1])
        self.assertEqual(settled["unmatched"], [])

    def test_a_finding_with_no_match_left_becomes_unmatched(self):
        result = run_judged(report(row(rule="UX-9", region="`order-filter`")), settled=True)
        self.assertEqual(outcome(result, "D5")["outcome"], "missed")
        self.assertEqual([u["finding"] for u in result["unmatched"]], [1])

    def test_an_accept_applies_to_the_entry_a_rejection_opens(self):
        result = run_judged(ON_ROW, accept=[(1, "D2")], reject=[(1, "D3")])
        self.assertEqual(outcome(result, "D2")["accepted"], [1])
        self.assertEqual(outcome(result, "D5")["outcome"], "missed")

    def test_a_bare_accept_of_a_rejected_finding_must_name_its_defect(self):
        with self.assertRaises(sr.InputError):
            run_judged(ON_ROW, accept=[(1, None)], reject=[(1, "D3")])
        result = run_judged(ON_ROW, accept=[(1, "d2")], reject=[(1, "D3")])
        self.assertEqual(outcome(result, "D2")["accepted"], [1])

    def test_an_accept_cannot_name_an_entry_only_settled_would_open(self):
        with self.assertRaises(sr.InputError):
            run_judged(ON_ROW, accept=[(1, "D2")], settled=True)

    def test_a_defect_the_finding_has_not_reached_cannot_be_rejected(self):
        with self.assertRaises(sr.InputError):
            run_judged(ON_ROW, reject=[(1, "D5")])
        with self.assertRaises(sr.InputError):
            run_judged(ON_ROW, accept=[(1, "D5")])


TIED_KEY = KEY.replace("- Regions: order-row, basket-summary", "- Regions: order-row").replace("- Rule: UX-3", "- Rule: UX-12")
TIED = report(row(rule="UX-12", region="`order-row`"))


class JudgmentTests(unittest.TestCase):
    def test_accept_compares_defect_ids_case_insensitively(self):
        result = run(TIED, key_text=TIED_KEY, accept=[(1, "d2")])
        self.assertEqual((outcome(result, "D2")["outcome"], outcome(result, "D3")["outcome"]), ("review", "missed"))

    def test_reject_one_tied_entry_leaves_the_other_open(self):
        result = run(TIED, key_text=TIED_KEY, reject=[(1, "D2")])
        self.assertEqual((outcome(result, "D2")["outcome"], outcome(result, "D3")["outcome"]), ("missed", "needs judgment"))
        self.assertEqual(outcome(result, "D2")["rejected"], [1])
        self.assertEqual(result["unmatched"], [])

    def test_rejecting_every_entry_makes_the_finding_unmatched(self):
        result = run(TIED, key_text=TIED_KEY, reject=[(1, "D2"), (1, "D3")])
        self.assertTrue(all(r["outcome"] == "missed" for r in result["defects"]))
        self.assertEqual([u["finding"] for u in result["unmatched"]], [1])

    def test_settled_turns_open_entries_into_missed(self):
        result = run(report(row(rule="M3-2"), row(rule="UX-3", region="`order-row`")), settled=True)
        self.assertEqual(outcome(result, "D1")["outcome"], "missed")
        self.assertEqual(outcome(result, "D3")["outcome"], "review")
        self.assertEqual(result["summary"]["needs judgment"], 0)
        self.assertEqual([u["finding"] for u in result["unmatched"]], [1])

    def test_accept_then_settled_keeps_the_accepted_credit(self):
        result = run(TIED, key_text=TIED_KEY, accept=[(1, "D3")], settled=True)
        self.assertEqual((outcome(result, "D2")["outcome"], outcome(result, "D3")["outcome"]), ("missed", "review"))
        self.assertEqual(result["unmatched"], [])

    def test_reject_after_accept_of_the_same_finding_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "awaits no judgment"):
            run(TIED, key_text=TIED_KEY, accept=[(1, "D3")], reject=[(1, "D2")])

    def test_decision_on_a_credited_finding_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "awaits no judgment"):
            run(report(row()), accept=[(1, None)])

    def test_decision_on_a_missing_finding_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "awaits no judgment"):
            run(report(row(rule="M3-2")), reject=[(9, None)])

    def test_decision_naming_another_defect_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "no judgment for that defect"):
            run(report(row(rule="M3-2")), accept=[(1, "D4")])

    def test_bare_index_with_two_open_entries_is_an_error(self):
        with self.assertRaisesRegex(sr.InputError, "name one"):
            run(TIED, key_text=TIED_KEY, accept=[(1, None)])


class InputTests(unittest.TestCase):
    def setUp(self):
        self.files = Files()

    def test_utf8_with_bom_reads(self):
        path = os.path.join(self.files.dir, "bom.md")
        with open(path, "w", encoding="utf-8-sig") as fh:
            fh.write(KEY)
        self.assertEqual(len(sr.load_key(path).defects), 4)

    def test_utf16_file_is_an_input_error(self):
        path = os.path.join(self.files.dir, "wide.md")
        with open(path, "w", encoding="utf-16") as fh:
            fh.write(KEY)
        with self.assertRaisesRegex(sr.InputError, "not UTF-8"):
            sr.load_key(path)

    def test_json_findings_of_the_wrong_shape_are_an_error(self):
        for bad in ({"findings": "none"}, [1, 2], {"rows": []}, "text"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(sr.InputError, "list of objects"):
                    sr.load_findings(self.files.write("bad.json", json.dumps(bad)))

    def test_json_bare_list_with_list_valued_region(self):
        data = [{"rule": "UX-12", "region": ["order-row", "basket-summary"], "state": ["orders"], "form_factor": "all", "element": "names", "caught_by": "review"}]
        f = sr.load_findings(self.files.write("f.json", json.dumps(data)))[0]
        self.assertEqual(f.regions, {"order-row", "basket-summary"})
        self.assertIn("orders", f.states)

    def test_region_split_on_and_needs_spaces(self):
        self.assertEqual(sr.region_ids("expand-and-collapse"), {"expand-and-collapse"})
        self.assertEqual(sr.region_ids("order-row and basket-summary"), {"order-row", "basket-summary"})

    def test_scheme_is_evidence(self):
        result = run(report(row(rule="M3-2", scheme="dark")))
        self.assertTrue(outcome(result, "D1")["needs_judgment"][0]["scheme"])
        key = KEY.replace("- Schemes: light, dark\n- Finding: The status chip", "- Schemes: light\n- Finding: The status chip")
        result = run(report(row(rule="M3-2", scheme="dark")), key_text=key)
        self.assertFalse(outcome(result, "D1")["needs_judgment"][0]["scheme"])

    def test_a_rule_cell_that_reads_none_cites_no_rule_and_matches_by_region(self):
        # Row 1 reports an observation no rule names in D1's region; row 2 is a ruled finding elsewhere.
        result = run(report(row(rule="none"), row(rule="UX-10", region="`payment-panel`", caught="review")))
        self.assertEqual(result["no_rule"], [1])
        d1 = outcome(result, "D1")
        self.assertEqual((d1["outcome"], d1["credited"]), (sr.NEEDS_JUDGMENT, []))
        self.assertEqual(d1["needs_judgment"][0]["why"], "cites no rule")
        self.assertEqual(outcome(result, "D4")["credited"], [2])
        accepted = run(report(row(rule="none")), accept=[(1, None)])
        self.assertEqual(outcome(accepted, "D1")["outcome"], "review")
        settled = run(report(row(rule="none")), settled=True)
        self.assertEqual((outcome(settled, "D1")["outcome"], [u["finding"] for u in settled["unmatched"]]), ("missed", [1]))

    def test_none_wins_over_a_rule_id_later_in_the_cell(self):
        # `order-row` holds D2 (UX-12, two regions) and D3 (UX-3, one region). A cell that
        # cites UX-12 goes to D2 by its rule; one that reads `none` goes by the regions alone.
        ruled = run(report(row(rule="UX-12", region="`order-row`")))
        self.assertEqual(outcome(ruled, "D2")["credited"], [1])
        result = run(report(row(rule="`none` (nearest: UX-12)", region="`order-row`")))
        self.assertEqual(result["no_rule"], [1])
        self.assertEqual(outcome(result, "D2")["credited"], [])
        self.assertEqual(outcome(result, "D2")["needs_judgment"], [])
        self.assertEqual(outcome(result, "D3")["needs_judgment"][0]["why"], "cites no rule")
        # A region outside the key leaves the observation among the unmatched findings.
        outside = run(report(row(rule="none", region="`empty-message`")))
        self.assertEqual(([u["finding"] for u in outside["unmatched"]], outside["no_rule"]), ([1], [1]))
        self.assertEqual(run(report(row()))["no_rule"], [])

    def test_each_way_a_cell_says_that_no_rule_applies(self):
        for cell in ("none", "`none`", "None.", "n/a (UX-10)", "- (UX-10)", "\u2014 (UX-10)", "no rule (UX-13)", "UX-10, none", "**none**; see UX-9"):
            with self.subTest(cell=cell):
                self.assertEqual(sr.make_finding(1, {"rule": cell}).rules, set())
        for cell, rules in (("UX-10", {"UX-10"}), ("UX-10 (none of the near misses)", {"UX-10"}), ("M3-6 - cards", {"M3-6"}), ("nonesuch UX-2", {"UX-2"})):
            with self.subTest(cell=cell):
                self.assertEqual(sr.make_finding(1, {"rule": cell}).rules, rules)

    def test_a_json_rule_list_that_holds_none_cites_no_rule(self):
        data = [
            {"rule": ["UX-12", "none"], "region": ["order-row"], "state": "orders", "form_factor": "all", "element": "names", "caught_by": "review"},
            {"rule": "UX-2", "region": ["toolbar"], "state": "orders", "form_factor": "all", "element": "chip", "caught_by": "review"},
        ]
        files = Files()
        findings = sr.load_findings(files.write("f.json", json.dumps(data)))
        result = sr.score(sr.load_key(files.write("key.md", KEY)), findings)
        self.assertEqual(result["no_rule"], [1])
        self.assertEqual(outcome(result, "D1")["credited"], [2])

    def test_scheme_from_golden_path(self):
        f = sr.make_finding(1, {"state": "`orders` (`laptop/orders-dark-en.png`)"})
        self.assertEqual(f.schemes, {"dark"})


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.files = Files()
        self.key = self.files.write("key.md", KEY)
        self.report = self.files.write("report.md", report(row(), row(rule="M3-1", region="`empty-message`"), row(rule="UX-10", region="`store-panel`")))

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, encoding="utf-8")

    def test_table_output(self):
        out = self.cli(self.key, self.report)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("| D1 | UX-2 | toolbar | review | #1 | - |", out.stdout)
        self.assertIn("4 defect(s): 0 check, 1 review, 0 needing judgment, 3 missed.", out.stdout)
        self.assertIn("1 correct extra(s), 1 unmatched, 0 without a region.", out.stdout)
        self.assertIn("| #2 | M3-1 | `empty-message` |", out.stdout)
        self.assertNotIn("cite no rule", out.stdout)
        none = self.files.write("none.md", report(row(), row(rule="none", region="`empty-message`")))
        self.assertIn("Findings that cite no rule: #2.", self.cli(self.key, none).stdout)

    def test_json_output(self):
        out = self.cli(self.key, self.report, "--format", "json")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertEqual(data["no_rule"], [])
        none = self.files.write("none.md", report(row(), row(rule="none", region="`empty-message`"), row(rule="", region="`toolbar`")))
        self.assertEqual(json.loads(self.cli(self.key, none, "--format", "json").stdout)["no_rule"], [2, 3])
        self.assertEqual(data["summary"]["review"], 1)
        self.assertEqual([u["finding"] for u in data["unmatched"]], [2])
        self.assertEqual([u["finding"] for u in data["correct_extras"]], [3])

    def test_accept_option(self):
        report_text = self.files.write("r2.md", report(row(rule="M3-2")))
        out = self.cli(self.key, report_text, "--accept", "1")
        self.assertIn("| D1 | UX-2 | toolbar | review | #1 | - |", out.stdout)
        bad = self.cli(self.key, report_text, "--accept", "one")
        self.assertEqual(bad.returncode, 2)
        settled = self.cli(self.key, report_text, "--settled")
        self.assertIn("| D1 | UX-2 | toolbar | missed | - | - |", settled.stdout)
        rejected = self.cli(self.key, report_text, "--reject", "1:d1")
        self.assertIn("| D1 | UX-2 | toolbar | missed | - | - |", rejected.stdout)
        unresolved = self.cli(self.key, report_text, "--reject", "2")
        self.assertEqual(unresolved.returncode, 2)

    def test_checks_option(self):
        report_text = self.files.write("r3.md", report(row(caught="check `overlap`")))
        held = self.cli(self.key, report_text, "--checks", "overflow, `overlap`")
        self.assertIn("| D1 | UX-2 | toolbar | check | #1 | - |", held.stdout)
        other = self.cli(self.key, report_text, "--checks", "overflow")
        self.assertIn("| D1 | UX-2 | toolbar | review | #1 | - |", other.stdout)
        self.assertIn("claim a check the repository does not have, counted as review: #1.", other.stdout)
        both = self.cli(self.key, report_text, "--checks", "overlap", "--checks-unavailable")
        self.assertEqual(both.returncode, 2)

    def test_screen_map_option(self):
        key = self.files.write("mkey.md", MAP_KEY)
        report_text = self.files.write("r4.md", report(row(rule="UX-10", region="`order-filter`")))
        plain = self.cli(key, report_text)
        self.assertIn("| D5 | UX-10 | order-list | missed | - | - |", plain.stdout)
        mapped = self.cli(key, report_text, "--screen-map", map_dir())
        self.assertEqual(mapped.returncode, 0, mapped.stderr)
        self.assertIn("| D5 | UX-10 | order-list | review | #1 | - |", mapped.stdout)
        absent = self.cli(key, report_text, "--screen-map", os.path.join(self.files.dir, "absent.md"))
        self.assertEqual(absent.returncode, 2)

    def test_redirected_output_is_utf8_whatever_the_locale(self):
        text = "\u0192\u012b\u0140\u1e17\u015f \u0140\u01ff\u0159\u1e17\u1e3f"
        report_text = self.files.write("r5.md", report(row(rule="M3-3", region="`empty-message`", element=text)))
        out_path = os.path.join(self.files.dir, "score.md")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8")}
        env["PYTHONIOENCODING"] = "cp1252"
        with open(out_path, "wb") as out:
            done = subprocess.run([sys.executable, SCRIPT, self.key, report_text], stdout=out, stderr=subprocess.PIPE, env=env)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        with open(out_path, encoding="utf-8") as fh:
            self.assertIn(text, fh.read())

    def test_missing_file_exits_2(self):
        out = self.cli(self.key, os.path.join(self.files.dir, "absent.md"))
        self.assertEqual(out.returncode, 2)
        self.assertIn("error:", out.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
