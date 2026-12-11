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

    def test_json_output(self):
        out = self.cli(self.key, self.report, "--format", "json")
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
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

    def test_missing_file_exits_2(self):
        out = self.cli(self.key, os.path.join(self.files.dir, "absent.md"))
        self.assertEqual(out.returncode, 2)
        self.assertIn("error:", out.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
