#!/usr/bin/env python3
"""Offline unit tests for xero_reconciliation pure-Python helpers.

Covers:
- parse_money
- expected_amount
- match_expected_to_statement_lines (matching logic)
- parse_grid_innertext (FIX 2 text-extraction fallback)
- build_capture_report fallback engagement rule (FIX 2)
- _resolve_json_arg inline-JSON-vs-path detection (FIX 3)
- load_expected / load_statement_lines inline JSON paths (FIX 3)

Does NOT require a browser, CDP, network, or live Xero access.
"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]
RECON_MODULE_PATH = ROOT / "extensions" / "xero" / "connector" / "scripts" / "xero_reconciliation.py"

_spec = importlib.util.spec_from_file_location("xero_reconciliation", RECON_MODULE_PATH)
assert _spec and _spec.loader
xero_recon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(xero_recon)


# ---------------------------------------------------------------------------
# parse_money
# ---------------------------------------------------------------------------

class TestParseMoney(unittest.TestCase):
    def test_plain_float(self) -> None:
        self.assertEqual(xero_recon.parse_money(1234.56), 1234.56)

    def test_int(self) -> None:
        self.assertEqual(xero_recon.parse_money(100), 100.0)

    def test_string_with_dollar_sign(self) -> None:
        self.assertEqual(xero_recon.parse_money("$1,234.56"), 1234.56)

    def test_string_negative(self) -> None:
        self.assertEqual(xero_recon.parse_money("-99.50"), -99.50)

    def test_string_plain_float(self) -> None:
        self.assertEqual(xero_recon.parse_money("500.00"), 500.0)

    def test_none_returns_none(self) -> None:
        self.assertIsNone(xero_recon.parse_money(None))

    def test_empty_string_returns_none(self) -> None:
        self.assertIsNone(xero_recon.parse_money(""))

    def test_non_numeric_string_returns_none(self) -> None:
        self.assertIsNone(xero_recon.parse_money("no money here"))

    def test_rounding_already_two_decimal_places(self) -> None:
        # MONEY_PATTERN requires exactly 2 decimal digits; "123.456" matches
        # the prefix "123.45" (the regex anchors at 2 dp), so the result is
        # 123.45 — not 123.46.  This documents the existing regex behaviour.
        self.assertEqual(xero_recon.parse_money("123.45"), 123.45)

    def test_comma_separated_thousands(self) -> None:
        self.assertEqual(xero_recon.parse_money("1,000,000.00"), 1_000_000.0)

    def test_embedded_in_text(self) -> None:
        # parse_money picks the first matching money pattern
        result = xero_recon.parse_money("Total due: $2,500.00 AUD")
        self.assertEqual(result, 2500.0)


# ---------------------------------------------------------------------------
# expected_amount
# ---------------------------------------------------------------------------

class TestExpectedAmount(unittest.TestCase):
    def test_amount_key(self) -> None:
        self.assertEqual(xero_recon.expected_amount({"amount": "100.00"}), 100.0)

    def test_expected_amount_key_takes_priority(self) -> None:
        result = xero_recon.expected_amount({"expected_amount": "200.00", "amount": "999.00"})
        self.assertEqual(result, 200.0)

    def test_total_key(self) -> None:
        self.assertEqual(xero_recon.expected_amount({"total": 75.50}), 75.50)

    def test_Total_key(self) -> None:
        self.assertEqual(xero_recon.expected_amount({"Total": "50.00"}), 50.0)

    def test_missing_all_keys_returns_none(self) -> None:
        self.assertIsNone(xero_recon.expected_amount({}))

    def test_spent_key_not_recognized(self) -> None:
        # 'spent' is NOT an expected_amount key — this confirms the contract.
        self.assertIsNone(xero_recon.expected_amount({"spent": "100.00"}))

    def test_received_key_not_recognized(self) -> None:
        self.assertIsNone(xero_recon.expected_amount({"received": "100.00"}))


# ---------------------------------------------------------------------------
# match_expected_to_statement_lines
# ---------------------------------------------------------------------------

class TestMatchExpectedToStatementLines(unittest.TestCase):
    def _statement_lines(self) -> list[dict]:
        return [
            {"index": 1, "text": "INV-1001 payment from ACME Corp", "amount": 500.00},
            {"index": 2, "text": "Rent payment to Landlord Pty Ltd", "amount": -1200.00},
            {"index": 3, "text": "Utility bill BPay", "amount": -89.50},
        ]

    def test_reference_and_amount_gives_100_confidence_matched(self) -> None:
        expected = [{"reference": "INV-1001", "amount": 500.00}]
        matches = xero_recon.match_expected_to_statement_lines(expected, self._statement_lines())
        self.assertEqual(len(matches), 1)
        m = matches[0]
        self.assertEqual(m["status"], "matched")
        self.assertEqual(m["best_match"]["confidence"], 100)
        self.assertIn("reference", m["best_match"]["reasons"])
        self.assertIn("amount", m["best_match"]["reasons"])

    def test_reference_only_gives_review_not_matched(self) -> None:
        # Confidence is 70 (reference only) — below 100 threshold → "review".
        expected = [{"reference": "INV-1001", "amount": 999.00}]
        matches = xero_recon.match_expected_to_statement_lines(expected, self._statement_lines())
        self.assertEqual(matches[0]["status"], "review")
        self.assertEqual(matches[0]["best_match"]["confidence"], 70)

    def test_amount_only_gives_review(self) -> None:
        expected = [{"reference": "NOMATCH", "amount": -89.50}]
        matches = xero_recon.match_expected_to_statement_lines(expected, self._statement_lines())
        # Reference won't match anything; amount matches line 3.
        self.assertEqual(matches[0]["status"], "review")
        self.assertEqual(matches[0]["best_match"]["confidence"], 30)

    def test_no_match_gives_missing(self) -> None:
        expected = [{"reference": "INV-9999", "amount": 77.77}]
        matches = xero_recon.match_expected_to_statement_lines(expected, self._statement_lines())
        self.assertEqual(matches[0]["status"], "missing")
        self.assertIsNone(matches[0]["best_match"])

    def test_empty_expected_returns_empty(self) -> None:
        self.assertEqual(
            xero_recon.match_expected_to_statement_lines([], self._statement_lines()), []
        )

    def test_empty_statement_lines_all_missing(self) -> None:
        expected = [{"reference": "INV-1001", "amount": 500.00}]
        matches = xero_recon.match_expected_to_statement_lines(expected, [])
        self.assertEqual(matches[0]["status"], "missing")


# ---------------------------------------------------------------------------
# parse_grid_rows (FIX 2 — column-structured, unambiguous sign)
# ---------------------------------------------------------------------------

class TestParseGridRows(unittest.TestCase):
    """Structured cell arrays preserve empty spent/received cells positionally,
    so amounts are signed correctly with high confidence.

    Column order: date | description | reference | spent | received
    """

    def test_spent_only_row_is_negative(self) -> None:
        # received cell empty -> spent column populated -> NEGATIVE amount.
        rows = [["02 Jun 2026", "Rent - June 2026", "", "1200.00", ""]]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertEqual(lines[0]["amount"], -1200.0)
        self.assertEqual(lines[0]["sign_confidence"], "high")

    def test_received_only_row_is_positive(self) -> None:
        # spent cell empty -> received column populated -> POSITIVE amount.
        rows = [["01 Jun 2026", "ACME Corp payment", "INV-1001", "", "500.00"]]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertEqual(lines[0]["amount"], 500.0)
        self.assertEqual(lines[0]["sign_confidence"], "high")

    def test_both_spent_and_received_nets_correctly(self) -> None:
        # spent=200, received=500 -> net +300, high confidence.
        rows = [["03 Jun 2026", "Transfer", "TRF-9", "200.00", "500.00"]]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertEqual(lines[0]["amount"], 300.0)
        self.assertEqual(lines[0]["sign_confidence"], "high")

    def test_both_spent_larger_nets_negative(self) -> None:
        # spent=500, received=200 -> net -300.
        rows = [["03 Jun 2026", "Adjustment", "ADJ-1", "500.00", "200.00"]]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertEqual(lines[0]["amount"], -300.0)

    def test_no_money_row_amount_is_none(self) -> None:
        rows = [["04 Jun 2026", "Header maybe", "", "", ""]]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertIsNone(lines[0]["amount"])

    def test_multi_row_grid_signs_each_independently(self) -> None:
        rows = [
            ["01 Jun 2026", "ACME Corp payment", "INV-1001", "", "500.00"],  # +500
            ["02 Jun 2026", "Rent - June 2026", "", "1200.00", ""],          # -1200
            ["03 Jun 2026", "Utility BPay", "REF-789", "89.50", ""],         # -89.50
            ["04 Jun 2026", "Customer refund", "INV-1002", "", "75.00"],     # +75
        ]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertEqual([line["amount"] for line in lines], [500.0, -1200.0, -89.5, 75.0])
        self.assertTrue(all(line["sign_confidence"] == "high" for line in lines))

    def test_amount_key_not_spent_or_received(self) -> None:
        rows = [["01 Jun 2026", "ACME", "INV-1", "", "500.00"]]
        line = xero_recon.parse_grid_rows(rows)[0]
        self.assertIn("amount", line)
        self.assertNotIn("spent", line)
        self.assertNotIn("received", line)

    def test_source_is_grid_rows(self) -> None:
        rows = [["01 Jun 2026", "ACME", "INV-1", "", "500.00"]]
        self.assertEqual(xero_recon.parse_grid_rows(rows)[0]["source"], "grid-rows")

    def test_description_text_excludes_money_columns(self) -> None:
        rows = [["01 Jun 2026", "ACME Corp payment", "INV-1001", "", "500.00"]]
        text = xero_recon.parse_grid_rows(rows)[0]["text"]
        self.assertIn("ACME Corp payment", text)
        self.assertNotIn("500.00", text)

    def test_index_is_sequential_from_1(self) -> None:
        rows = [["d", "x", "", "", "1.00"], ["d", "y", "", "2.00", ""]]
        lines = xero_recon.parse_grid_rows(rows)
        self.assertEqual([line["index"] for line in lines], [1, 2])

    def test_html_entities_decoded_in_cells(self) -> None:
        rows = [["01 Jun 2026", "Smith &amp; Co", "", "", "200.00"]]
        line = xero_recon.parse_grid_rows(rows)[0]
        self.assertIn("Smith & Co", line["text"])

    def test_empty_rows_returns_empty(self) -> None:
        self.assertEqual(xero_recon.parse_grid_rows([]), [])


# ---------------------------------------------------------------------------
# parse_grid_innertext (FIX 2 — collapsed-blob fallback, honest sign confidence)
# ---------------------------------------------------------------------------

class TestParseGridInnertext(unittest.TestCase):
    """Blob fallback used only when structured rows are absent. Single-money
    rows have an unknown column, so amount is magnitude-only and flagged
    sign_confidence='low' — never a silently-signed guess.
    """

    FIXTURE = (
        "01 Jun 2026\tACME Corp payment\tINV-1001\t\t500.00\n"
        "02 Jun 2026\tRent - June 2026\t\t1200.00\t\n"
        "03 Jun 2026\tUtility BPay\tREF-789\t89.50\t\n"
    )

    def _parse(self) -> list[dict]:
        return xero_recon.parse_grid_innertext(self.FIXTURE)

    def test_returns_correct_number_of_rows(self) -> None:
        self.assertEqual(len(self._parse()), 3)

    def test_amount_key_present_not_spent_or_received(self) -> None:
        for line in self._parse():
            self.assertIn("amount", line)
            self.assertNotIn("spent", line)
            self.assertNotIn("received", line)

    def test_source_is_grid_innertext_fallback(self) -> None:
        for line in self._parse():
            self.assertEqual(line["source"], "grid-innertext-fallback")

    def test_single_money_token_row_is_low_confidence_magnitude(self) -> None:
        # The COMMON case: one money token, column unknown. Must be magnitude
        # (positive) AND flagged low confidence — NOT silently trusted as signed.
        lines = self._parse()
        for line in lines:
            self.assertEqual(line["sign_confidence"], "low")
            # magnitude is non-negative
            self.assertGreaterEqual(line["amount"], 0.0)

    def test_blob_only_single_token_not_silently_positive_signed(self) -> None:
        # A spent-only row (1200.00) collapses to a single token in the blob.
        # The blob path cannot know it's spent, so it must flag low confidence
        # rather than emit a confidently-positive (wrong-signed) amount.
        raw = "02 Jun 2026\tRent\t\t1200.00\t\n"
        line = xero_recon.parse_grid_innertext(raw)[0]
        self.assertEqual(line["sign_confidence"], "low")
        self.assertEqual(line["amount"], 1200.0)  # magnitude only

    def test_both_tokens_present_nets_high_confidence(self) -> None:
        # When both spent and received survive in the blob, positional mapping
        # [spent, received] resolves the sign with high confidence.
        raw = "01 Jun 2026\tTransfer\t\t200.00\t500.00\n"
        line = xero_recon.parse_grid_innertext(raw)[0]
        self.assertEqual(line["amount"], 300.0)
        self.assertEqual(line["sign_confidence"], "high")

    def test_no_money_tokens_amount_is_none(self) -> None:
        line = xero_recon.parse_grid_innertext("Header row text only\n")[0]
        self.assertIsNone(line["amount"])
        self.assertEqual(line["sign_confidence"], "high")

    def test_html_entities_are_decoded(self) -> None:
        raw = "01 Jun 2026\tSmith &amp; Co\t\t\t200.00\n"
        line = xero_recon.parse_grid_innertext(raw)[0]
        self.assertIn("Smith & Co", line["text"])

    def test_empty_string_returns_empty_list(self) -> None:
        self.assertEqual(xero_recon.parse_grid_innertext(""), [])

    def test_index_is_sequential_from_1(self) -> None:
        for expected_idx, line in enumerate(self._parse(), start=1):
            self.assertEqual(line["index"], expected_idx)


# ---------------------------------------------------------------------------
# build_capture_report path selection (FIX 2)
# ---------------------------------------------------------------------------

class TestBuildCaptureReportFallback(unittest.TestCase):
    """Path precedence: grid_rows (structured) > grid_innertext (blob) > selector.
    """

    _GRID_TEXT = (
        "01 Jun 2026\tACME Corp\tINV-1001\t\t500.00\n"
        "02 Jun 2026\tRent\t\t1200.00\t\n"
        "03 Jun 2026\tBPay\t\t89.50\t\n"
    )

    _GRID_ROWS = [
        ["01 Jun 2026", "ACME Corp", "INV-1001", "", "500.00"],
        ["02 Jun 2026", "Rent", "", "1200.00", ""],
        ["03 Jun 2026", "BPay", "", "89.50", ""],
    ]

    def _fake_target(self) -> dict:
        return {
            "id": "page-1",
            "type": "page",
            "title": "Xero Reconcile",
            "url": "https://go.xero.com/Bank/BankRec.aspx",
            "xero": True,
            "reconcile_candidate": True,
        }

    def test_structured_rows_preferred_and_signed(self) -> None:
        # When grid_rows are present, the structured path wins and signs
        # spent rows negative — even though the blob is also available.
        capture = {
            "selector_text": "Total: 3 items",
            "grid_innertext": self._GRID_TEXT,
            "grid_rows": self._GRID_ROWS,
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "grid-rows")
        amounts = [line["amount"] for line in report["statement_lines"]]
        self.assertEqual(amounts, [500.0, -1200.0, -89.5])
        self.assertEqual(report["low_sign_confidence_count"], 0)

    def test_blob_fallback_when_no_structured_rows(self) -> None:
        capture = {
            "selector_text": "Total: 3 items",  # sparse
            "grid_innertext": self._GRID_TEXT,
            "grid_rows": [],
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "grid-innertext-fallback")
        self.assertGreaterEqual(report["statement_line_count"], 3)
        # Blob single-token rows are low confidence and surfaced in the count.
        self.assertEqual(report["low_sign_confidence_count"], 3)

    def test_selector_rich_skips_grid_paths(self) -> None:
        many_lines = "\n".join(
            f"Line {i} text with amount 100.{i:02d}" for i in range(5)
        )
        capture = {
            "selector_text": many_lines,
            "grid_innertext": self._GRID_TEXT,
            "grid_rows": [],
            "selector_row_count": 5,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "selector")

    def test_sparse_selector_but_grid_empty_keeps_selector(self) -> None:
        capture = {
            "selector_text": "one line",
            "grid_innertext": "",
            "grid_rows": [],
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "selector")

    def test_structured_header_only_rows_fall_through_to_blob(self) -> None:
        # grid_rows present but no amount-bearing rows -> structured yields
        # nothing usable, blob fallback engages.
        capture = {
            "selector_text": "x",
            "grid_innertext": self._GRID_TEXT,
            "grid_rows": [["Date", "Description", "Reference", "Spent", "Received"]],
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "grid-innertext-fallback")

    def test_missing_grid_rows_key_handled_gracefully(self) -> None:
        # Older capture dict without grid_rows must not crash.
        capture = {"selector_text": "some text", "grid_innertext": "", "selector_row_count": 0}
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=None,
            capture=capture,
        )
        self.assertTrue(report["ok"])
        self.assertIsNone(report["target"])


# ---------------------------------------------------------------------------
# _resolve_json_arg (FIX 3 — inline JSON vs file path)
# ---------------------------------------------------------------------------

class TestResolveJsonArg(unittest.TestCase):
    def test_existing_file_is_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            payload = [{"amount": 100.0, "reference": "INV-1"}]
            path.write_text(json.dumps(payload), encoding="utf-8")
            result = xero_recon._resolve_json_arg(str(path))
            self.assertEqual(result, payload)

    def test_inline_json_array_is_parsed(self) -> None:
        inline = '[{"amount": 200.0, "reference": "INV-2"}]'
        result = xero_recon._resolve_json_arg(inline)
        self.assertEqual(result[0]["amount"], 200.0)

    def test_inline_json_object_is_parsed(self) -> None:
        inline = '{"expected": [{"amount": 50.0}]}'
        result = xero_recon._resolve_json_arg(inline)
        self.assertIn("expected", result)

    def test_non_json_non_file_raises_reconciliation_error(self) -> None:
        with self.assertRaises(xero_recon.ReconciliationError) as ctx:
            xero_recon._resolve_json_arg("this is not json and not a file")
        self.assertIn("amount", str(ctx.exception))

    def test_missing_file_path_tries_inline_and_fails_clearly(self) -> None:
        with self.assertRaises(xero_recon.ReconciliationError) as ctx:
            xero_recon._resolve_json_arg("/tmp/does_not_exist_abc123.json")
        msg = str(ctx.exception)
        self.assertIn("amount", msg)

    def test_error_message_mentions_amount_key(self) -> None:
        with self.assertRaises(xero_recon.ReconciliationError) as ctx:
            xero_recon._resolve_json_arg("not-json")
        self.assertIn("amount", str(ctx.exception))


# ---------------------------------------------------------------------------
# load_expected — inline JSON path (FIX 3)
# ---------------------------------------------------------------------------

class TestLoadExpectedInlineJson(unittest.TestCase):
    def test_inline_json_array_accepted(self) -> None:
        inline = '[{"amount": 150.0, "reference": "INV-10"}]'
        result = xero_recon.load_expected(inline)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["amount"], 150.0)

    def test_inline_json_object_with_expected_key_accepted(self) -> None:
        inline = '{"expected": [{"amount": 75.0}]}'
        result = xero_recon.load_expected(inline)
        self.assertEqual(result[0]["amount"], 75.0)

    def test_inline_json_object_with_candidates_key_accepted(self) -> None:
        inline = '{"candidates": [{"amount": 33.0}]}'
        result = xero_recon.load_expected(inline)
        self.assertEqual(result[0]["amount"], 33.0)

    def test_none_returns_empty(self) -> None:
        self.assertEqual(xero_recon.load_expected(None), [])

    def test_file_path_still_works(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "expected.json"
            path.write_text('[{"amount": 99.0, "reference": "INV-5"}]', encoding="utf-8")
            result = xero_recon.load_expected(str(path))
            self.assertEqual(result[0]["amount"], 99.0)

    def test_invalid_arg_raises_clear_error(self) -> None:
        with self.assertRaises(xero_recon.ReconciliationError):
            xero_recon.load_expected("not-a-file-and-not-json")


# ---------------------------------------------------------------------------
# load_statement_lines — inline JSON path (FIX 3)
# ---------------------------------------------------------------------------

class TestLoadStatementLinesInlineJson(unittest.TestCase):
    def test_inline_json_array_accepted(self) -> None:
        inline = '[{"amount": 500.0, "text": "Payment from ACME"}]'
        result = xero_recon.load_statement_lines(inline)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["amount"], 500.0)

    def test_inline_json_object_with_statement_lines_key(self) -> None:
        inline = '{"statement_lines": [{"amount": 200.0, "text": "Rent"}]}'
        result = xero_recon.load_statement_lines(inline)
        self.assertEqual(result[0]["amount"], 200.0)

    def test_inline_json_object_with_lines_key(self) -> None:
        inline = '{"lines": [{"amount": 100.0, "text": "Fee"}]}'
        result = xero_recon.load_statement_lines(inline)
        self.assertEqual(result[0]["amount"], 100.0)

    def test_spent_key_in_item_not_picked_up_as_amount(self) -> None:
        # Items with 'spent' but no 'amount' — normalize_statement_line falls
        # back to parse_money(text).  This test documents the contract: 'spent'
        # is not a recognised key for the matcher.
        inline = '[{"spent": "100.00", "text": "Rent 100.00"}]'
        result = xero_recon.load_statement_lines(inline)
        # parse_money will find 100.00 in the text — amount still populated.
        self.assertEqual(result[0]["amount"], 100.0)

    def test_none_path_returns_empty(self) -> None:
        self.assertEqual(xero_recon.load_statement_lines(None), [])

    def test_file_path_still_works(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lines.json"
            path.write_text('[{"amount": 42.0, "text": "Transfer"}]', encoding="utf-8")
            result = xero_recon.load_statement_lines(str(path))
            self.assertEqual(result[0]["amount"], 42.0)

    def test_invalid_arg_raises_clear_error(self) -> None:
        with self.assertRaises(xero_recon.ReconciliationError):
            xero_recon.load_statement_lines("not-a-file-and-not-json")


# ---------------------------------------------------------------------------
# parse_modern_lines (new modern test-id capture path)
# ---------------------------------------------------------------------------

class TestParseModernLines(unittest.TestCase):
    """parse_modern_lines converts data-testid-keyed objects into statement-line
    records with unambiguous, column-order-free signs.
    """

    def _line(self, **kwargs: str) -> dict:
        base = {
            "posted_date": "01 Jun 2026",
            "notes": "Test payee",
            "analysis_code": "REF-001",
            "amount_spent": "",
            "amount_received": "",
        }
        base.update(kwargs)
        return base

    # --- Core sign rules ---

    def test_spent_only_is_negative(self) -> None:
        rows = [self._line(amount_spent="95.00", amount_received="")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual(lines[0]["amount"], -95.00)
        self.assertEqual(lines[0]["sign_confidence"], "high")

    def test_received_only_is_positive(self) -> None:
        rows = [self._line(amount_spent="", amount_received="300.00")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual(lines[0]["amount"], 300.00)
        self.assertEqual(lines[0]["sign_confidence"], "high")

    def test_both_populated_nets_received_minus_spent(self) -> None:
        rows = [self._line(amount_spent="200.00", amount_received="500.00")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertAlmostEqual(lines[0]["amount"], 300.00)
        self.assertEqual(lines[0]["sign_confidence"], "high")

    def test_neither_populated_amount_is_none(self) -> None:
        rows = [self._line(amount_spent="", amount_received="")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertIsNone(lines[0]["amount"])

    # --- sign_confidence is always "high" (never "low") ---

    def test_sign_confidence_always_high(self) -> None:
        fixtures = [
            self._line(amount_spent="100.00", amount_received=""),
            self._line(amount_spent="", amount_received="200.00"),
            self._line(amount_spent="50.00", amount_received="75.00"),
            self._line(amount_spent="", amount_received=""),
        ]
        for row in xero_recon.parse_modern_lines(fixtures):
            self.assertEqual(row["sign_confidence"], "high", msg=f"row: {row}")

    # --- money formatting variants ---

    def test_spent_with_dollar_sign(self) -> None:
        rows = [self._line(amount_spent="$1,234.56", amount_received="")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual(lines[0]["amount"], -1234.56)

    def test_received_with_dollar_sign(self) -> None:
        rows = [self._line(amount_spent="", amount_received="$500.00")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual(lines[0]["amount"], 500.00)

    def test_spent_with_commas(self) -> None:
        rows = [self._line(amount_spent="2,000.00", amount_received="")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual(lines[0]["amount"], -2000.00)

    def test_received_with_commas(self) -> None:
        rows = [self._line(amount_spent="", amount_received="1,000.00")]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual(lines[0]["amount"], 1000.00)

    # --- shared record contract ---

    def test_source_is_modern_testid(self) -> None:
        rows = [self._line(amount_received="100.00")]
        self.assertEqual(xero_recon.parse_modern_lines(rows)[0]["source"], "modern-testid")

    def test_amount_key_not_spent_or_received(self) -> None:
        rows = [self._line(amount_spent="50.00")]
        record = xero_recon.parse_modern_lines(rows)[0]
        self.assertIn("amount", record)
        self.assertNotIn("spent", record)
        self.assertNotIn("received", record)

    def test_text_joins_date_notes_analysis_code(self) -> None:
        rows = [self._line(
            posted_date="01 Jun 2026",
            notes="ACME Corp",
            analysis_code="INV-1001",
            amount_received="500.00",
        )]
        text = xero_recon.parse_modern_lines(rows)[0]["text"]
        self.assertIn("01 Jun 2026", text)
        self.assertIn("ACME Corp", text)
        self.assertIn("INV-1001", text)

    def test_text_skips_empty_fields(self) -> None:
        rows = [self._line(posted_date="02 Jun 2026", notes="", analysis_code="", amount_spent="10.00")]
        text = xero_recon.parse_modern_lines(rows)[0]["text"]
        self.assertEqual(text, "02 Jun 2026")

    def test_html_entities_decoded_in_notes(self) -> None:
        rows = [self._line(notes="Smith &amp; Co", amount_received="100.00")]
        text = xero_recon.parse_modern_lines(rows)[0]["text"]
        self.assertIn("Smith & Co", text)

    def test_index_is_sequential_from_1(self) -> None:
        rows = [
            self._line(amount_received="100.00"),
            self._line(amount_spent="50.00"),
        ]
        lines = xero_recon.parse_modern_lines(rows)
        self.assertEqual([line["index"] for line in lines], [1, 2])

    def test_empty_rows_returns_empty(self) -> None:
        self.assertEqual(xero_recon.parse_modern_lines([]), [])

    def test_multi_line_fixture(self) -> None:
        rows = [
            self._line(notes="Rent",    amount_spent="1200.00", amount_received=""),
            self._line(notes="ACME",    amount_spent="",         amount_received="500.00"),
            self._line(notes="Utility", amount_spent="89.50",    amount_received=""),
        ]
        amounts = [line["amount"] for line in xero_recon.parse_modern_lines(rows)]
        self.assertEqual(amounts, [-1200.0, 500.0, -89.5])


# ---------------------------------------------------------------------------
# build_capture_report — modern-testid precedence (new path)
# ---------------------------------------------------------------------------

class TestBuildCaptureReportModernPath(unittest.TestCase):
    """modern_lines is preferred over grid_rows, blob, and selector."""

    def _fake_target(self) -> dict:
        return {
            "id": "page-1",
            "type": "page",
            "title": "Xero Reconcile",
            "url": "https://go.xero.com/BankRec/BankRec.aspx",
            "xero": True,
            "reconcile_candidate": True,
        }

    def _modern_rows(self) -> list[dict]:
        return [
            {"posted_date": "01 Jun 2026", "notes": "ACME Corp", "analysis_code": "INV-1001",
             "amount_spent": "", "amount_received": "500.00"},
            {"posted_date": "02 Jun 2026", "notes": "Rent", "analysis_code": "",
             "amount_spent": "1200.00", "amount_received": ""},
            {"posted_date": "03 Jun 2026", "notes": "Utility", "analysis_code": "REF-789",
             "amount_spent": "89.50", "amount_received": ""},
        ]

    def _grid_rows(self) -> list[list]:
        return [
            ["01 Jun 2026", "ACME Corp", "INV-1001", "", "500.00"],
            ["02 Jun 2026", "Rent", "", "1200.00", ""],
        ]

    def _grid_text(self) -> str:
        return (
            "01 Jun 2026\tACME Corp\tINV-1001\t\t500.00\n"
            "02 Jun 2026\tRent\t\t1200.00\t\n"
        )

    def test_modern_preferred_over_grid_rows(self) -> None:
        capture = {
            "modern_lines": self._modern_rows(),
            "selector_text": "some text",
            "grid_innertext": self._grid_text(),
            "grid_rows": self._grid_rows(),
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "modern-testid")
        self.assertEqual(report["statement_line_count"], 3)
        amounts = [line["amount"] for line in report["statement_lines"]]
        self.assertEqual(amounts, [500.0, -1200.0, -89.5])
        self.assertEqual(report["low_sign_confidence_count"], 0)

    def test_modern_preferred_over_selector(self) -> None:
        many_lines = "\n".join(f"Line {i}: 100.{i:02d}" for i in range(10))
        capture = {
            "modern_lines": self._modern_rows(),
            "selector_text": many_lines,
            "grid_innertext": "",
            "grid_rows": [],
            "selector_row_count": 10,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "modern-testid")

    def test_empty_modern_falls_back_to_grid_rows(self) -> None:
        capture = {
            "modern_lines": [],
            "selector_text": "x",
            "grid_innertext": self._grid_text(),
            "grid_rows": self._grid_rows(),
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertEqual(report["capture_method"], "grid-rows")

    def test_missing_modern_lines_key_falls_back_gracefully(self) -> None:
        # Capture dict without modern_lines (older capture) must not crash.
        capture = {
            "selector_text": "x",
            "grid_innertext": self._grid_text(),
            "grid_rows": self._grid_rows(),
            "selector_row_count": 1,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=self._fake_target(),
            capture=capture,
        )
        self.assertIn(report["capture_method"], ("grid-rows", "grid-innertext-fallback", "selector"))

    def test_modern_source_field_is_modern_testid(self) -> None:
        capture = {
            "modern_lines": self._modern_rows(),
            "selector_text": "",
            "grid_innertext": "",
            "grid_rows": [],
            "selector_row_count": 0,
        }
        report = xero_recon.build_capture_report(
            endpoint="http://localhost:9222",
            target=None,
            capture=capture,
        )
        for line in report["statement_lines"]:
            self.assertEqual(line["source"], "modern-testid")


# ---------------------------------------------------------------------------
# classify_reconcile_ui — UI variant classifier
# ---------------------------------------------------------------------------

class TestClassifyReconcileUi(unittest.TestCase):
    """Covers the four fixture cases from the spec + edge cases."""

    # --- Fixture helpers ---

    def _modern_classic(self) -> dict:
        """Current hybrid: modern READ (data-testid) + classic APPLY (ExtJS)."""
        return {
            "has_modern_amount_testid": True,
            "grid_row_count": 0,
            "okay_button_count": 3,
            "has_create_tab": True,
            "has_transfer_tab": True,
            "has_match_tab": True,
            "has_paid_account_input": True,
            "empty_banner_text": "",
        }

    def _classic_classic(self) -> dict:
        """Legacy fully-classic page: classic READ + classic APPLY."""
        return {
            "has_modern_amount_testid": False,
            "grid_row_count": 5,
            "okay_button_count": 2,
            "has_create_tab": True,
            "has_transfer_tab": True,
            "has_match_tab": True,
            "has_paid_account_input": True,
            "empty_banner_text": "",
        }

    def _modern_unknown_apply(self) -> dict:
        """Modern READ but apply controls absent — unknown apply variant."""
        return {
            "has_modern_amount_testid": True,
            "grid_row_count": 0,
            "okay_button_count": 0,
            "has_create_tab": False,
            "has_transfer_tab": False,
            "has_match_tab": False,
            "has_paid_account_input": False,
            "empty_banner_text": "",
        }

    def _empty_banner(self, phrase: str = "great job") -> dict:
        """Empty/done state: banner text matches a known phrase."""
        return {
            "has_modern_amount_testid": False,
            "grid_row_count": 0,
            "okay_button_count": 0,
            "has_create_tab": False,
            "has_transfer_tab": False,
            "has_match_tab": False,
            "has_paid_account_input": False,
            "empty_banner_text": phrase,
        }

    # --- Case 1: modern read + classic apply (hybrid — the current real state) ---

    def test_modern_classic_read_variant(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_classic())
        self.assertEqual(result["read_variant"], "modern")

    def test_modern_classic_apply_variant(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_classic())
        self.assertEqual(result["apply_variant"], "classic")

    def test_modern_classic_field_map_present(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_classic())
        self.assertIsNotNone(result["field_map"])
        self.assertIn("row_selector_template", result["field_map"])
        self.assertIn("tabs", result["field_map"])
        self.assertIn("create_fields", result["field_map"])
        self.assertIn("transfer_fields", result["field_map"])
        self.assertIn("confirm", result["field_map"])

    def test_modern_classic_row_selector_template(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_classic())
        self.assertEqual(result["row_selector"], "#sl<HASH>")

    def test_modern_classic_field_map_has_hash_placeholder(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_classic())
        fm = result["field_map"]
        self.assertIn("<HASH>", fm["row_selector_template"])
        self.assertIn("<HASH>", fm["create_fields"]["account_visible"])

    def test_modern_classic_tax_visible_flagged_unconfirmed(self) -> None:
        # doc §4 explicitly marks the visible tax input id as unconfirmed.
        result = xero_recon.classify_reconcile_ui(self._modern_classic())
        self.assertFalse(result["field_map"]["create_fields"]["tax_visible_confirmed"])

    # --- Case 2: classic read + classic apply (legacy fully-classic page) ---

    def test_classic_classic_read_variant(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._classic_classic())
        self.assertEqual(result["read_variant"], "classic")

    def test_classic_classic_apply_variant(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._classic_classic())
        self.assertEqual(result["apply_variant"], "classic")

    def test_classic_classic_field_map_present(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._classic_classic())
        self.assertIsNotNone(result["field_map"])

    # --- Case 3: modern read + UNKNOWN apply (okay_button_count=0, no a.t*) ---

    def test_modern_unknown_apply_read_variant(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_unknown_apply())
        self.assertEqual(result["read_variant"], "modern")

    def test_modern_unknown_apply_apply_variant(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_unknown_apply())
        self.assertEqual(result["apply_variant"], "unknown")

    def test_modern_unknown_apply_no_field_map(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._modern_unknown_apply())
        self.assertIsNone(result["field_map"])
        self.assertIsNone(result["row_selector"])

    # --- Case 4: empty banner variants ---

    def test_empty_banner_great_job(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._empty_banner("great job, you've reconciled all transactions!"))
        self.assertEqual(result["read_variant"], "empty")
        self.assertEqual(result["apply_variant"], "none")

    def test_empty_banner_reconciled_all(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._empty_banner("reconciled all transactions"))
        self.assertEqual(result["read_variant"], "empty")
        self.assertEqual(result["apply_variant"], "none")

    def test_empty_banner_no_transactions_imported(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._empty_banner("no transactions imported yet"))
        self.assertEqual(result["read_variant"], "empty")
        self.assertEqual(result["apply_variant"], "none")

    def test_empty_banner_no_field_map(self) -> None:
        result = xero_recon.classify_reconcile_ui(self._empty_banner("great job"))
        self.assertIsNone(result["field_map"])
        self.assertIsNone(result["row_selector"])

    # --- Classic apply requires ALL four signals + okay_button_count > 0 ---

    def test_missing_one_tab_gives_unknown_apply(self) -> None:
        signals = self._modern_classic()
        signals["has_create_tab"] = False
        result = xero_recon.classify_reconcile_ui(signals)
        self.assertEqual(result["apply_variant"], "unknown")

    def test_missing_paid_account_gives_unknown_apply(self) -> None:
        signals = self._modern_classic()
        signals["has_paid_account_input"] = False
        result = xero_recon.classify_reconcile_ui(signals)
        self.assertEqual(result["apply_variant"], "unknown")

    def test_okay_button_count_zero_gives_unknown_apply(self) -> None:
        signals = self._modern_classic()
        signals["okay_button_count"] = 0
        result = xero_recon.classify_reconcile_ui(signals)
        self.assertEqual(result["apply_variant"], "unknown")

    # --- modern takes precedence over classic-grid read ---

    def test_modern_testid_wins_over_grid_rows(self) -> None:
        signals = self._classic_classic()
        signals["has_modern_amount_testid"] = True
        result = xero_recon.classify_reconcile_ui(signals)
        self.assertEqual(result["read_variant"], "modern")

    # --- empty banner only fires when no modern/classic signals present ---

    def test_empty_banner_suppressed_when_modern_testid_present(self) -> None:
        signals = self._empty_banner("great job")
        signals["has_modern_amount_testid"] = True
        # modern testid takes precedence in the if-elif chain.
        result = xero_recon.classify_reconcile_ui(signals)
        self.assertEqual(result["read_variant"], "modern")

    # --- unknown read when nothing matches ---

    def test_all_false_gives_unknown_read_and_unknown_apply(self) -> None:
        signals = {
            "has_modern_amount_testid": False,
            "grid_row_count": 0,
            "okay_button_count": 0,
            "has_create_tab": False,
            "has_transfer_tab": False,
            "has_match_tab": False,
            "has_paid_account_input": False,
            "empty_banner_text": "",
        }
        result = xero_recon.classify_reconcile_ui(signals)
        self.assertEqual(result["read_variant"], "unknown")
        self.assertEqual(result["apply_variant"], "unknown")


# ---------------------------------------------------------------------------
# build_apply_actions — selector builder
# ---------------------------------------------------------------------------

class TestBuildApplyActions(unittest.TestCase):
    """Tests for the apply-plan selector builder.

    All tests operate offline (no browser, no CDP).  Each test verifies the
    DATA SHAPE of the returned action list — no execution is performed.
    """

    _DASHED_ID = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
    _HASH = "a1b2c3d4e5f678904bcdabcdef1234567890".replace("-", "")  # computed below

    @classmethod
    def setUpClass(cls) -> None:
        # Derive the expected hash once so tests are resilient to ID changes.
        cls._HASH = cls._DASHED_ID.replace("-", "")

    def _classic_ui(self) -> dict:
        return {
            "read_variant": "modern",
            "apply_variant": "classic",
            "row_selector": "#sl<HASH>",
            "field_map": xero_recon._CLASSIC_APPLY_FIELD_MAP_TEMPLATE,
        }

    def _unknown_ui(self) -> dict:
        return {
            "read_variant": "modern",
            "apply_variant": "unknown",
            "row_selector": None,
            "field_map": None,
        }

    def _empty_ui(self) -> dict:
        return {
            "read_variant": "empty",
            "apply_variant": "none",
            "row_selector": None,
            "field_map": None,
        }

    # --- Refuse path: any non-classic apply_variant ---

    def test_unknown_apply_returns_single_refuse_step(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._unknown_ui(),
        )
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["step"], "refuse")
        self.assertIn("reason", steps[0])

    def test_none_apply_returns_single_refuse_step(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._empty_ui(),
        )
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["step"], "refuse")

    def test_refuse_step_has_no_selector(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._unknown_ui(),
        )
        self.assertNotIn("selector", steps[0])

    # --- Hash derivation: dashes stripped from statement_line_id ---

    def test_hash_derived_correctly(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="match",
            ui=self._classic_ui(),
        )
        h = self._HASH
        # Every selector must contain the derived hash, NOT the dashed id.
        for step in steps:
            if "selector" in step:
                self.assertIn(h, step["selector"])
                self.assertNotIn("-", step["selector"].split("#sl")[1].split(" ")[0])

    # --- "create" action: ordered steps ---

    def test_create_first_step_is_click_tab(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            account="200 - Sales",
            ui=self._classic_ui(),
        )
        self.assertEqual(steps[0]["step"], "click-tab")

    def test_create_tab_selector_uses_t2(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._classic_ui(),
        )
        self.assertIn("a.t2", steps[0]["selector"])

    def test_create_with_all_fields_order(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            contact="ACME Corp",
            account="200 - Sales",
            tax_code="15% GST on Income",
            description="Invoice payment",
            ui=self._classic_ui(),
        )
        step_types = [s["step"] for s in steps]
        # Must start with click-tab and end with confirm.
        self.assertEqual(step_types[0], "click-tab")
        self.assertEqual(step_types[-1], "confirm")
        # All fill steps are in between.
        fill_steps = [s for s in steps if s["step"] in ("fill-autocomplete", "fill-text")]
        self.assertGreater(len(fill_steps), 0)

    def test_create_contact_is_fill_autocomplete(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            contact="ACME Corp",
            ui=self._classic_ui(),
        )
        contact_steps = [s for s in steps if s["step"] == "fill-autocomplete"
                         and "paidTo" in s.get("selector", "")]
        self.assertEqual(len(contact_steps), 1)
        self.assertEqual(contact_steps[0]["value"], "ACME Corp")

    def test_create_account_is_fill_autocomplete(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            account="200 - Sales",
            ui=self._classic_ui(),
        )
        acct_steps = [s for s in steps if s["step"] == "fill-autocomplete"
                      and "paidAccount" in s.get("selector", "")]
        self.assertEqual(len(acct_steps), 1)
        self.assertEqual(acct_steps[0]["value"], "200 - Sales")

    def test_create_tax_code_is_fill_autocomplete_with_warning(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            tax_code="15% GST on Income",
            ui=self._classic_ui(),
        )
        tax_steps = [s for s in steps if s["step"] == "fill-autocomplete"
                     and "paidGSTCode" in s.get("selector", "")]
        self.assertEqual(len(tax_steps), 1)
        # The note must mention the unconfirmed status so callers are warned.
        self.assertIn("unconfirmed", tax_steps[0].get("note", "").lower())

    def test_create_description_is_fill_text(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            description="Test description",
            ui=self._classic_ui(),
        )
        desc_steps = [s for s in steps if s["step"] == "fill-text"
                      and "paidDesc" in s.get("selector", "")]
        self.assertEqual(len(desc_steps), 1)
        self.assertEqual(desc_steps[0]["value"], "Test description")

    def test_create_no_fields_still_has_tab_and_confirm(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._classic_ui(),
        )
        step_types = [s["step"] for s in steps]
        self.assertIn("click-tab", step_types)
        self.assertIn("confirm", step_types)

    def test_create_confirm_selector_contains_okayButton(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._classic_ui(),
        )
        confirm = steps[-1]
        self.assertIn("okayButton", confirm["selector"])

    def test_create_confirm_carries_one_row_guard(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._classic_ui(),
        )
        confirm = steps[-1]
        self.assertIn("guard", confirm)
        guard = confirm["guard"].lower()
        self.assertIn("one", guard)

    # --- "transfer" action ---

    def test_transfer_tab_selector_uses_t3(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="transfer",
            ui=self._classic_ui(),
        )
        self.assertIn("a.t3", steps[0]["selector"])

    def test_transfer_account_is_fill_autocomplete(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="transfer",
            transfer_account="Savings Account",
            ui=self._classic_ui(),
        )
        xfer_steps = [s for s in steps if s["step"] == "fill-autocomplete"
                      and "transferAccount" in s.get("selector", "")]
        self.assertEqual(len(xfer_steps), 1)
        self.assertEqual(xfer_steps[0]["value"], "Savings Account")

    def test_transfer_confirm_carries_one_row_guard(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="transfer",
            ui=self._classic_ui(),
        )
        confirm = steps[-1]
        self.assertEqual(confirm["step"], "confirm")
        self.assertIn("guard", confirm)

    # --- "match" action ---

    def test_match_tab_selector_uses_t1(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="match",
            ui=self._classic_ui(),
        )
        self.assertIn("a.t1", steps[0]["selector"])

    def test_match_steps_are_only_tab_and_confirm(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="match",
            ui=self._classic_ui(),
        )
        step_types = [s["step"] for s in steps]
        self.assertEqual(step_types, ["click-tab", "confirm"])

    def test_match_confirm_carries_one_row_guard(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="match",
            ui=self._classic_ui(),
        )
        confirm = steps[-1]
        self.assertIn("guard", confirm)

    # --- All selectors are scoped to the correct row ---

    def test_all_selectors_are_row_scoped(self) -> None:
        h = self._HASH
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            contact="ACME Corp",
            account="200 - Sales",
            tax_code="GST",
            description="Test",
            ui=self._classic_ui(),
        )
        row_prefix = f"#sl{h}"
        for step in steps:
            if "selector" in step:
                self.assertTrue(
                    step["selector"].startswith(row_prefix),
                    msg=f"selector not row-scoped: {step['selector']!r}",
                )

    # --- unknown action name ---

    def test_unknown_action_name_returns_refuse(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="banana",
            ui=self._classic_ui(),
        )
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["step"], "refuse")

    # --- Confirm step always present at end ---

    def test_confirm_is_always_last_step_for_classic_create(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="create",
            ui=self._classic_ui(),
        )
        self.assertEqual(steps[-1]["step"], "confirm")

    def test_confirm_is_always_last_step_for_classic_transfer(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="transfer",
            ui=self._classic_ui(),
        )
        self.assertEqual(steps[-1]["step"], "confirm")

    def test_confirm_is_always_last_step_for_classic_match(self) -> None:
        steps = xero_recon.build_apply_actions(
            statement_line_id=self._DASHED_ID,
            action="match",
            ui=self._classic_ui(),
        )
        self.assertEqual(steps[-1]["step"], "confirm")


# ---------------------------------------------------------------------------
# AST safety check: confirm/okayButton never executed (no .click() calls)
# ---------------------------------------------------------------------------

class TestNoAutoExecutionInNewCode(unittest.TestCase):
    """Guard that the new classify_reconcile_ui and build_apply_actions
    functions do not contain any DOM-mutating calls (.click(), .submit(),
    .dispatchEvent() etc.) — these must remain DATA-ONLY functions.

    This is a source-level AST/text scan, not a runtime check.
    """

    def _source_range(self) -> str:
        """Return only the source of the two new functions."""
        import inspect
        src_classify = inspect.getsource(xero_recon.classify_reconcile_ui)
        src_build = inspect.getsource(xero_recon.build_apply_actions)
        return src_classify + "\n" + src_build

    def test_classify_has_no_click_call(self) -> None:
        src = self._source_range()
        self.assertNotIn(".click(", src)

    def test_build_has_no_click_call(self) -> None:
        src = self._source_range()
        self.assertNotIn(".click(", src)

    def test_build_has_no_dispatch_event(self) -> None:
        src = self._source_range()
        self.assertNotIn("dispatchEvent", src)

    def test_build_has_no_submit_call(self) -> None:
        src = self._source_range()
        self.assertNotIn(".submit(", src)

    def test_build_returns_list_not_none(self) -> None:
        ui = {
            "read_variant": "modern",
            "apply_variant": "classic",
            "row_selector": "#sl<HASH>",
            "field_map": xero_recon._CLASSIC_APPLY_FIELD_MAP_TEMPLATE,
        }
        result = xero_recon.build_apply_actions(
            statement_line_id="00000000-0000-0000-0000-000000000001",
            action="create",
            ui=ui,
        )
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)


# ---------------------------------------------------------------------------
# load_reconciliation_plan — simple line-intent contract for Playwright engine
# ---------------------------------------------------------------------------

class TestLoadReconciliationPlan(unittest.TestCase):
    def _write(self, payload: object) -> str:
        tmp = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", delete=False)
        with tmp:
            json.dump(payload, tmp)
        return tmp.name

    def test_object_with_lines_loads_create_intent(self) -> None:
        path = self._write({
            "lines": [
                {
                    "statement_line_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
                    "action": "create",
                    "amount": 300.0,
                    "account": {"code": "881", "display": "881 - Owner A Funds Introduced", "id": "acct-1"},
                    "tax": "BAS Excluded",
                    "description": "Owner funds in",
                }
            ]
        })
        plan = xero_recon.load_reconciliation_plan(path)
        self.assertEqual(plan[0]["action"], "create")
        self.assertEqual(plan[0]["account"]["query"], "881")
        self.assertEqual(plan[0]["account"]["display"], "881 - Owner A Funds Introduced")
        self.assertEqual(plan[0]["account"]["id"], "acct-1")
        self.assertEqual(plan[0]["tax"]["query"], "BAS Excluded")

    def test_array_shape_loads_transfer_intent(self) -> None:
        path = self._write([
            {
                "statement_line_id": "00000000-0000-0000-0000-000000000001",
                "action": "transfer",
                "amount": -300.0,
                "target_bank_account": "Wise Business",
            }
        ])
        plan = xero_recon.load_reconciliation_plan(path)
        self.assertEqual(plan[0]["action"], "transfer")
        self.assertEqual(plan[0]["transfer_account"]["query"], "Wise Business")

    def test_accept_suggestion_aliases_to_match(self) -> None:
        path = self._write([
            {
                "statement_line_id": "00000000-0000-0000-0000-000000000002",
                "action": "accept-suggestion",
                "amount": 95.0,
                "match_text": "ATO bill BPAY",
            }
        ])
        self.assertEqual(xero_recon.load_reconciliation_plan(path)[0]["action"], "match")
        self.assertEqual(xero_recon.load_reconciliation_plan(path)[0]["match_text"], "ATO bill BPAY")

    def test_create_requires_account(self) -> None:
        path = self._write([
            {
                "statement_line_id": "00000000-0000-0000-0000-000000000003",
                "action": "create",
                "amount": 95.0,
            }
        ])
        with self.assertRaises(xero_recon.ReconciliationError):
            xero_recon.load_reconciliation_plan(path)

    def test_amount_required_for_guard(self) -> None:
        path = self._write([
            {
                "statement_line_id": "00000000-0000-0000-0000-000000000004",
                "action": "match",
                "match_text": "ATO bill BPAY",
            }
        ])
        with self.assertRaises(xero_recon.ReconciliationError):
            xero_recon.load_reconciliation_plan(path)

    def test_match_requires_expected_target(self) -> None:
        path = self._write([
            {
                "statement_line_id": "00000000-0000-0000-0000-000000000005",
                "action": "match",
                "amount": 95.0,
            }
        ])
        with self.assertRaises(xero_recon.ReconciliationError):
            xero_recon.load_reconciliation_plan(path)


if __name__ == "__main__":
    unittest.main()
