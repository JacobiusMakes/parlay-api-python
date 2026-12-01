#!/usr/bin/env python3
"""Offline, allowlisted ParlayAPI support metadata. No HTTP or environment reads."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import re
import sys

MAX_INPUT_BYTES = 65536
ROUTES = frozenset({
    "/v1/sports", "/v1/bookmakers", "/v1/status", "/v1/try/{sport_key}/odds",
    "/v1/sports/{sport_key}/events", "/v1/sports/{sport_key}/odds",
    "/v1/sports/{sport_key}/props", "/v1/sports/{sport_key}/scores",
    "/v1/sports/{sport_key}/props/coverage", "/v1/sports/{sport_key}/odds/coverage",
    "/v1/historical/sports/{sport_key}/odds", "<unmatched>",
})
METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE", "CONNECT", "OTHER"})
STATUS_CODES = {
    400: "BAD_REQUEST", 401: "UNAUTHORIZED", 402: "PAYMENT_REQUIRED",
    403: "FORBIDDEN", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT", 410: "GONE", 413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE", 422: "VALIDATION_ERROR",
    429: "TOO_MANY_REQUESTS", 451: "UNAVAILABLE_FOR_LEGAL_REASONS",
    500: "INTERNAL_SERVER_ERROR", 502: "BAD_GATEWAY",
    503: "SERVICE_UNAVAILABLE", 504: "GATEWAY_TIMEOUT",
}
ERROR_CODES = frozenset(STATUS_CODES.values()) | frozenset({
    "QUERY_PARAMETER_TYPO", "MISSING_KEY", "MISSING_API_KEY", "INVALID_KEY",
    "KEY_ROTATED", "KEY_EXPIRED", "KEY_REVOKED", "OUT_OF_USAGE_CREDITS",
    "CREDIT_LIMIT_REACHED", "EXCEEDED_FREQ_LIMIT", "UNKNOWN_BOOKMAKER",
    "INVALID_SPORT", "INVALID_MARKET", "INVALID_REGION", "DB_POOL_SATURATED",
    "TEMPORARILY_UNAVAILABLE", "odds_board_temporarily_unavailable",
})
PARAMETERS = frozenset({"markets", "bookmakers", "regions", "oddsFormat", "dateFormat", "eventIds"})
CREDIT_HEADERS = frozenset({"x-requests-used", "x-requests-remaining", "x-requests-last"})
FORBIDDEN_HEADERS = frozenset({
    "authorization", "proxy-authorization", "x-api-key", "apikey", "api-key",
    "api_key", "cookie", "set-cookie",
})
SAFE_HEADERS = CREDIT_HEADERS | {"date", "retry-after", "x-request-id"}
SAFE_DIAGNOSTIC_FIELDS = frozenset({
    "schema", "status", "route", "method", "error_code", "result_count", "empty",
    "suggested_parameters", "unknown_query_count", "query_truncated",
})


class SafeInputError(ValueError):
    """Messages are fixed codes, never copies of submitted values or paths."""


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise SafeInputError("invalid_integer_metadata")
    return value


def header_integer(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,13}", value):
        raise SafeInputError("invalid_numeric_header")
    return integer(int(value), 0, 10**12)


def header_date(value):
    if not isinstance(value, str) or len(value) > 80 or "\r" in value or "\n" in value:
        raise SafeInputError("invalid_date_header")
    try:
        stamp = parsedate_to_datetime(value)
        if stamp.utcoffset() is None:
            raise ValueError
        return stamp.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError) as exc:
        raise SafeInputError("invalid_date_header") from exc


def enum_or_unknown(value, allowed):
    return value if isinstance(value, str) and value in allowed else "unknown"


# Public sample sport keys and common odds filters. A report can omit any scope field.
SCOPE_VALUES = {
    "sport": {"basketball_nba", "baseball_mlb", "icehockey_nhl", "americanfootball_nfl", "soccer_epl", "mma_mixed_martial_arts"},
    "market": {"h2h", "spreads", "totals"},
    "region": {"us", "us2", "uk", "eu", "fr", "au", "ca", "mx", "latam", "br", "asia"},
}


def checked_observation(observation):
    allowed = set(SCOPE_VALUES) | {"received_at"}
    if not isinstance(observation, dict) or set(observation) - allowed:
        raise SafeInputError("unsupported_observation_field")
    result = {}
    for name, values in SCOPE_VALUES.items():
        if name in observation:
            value = observation[name]
            if not isinstance(value, str) or value not in values:
                raise SafeInputError("unsupported_observation_value")
            result[name] = value
    if "received_at" in observation:
        value = observation["received_at"]
        # Require an actual local receipt time, including its UTC offset.
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value
        ):
            raise SafeInputError("invalid_receipt_time")
        try:
            iso_value = re.sub(r"[.]([0-9]{1,6})", lambda match: "." + match[1].ljust(6, "0"), value)
            stamp = datetime.fromisoformat(iso_value.replace("Z", "+00:00"))
            result["received_at_utc"] = stamp.astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError) as exc:
            raise SafeInputError("invalid_receipt_time") from exc
    return result


def build_bundle(metadata, *, include_request_id=False):
    if not isinstance(metadata, dict) or set(metadata) - {"http_status", "response_headers", "diagnostics", "observation"}:
        raise SafeInputError("unsupported_input_shape")
    status = integer(metadata.get("http_status"), 100, 599)
    raw_headers = metadata.get("response_headers", {})
    diag = metadata.get("diagnostics", {})
    if not isinstance(raw_headers, dict) or len(raw_headers) > 64 or not isinstance(diag, dict) or len(diag) > 64:
        raise SafeInputError("invalid_metadata_mapping")
    headers = {}
    for key, value in raw_headers.items():
        if not isinstance(key, str) or key != key.strip() or len(key) > 80:
            raise SafeInputError("invalid_header_name")
        name = key.lower()
        if name in headers:
            raise SafeInputError("duplicate_header_name")
        if name in FORBIDDEN_HEADERS:
            raise SafeInputError("remove_credential_or_cookie_header_before_use")
        headers[name] = value
    if "status" in diag and integer(diag["status"], 100, 599) != status:
        raise SafeInputError("conflicting_http_status")
    if "schema" in diag and integer(diag["schema"], 1, 1) != 1:
        raise SafeInputError("unsupported_diagnostic_schema")
    code = enum_or_unknown(diag.get("error_code"), ERROR_CODES)
    supplied_code = code != "unknown"
    if code == "unknown":
        code = STATUS_CODES.get(status, "HTTP_ERROR" if status >= 400 else "none")
    category = ("informational" if status < 200 else "success" if status < 300 else "redirect") if status < 400 else {
        401: "authentication", 403: "authorization", 404: "routing",
        405: "routing", 422: "validation", 429: "rate_limit",
    }.get(status, "server_error" if status >= 500 else "request_error")
    if code == "QUERY_PARAMETER_TYPO":
        category = "validation"
    elif code in {"OUT_OF_USAGE_CREDITS", "CREDIT_LIMIT_REACHED"}:
        category = "quota"
    result = {
        "kit_schema": 1,
        "http_status": status,
        "http_2xx": 200 <= status < 300,
        "diagnostic_category": category,
        "error_code": code,
        "error_code_source": "supplied" if supplied_code else "status_default",
        "route_template": enum_or_unknown(diag.get("route"), ROUTES),
        "method": enum_or_unknown(diag.get("method"), METHODS),
        "response_metadata": {},
        "request_id_present": "x-request-id" in headers,
        "request_id_included": False,
        "omitted_header_count": sum(k not in SAFE_HEADERS for k in headers),
        "omitted_diagnostic_field_count": sum(k not in SAFE_DIAGNOSTIC_FIELDS for k in diag),
        "runtime": {"python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
                    "platform_family": sys.platform if sys.platform in {"linux", "darwin", "win32"} else "other"},
        "bundle_generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "For a useful result, verify the selected event, market, outcome and source time.",
            "result_count describes the reported top-level list length. Verify price availability separately.",
            "HTTP Date and report creation time measure separate steps from a sportsbook update.",
            "Missing metadata means unknown. Source update times and response bodies stay outside the report.",
            "The person preparing this report supplied its observations.",
        ],
    }
    if "observation" in metadata:
        result["observation"] = checked_observation(metadata["observation"])
    for name in CREDIT_HEADERS & headers.keys():
        result["response_metadata"][name] = header_integer(headers[name])
    if "date" in headers:
        result["response_metadata"]["http_date_utc"] = header_date(headers["date"])
    if "retry-after" in headers:
        value = headers["retry-after"]
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,13}", value):
            result["response_metadata"]["retry_after_seconds"] = header_integer(value)
        else:
            result["response_metadata"]["retry_after_http_date_utc"] = header_date(value)
    if include_request_id and "x-request-id" in headers:
        rid = headers["x-request-id"]
        if not isinstance(rid, str) or not re.fullmatch(r"(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32})", rid):
            raise SafeInputError("request_id_not_in_narrow_supported_format")
        result["request_id"] = rid.lower()
        result["request_id_included"] = True
    if "result_count" in diag:
        count = integer(diag["result_count"], 0, 2**31 - 1)
        if "empty" in diag and (type(diag["empty"]) is not bool or diag["empty"] != (count == 0)):
            raise SafeInputError("conflicting_empty_result_metadata")
        result.update(result_count=count, empty=count == 0)
    elif "empty" in diag:
        raise SafeInputError("empty_without_result_count")
    if "unknown_query_count" in diag:
        result["unknown_query_count"] = integer(diag["unknown_query_count"], 0, 64)
    if "query_truncated" in diag:
        if type(diag["query_truncated"]) is not bool:
            raise SafeInputError("invalid_query_truncation_flag")
        result["query_truncated"] = diag["query_truncated"]
    suggestions = diag.get("suggested_parameters", [])
    if not isinstance(suggestions, list) or len(suggestions) > 64:
        raise SafeInputError("invalid_parameter_suggestions")
    result["suggested_parameters"] = sorted({s for s in suggestions if isinstance(s, str) and s in PARAMETERS})
    return result


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SafeInputError("duplicate_json_key")
        result[key] = value
    return result


def parse_metadata(raw):
    if len(raw) > MAX_INPUT_BYTES:
        raise SafeInputError("input_exceeds_64k_limit")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=reject_nonfinite)
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, SafeInputError):
            raise
        raise SafeInputError("invalid_json_metadata") from exc
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if depth > 8:
            raise SafeInputError("input_nesting_exceeds_limit")
        if isinstance(item, (dict, list)):
            children = item.values() if isinstance(item, dict) else item
            pending.extend((child, depth + 1) for child in children)
    return value


def reject_nonfinite(_):
    raise SafeInputError("nonfinite_json_number")


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid command line; use --help. No submitted arguments were echoed.\n")


def main(argv=None):
    parser = SafeParser(description=__doc__)
    parser.add_argument("--input", help="Curated metadata JSON file; default is stdin.")
    parser.add_argument("--output", help="Create a new mode0600 file; default is stdout. Never overwrites.")
    parser.add_argument("--include-request-id", action="store_true", help="Opt in to a reviewed 16/32-character hex response request ID. Share privately with Support.")
    args = parser.parse_args(argv)
    try:
        if args.input:
            with Path(args.input).open("rb") as stream:
                raw = stream.read(MAX_INPUT_BYTES + 1)
        else:
            raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        bundle = build_bundle(parse_metadata(raw), include_request_id=args.include_request_id)
        encoded = json.dumps(bundle, indent=2, sort_keys=True) + "\n"
        if args.output:
            fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(encoded)
        else:
            sys.stdout.write(encoded)
    except SafeInputError as exc:
        sys.stderr.write(f"Rejected metadata: {exc}. No bundle created.\n")
        return 2
    except OSError:
        sys.stderr.write("Input/output failed. Output is never overwritten; inspect any partial new file before reuse.\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
