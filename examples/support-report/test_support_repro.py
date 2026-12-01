"""Offline privacy and semantic boundaries; all inputs are synthetic."""
from copy import deepcopy
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from support_repro import MAX_INPUT_BYTES, SafeInputError, build_bundle, parse_metadata

ROOT = Path(__file__).resolve().parent
SENTINEL = "SYNTHETIC_PRIVATE_VALUE_DO_NOT_COPY"


class SupportReproductionTests(unittest.TestCase):
    def setUp(self):
        self.example = json.loads((ROOT / "synthetic-example.json").read_text())

    def cli(self, *args, raw=None):
        return subprocess.run([sys.executable, "-B", str(ROOT / "support_repro.py"), *args],
                              input=raw, capture_output=True, text=True, timeout=5, cwd=ROOT)

    def test_opt_in_scope_and_distinct_receipt_clock(self):
        bundle = build_bundle(self.example)
        observation = bundle["observation"]
        self.assertEqual(observation["received_at_utc"], "2026-09-28T12:00:02+00:00")
        self.assertEqual(observation["market"], "h2h")
        self.assertEqual(observation["sport"], "basketball_nba")
        self.assertEqual(bundle["response_metadata"]["http_date_utc"], "2026-09-28T12:00:00+00:00")
        self.assertNotIn("observation", build_bundle({"http_status": 200}))

    def test_observation_rejects_caller_text_and_missing_or_invalid_timezone(self):
        for field, value in [("sport", SENTINEL), ("url", SENTINEL), ("market", ["h2h"]),
                             ("received_at", "2026-12-01T11:00:00"),
                             ("received_at", "2026-02-30T11:00:00Z"),
                             ("received_at", "2026-12-01T11:00:00+01:91")]:
            with self.subTest(field=field, value=value):
                process = self.cli(raw=json.dumps({"http_status": 200, "observation": {field: value}}))
                self.assertEqual(process.returncode, 2)
                self.assertEqual(process.stdout, "")
                self.assertNotIn(value if isinstance(value, str) else SENTINEL, process.stderr)

    def test_unknown_reported_error_is_distinct_from_known_service_code(self):
        known = build_bundle(self.example)
        self.assertEqual(known["error_code_source"], "supplied")
        unknown = build_bundle({"http_status": 403, "diagnostics": {"error_code": SENTINEL}})
        self.assertEqual(unknown["error_code_source"], "status_default")
        self.assertEqual(unknown["error_code"], "FORBIDDEN")
        self.assertNotIn(SENTINEL, json.dumps(unknown))

    def test_real_typo_semantics_without_request_values(self):
        result = build_bundle(self.example)
        self.assertEqual(result["diagnostic_category"], "validation")
        self.assertEqual(result["error_code"], "QUERY_PARAMETER_TYPO")
        self.assertEqual(result["suggested_parameters"], ["markets"])
        self.assertEqual(result["route_template"], "/v1/sports/{sport_key}/odds")
        self.assertEqual(result["response_metadata"]["x-requests-last"], 0)
        self.assertNotIn("result_count", result)
        self.assertNotIn("empty", result)

    def test_missing_is_not_zero_and_status_is_required(self):
        result = build_bundle({"http_status": 200})
        self.assertEqual(result["response_metadata"], {})
        self.assertNotIn("result_count", result)
        self.assertEqual(result["route_template"], "unknown")
        for value in [None, True, "200", 99, 600]:
            with self.subTest(value=value), self.assertRaises(SafeInputError):
                build_bundle({"http_status": value})

    def test_credentials_and_cookies_fail_without_echo(self):
        for header in ["Authorization", "PROXY-AUTHORIZATION", "X-API-Key", "api_key",
                       "apiKey", "Cookie", "Set-Cookie"]:
            value = deepcopy(self.example)
            value["response_headers"][header] = SENTINEL
            with self.subTest(header=header), self.assertRaisesRegex(SafeInputError, "^remove_credential_or_cookie_header_before_use$"):
                build_bundle(value)
            process = self.cli(raw=json.dumps(value))
            self.assertEqual(process.returncode, 2)
            self.assertEqual(process.stdout, "")
            self.assertNotIn(SENTINEL, process.stderr)
            self.assertNotIn(header, process.stderr)

    def test_unknown_fields_customer_ids_and_response_data_are_omitted(self):
        self.example["response_headers"]["X-Private-" + SENTINEL] = SENTINEL
        self.example["diagnostics"].update({
            "user_id": 998877665544332211,
            "email": SENTINEL,
            "api_key": SENTINEL,
            "query_values": {"eventIds": SENTINEL},
            "filters": {"bookmakers": SENTINEL},
            "sport_key": SENTINEL,
            "odds": [{"customer": SENTINEL, "price": 123456.789}],
            "free_form_error": SENTINEL,
        })
        result = build_bundle(self.example)
        encoded = json.dumps(result)
        for private in [SENTINEL, "998877665544332211", "123456.789"]:
            self.assertNotIn(private, encoded)
        self.assertEqual(result["omitted_header_count"], 1)
        self.assertEqual(result["omitted_diagnostic_field_count"], 8)

    def test_raw_urls_messages_and_method_values_cannot_escape(self):
        diag = self.example["diagnostics"]
        diag.update(route="https://example.invalid/?api_key=" + SENTINEL,
                    method=SENTINEL, error_code=SENTINEL,
                    suggested_parameters=[SENTINEL, {"markets": SENTINEL}, "markets"])
        result = build_bundle(self.example)
        self.assertNotIn(SENTINEL, json.dumps(result))
        self.assertEqual(result["route_template"], "unknown")
        self.assertEqual(result["method"], "unknown")
        self.assertEqual(result["error_code"], "BAD_REQUEST")
        self.assertEqual(result["suggested_parameters"], ["markets"])

    def test_raw_capture_envelopes_are_not_supported(self):
        for field in ["body", "request_url", "curl", "account", "response", "log"]:
            value = {**self.example, field: SENTINEL}
            with self.subTest(field=field), self.assertRaisesRegex(SafeInputError, "^unsupported_input_shape$"):
                build_bundle(value)

    def test_request_id_omitted_by_default_and_opt_in_is_narrow(self):
        result = build_bundle(self.example)
        self.assertTrue(result["request_id_present"])
        self.assertFalse(result["request_id_included"])
        self.assertNotIn("0123456789abcdef", json.dumps(result))
        result = build_bundle(self.example, include_request_id=True)
        self.assertEqual(result["request_id"], "0123456789abcdef")
        for value in [SENTINEL, "caller@example.invalid", "a" * 16 + "\n", "pak_live_" + SENTINEL]:
            self.example["response_headers"]["X-Request-ID"] = value
            self.assertNotIn(value, json.dumps(build_bundle(self.example)))
            with self.subTest(value=value), self.assertRaises(SafeInputError):
                build_bundle(self.example, include_request_id=True)

    def test_generated_trace_id_format_is_supported_only_on_opt_in(self):
        self.example["response_headers"]["X-Request-ID"] = "AB" * 16
        result = build_bundle(self.example, include_request_id=True)
        self.assertEqual(result["request_id"], "ab" * 16)

    def test_quota_is_distinct_from_rate_limit(self):
        quota = build_bundle({"http_status": 403, "diagnostics": {"error_code": "OUT_OF_USAGE_CREDITS"}})
        rate = build_bundle({"http_status": 429, "response_headers": {"Retry-After": "60"}})
        self.assertEqual(quota["diagnostic_category"], "quota")
        self.assertEqual(rate["diagnostic_category"], "rate_limit")
        self.assertEqual(rate["response_metadata"]["retry_after_seconds"], 60)

    def test_http_success_redirect_and_list_count_are_separate(self):
        result = build_bundle({"http_status": 200, "diagnostics": {"result_count": 0, "empty": True}})
        self.assertTrue(result["http_2xx"])
        self.assertTrue(result["empty"])
        result = build_bundle({"http_status": 302})
        self.assertEqual(result["diagnostic_category"], "redirect")
        self.assertFalse(result["http_2xx"])
        self.assertTrue(any("useful" in line for line in result["limitations"]))
        result = build_bundle({"http_status": 103})
        self.assertEqual(result["diagnostic_category"], "informational")
        self.assertFalse(result["http_2xx"])

    def test_conflicting_status_and_count_are_rejected(self):
        cases = [{"http_status": 200, "diagnostics": {"status": 500}},
                 {"http_status": 200, "diagnostics": {"result_count": 0, "empty": False}},
                 {"http_status": 200, "diagnostics": {"empty": True}},
                 {"http_status": 200, "diagnostics": {"schema": 2}}]
        for value in cases:
            with self.subTest(value=value), self.assertRaises(SafeInputError):
                build_bundle(value)
        for value in [True, -1, 0.1, "0", 2**31]:
            with self.subTest(value=value), self.assertRaises(SafeInputError):
                build_bundle({"http_status": 200, "diagnostics": {"result_count": value}})

    def test_malformed_allowlisted_header_values_cannot_leak(self):
        for field in ["x-requests-used", "x-requests-remaining", "x-requests-last", "Date", "Retry-After"]:
            for value in [SENTINEL, [SENTINEL], -1, True, "0\n" + SENTINEL]:
                with self.subTest(field=field, value=value), self.assertRaises(SafeInputError):
                    build_bundle({"http_status": 200, "response_headers": {field: value}})

    def test_http_dates_are_normalized_not_source_freshness(self):
        result = build_bundle({"http_status": 429, "response_headers": {
            "Date": "Mon, 28 Sep 2026 12:00:00 GMT",
            "Retry-After": "Mon, 28 Sep 2026 12:05:00 GMT"}})
        self.assertEqual(result["response_metadata"]["http_date_utc"], "2026-09-28T12:00:00+00:00")
        self.assertEqual(result["response_metadata"]["retry_after_http_date_utc"], "2026-09-28T12:05:00+00:00")
        self.assertNotIn("source_timestamp", result)

    def test_duplicate_and_nonfinite_json_and_case_collisions_fail(self):
        for raw in [b'{"http_status":200,"http_status":400}', b'{"http_status":NaN}',
                    b'{"http_status":Infinity}', b'\xff', b'{bad']:
            with self.subTest(raw=raw), self.assertRaises(SafeInputError):
                parse_metadata(raw)
        with self.assertRaises(SafeInputError):
            build_bundle({"http_status": 200, "response_headers": {"Date": "x", "date": "y"}})

    def test_input_limit_and_nested_input_error_are_bounded(self):
        with self.assertRaisesRegex(SafeInputError, "input_exceeds"):
            parse_metadata(b" " * (MAX_INPUT_BYTES + 1))
        with self.assertRaises(SafeInputError):
            parse_metadata(b"[" * 2000 + b"]" * 2000)

    def test_cli_creates_private_file_and_never_overwrites(self):
        with TemporaryDirectory(dir=ROOT) as directory:
            output = Path(directory) / "bundle.json"
            result = self.cli("--input", str(ROOT / "synthetic-example.json"), "--output", str(output))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
            before = output.read_bytes()
            result = self.cli("--input", str(ROOT / "synthetic-example.json"), "--output", str(output))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(output.read_bytes(), before)

    def test_rejected_input_creates_no_output_and_echoes_no_secret(self):
        with TemporaryDirectory(dir=ROOT) as directory:
            output = Path(directory) / "bundle.json"
            result = self.cli("--output", str(output), raw='{"http_status": "' + SENTINEL + '"}')
            self.assertEqual(result.returncode, 2)
            self.assertFalse(output.exists())
            self.assertNotIn(SENTINEL, result.stdout + result.stderr)
        result = self.cli("--unexpected", SENTINEL)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(SENTINEL, result.stdout + result.stderr)

    def test_input_not_mutated_and_runtime_contains_no_machine_identity(self):
        before = deepcopy(self.example)
        result = build_bundle(self.example)
        self.assertEqual(self.example, before)
        self.assertEqual(set(result["runtime"]), {"python", "platform_family"})


if __name__ == "__main__":
    unittest.main()
