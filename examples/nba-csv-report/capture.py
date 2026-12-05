"""Record one public NBA moneyline preview into a new local folder."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import http.client
import io
import json
from pathlib import Path
import shutil
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

import odds_workspace as workspace
from report import render

MAX_BYTES = 10_000_000


def record(parent):
    args = workspace.parse_args(["--sport", "basketball_nba"])
    url = workspace.request_url(args)
    request = Request(url, headers={"Accept": "application/json", "User-Agent": workspace.USER_AGENT})
    with build_opener(workspace.NoRedirect()).open(request, timeout=30) as response:
        if response.status != 200:
            raise ValueError("Expected an HTTP 200 response.")
        body = response.read(MAX_BYTES + 1)
        received_ns = time.time_ns()
        if len(body) > MAX_BYTES:
            raise ValueError("The response exceeds 10 MB.")
        length = response.headers.get("Content-Length")
        if length is not None and int(length) != len(body):
            raise ValueError("The response length disagrees with Content-Length.")

    payload = json.loads(body)
    rows, issues = workspace.validate_response(payload, args)
    if (payload.get("sport_key") != args.sport or type(payload.get("events_returned")) is not int
            or payload["events_returned"] != len(payload["events"])):
        raise ValueError("The preview did not confirm the sport and returned event count.")

    # A millisecond-resolution replay must never place receipt before the body was read.
    seconds, ms = divmod((received_ns + 999_999) // 1_000_000, 1000)
    instant = datetime.fromtimestamp(seconds, timezone.utc).replace(microsecond=ms * 1000)
    received = instant.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    csv_text = workspace.to_csv(rows)
    csv_bytes = csv_text.encode("utf-8")
    receipt = {
        "format": "parlay-nba-preview-receipt-v1", "url": url, "received_utc": received,
        "events_returned": len(payload["events"]), "exported_rows": len(rows),
        "validation_issues": dict(Counter(issue["code"] for issue in issues)),
        "csv_sha256": sha256(csv_bytes).hexdigest(),
    }
    page = render(io.StringIO(csv_text), received_utc=received)
    folder = Path(tempfile.mkdtemp(prefix="nba-preview-", dir=parent))
    try:
        (folder / "odds.csv").write_bytes(csv_bytes)
        (folder / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        (folder / "report.html").write_text(page, encoding="utf-8")
    except OSError:
        shutil.rmtree(folder)
        raise
    return folder, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path.cwd(), help="Existing parent directory.")
    args = parser.parse_args()
    if not args.output_dir.is_dir():
        parser.error("Choose an existing output directory.")
    try:
        folder, receipt = record(args.output_dir)
    except HTTPError as exc:
        exc.close()
        parser.exit(1, f"HTTP {exc.code}. No snapshot saved.\n")
    except (OSError, ValueError, URLError, http.client.HTTPException) as exc:
        parser.exit(1, f"Could not record this request: {exc}\n")
    print(f"{receipt['events_returned']} events, {receipt['exported_rows']} exported rows, "
          f"{sum(receipt['validation_issues'].values())} validation issues.")
    print(f"Local receipt (UTC): {receipt['received_utc']}")
    print(f"Open {folder / 'report.html'}")


if __name__ == "__main__":
    main()
