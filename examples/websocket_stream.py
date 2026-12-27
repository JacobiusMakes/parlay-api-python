"""Read a bounded sample from the ParlayAPI odds WebSocket.

The live example opens one Business-or-higher odds connection using your own
account. Set PARLAY_API_KEY privately. For a keyless exercise, first run
python examples/websocket-replay/replay.py from the repository root.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from urllib.parse import urlencode


def close_summary(code):
    """Interpret a peer close on this odds route without printing its reason."""
    hints = {
        1000: "The stream ended normally before the requested frame count.",
        1008: "Check the API key for this account.",
        1013: "Stream temporarily unavailable. Check service status before trying later.",
        4001: ("Odds streaming requires Business or higher. Check the plan for this key "
               "at https://parlay-api.com/dashboard/billing or use scheduled REST requests."),
        4002: "Connection cap reached. Close idle connections for this key.",
        4003: "The API key was missing. Check that the X-API-Key header reached the server.",
        4004: "Check the remaining account allowance and reset time.",
        4005: "Check the request filters and account status before trying again.",
    }
    if code is None:
        return "The connection ended without a server close code."
    hint = hints.get(code, "This code is unrecognized. Check the odds stream documentation.")
    return f"Odds WebSocket closed ({int(code)}). {hint}"


def frame_summary(raw):
    """Describe the received frame without printing URLs, keys or row contents."""
    try:
        frame = json.loads(raw)
    except (ValueError, TypeError):
        return "Unreadable frame."
    if not isinstance(frame, dict):
        return "Unexpected frame shape."
    kind = frame.get("type")
    if kind == "connected":
        return "Connected. No price in this acknowledgement."
    if kind in ("initial_state", "odds_update"):
        rows = frame.get("data")
        if not isinstance(rows, list):
            return "Unexpected row collection."
        if kind == "initial_state":
            complete = frame.get("snapshot_complete")
            scope = "completeness unspecified"
            if complete is True:
                scope = "declared complete"
            elif complete is False:
                scope = "declared partial"
            return f"Initial state: {len(rows)} returned rows ({scope} for this request)."
        return f"Odds update: {len(rows)} returned rows."
    if kind == "heartbeat":
        return "Heartbeat."
    return "Other stream frame."


def stream(connect, sport, event_filter, key, frame_limit):
    url = "wss://parlay-api.com/ws/odds/" + sport
    if event_filter:
        url += "?" + urlencode({"event_id": event_filter})
    print("Opening one odds connection.")
    with connect(url, additional_headers={"X-API-Key": key},
                 open_timeout=10, close_timeout=5) as socket:
        for _ in range(frame_limit):
            print(frame_summary(socket.recv(timeout=45)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sport", help="catalogue sport key, such as basketball_nba")
    parser.add_argument("--event", help="request the stream for one event ID")
    parser.add_argument("--frames", type=int, default=3, help="stop after 1–50 frames (default 3)")
    parser.add_argument("--api-key", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-z0-9_]{1,64}", args.sport):
        parser.error("use one catalogue sport key")
    if not 1 <= args.frames <= 50:
        parser.error("--frames must be between 1 and 50")
    key = args.api_key if args.api_key is not None else os.environ.get("PARLAY_API_KEY", "")
    if not key or not key.isascii() or not all(33 <= ord(c) <= 126 for c in key):
        print("Set a valid PARLAY_API_KEY privately before opening a connection.", file=sys.stderr)
        return 2
    try:
        from websockets.exceptions import ConnectionClosed, WebSocketException
        from websockets.sync.client import connect
    except ImportError:
        print("This live example requires websockets 11 or newer.", file=sys.stderr)
        return 2
    try:
        stream(connect, args.sport, args.event, key, args.frames)
    except ConnectionClosed as error:
        received = error.rcvd
        print(close_summary(received.code if received is not None else None),
              "No reconnect was attempted.", file=sys.stderr)
        return 1
    except (OSError, WebSocketException):
        print("The connection ended before the sample finished. No reconnect was attempted.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
