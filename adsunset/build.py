"""Fetch the official timetables, write data/sdks.json and calendar.ics.

    python -m adsunset.build            # fetch live pages
    python -m adsunset.build --offline  # use tests/fixtures (no network)

A source that fails keeps its previous entries (from data/sdks.json) and is
reported in data/status.json, so one broken page never empties the calendar.
"""
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import ics
from .sources import GOOGLE_SDKS, MANUAL, google_table
from .text import flatten

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
UA = "ads-sdk-sunset/0.1 (+https://github.com/jesusborobia3/ads-sdk-sunset)"


def fetch(url):
    req = urllib.request.Request(url + "?hl=en", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def fixture_name(key):
    url = GOOGLE_SDKS[key]["url"]
    return url.split("developers.google.com/")[1].replace("/deprecation", "").replace("/", "_") + ".txt"


def collect(offline=False, previous=None):
    previous = previous or []
    entries, status = [], {}
    for key in GOOGLE_SDKS:
        try:
            if offline:
                text = (FIXTURES / fixture_name(key)).read_text()
            else:
                text = flatten(fetch(GOOGLE_SDKS[key]["url"]))
            rows = google_table(key, text)
            status[key] = {"ok": True, "rows": len(rows)}
        except Exception as exc:  # keep last good data
            rows = [e for e in previous if e["key"] == key]
            status[key] = {"ok": False, "error": str(exc)[:200], "kept": len(rows)}
        entries += rows
    entries += MANUAL
    status["ironsource-ads"] = {"ok": True, "rows": 1, "manual": True}
    entries.sort(key=lambda e: (e["sunset"] or "9999", e["sdk"], e["label"]))
    return entries, status


def main(argv=None):
    argv = argv or sys.argv[1:]
    offline = "--offline" in argv
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    prev_file = data / "sdks.json"
    previous = json.loads(prev_file.read_text()) if prev_file.exists() else []
    entries, status = collect(offline=offline, previous=previous)
    now = datetime.now(timezone.utc)
    prev_file.write_text(json.dumps(entries, indent=1) + "\n")
    (data / "status.json").write_text(json.dumps(
        {"checked": now.isoformat(timespec="seconds"), "sources": status}, indent=1) + "\n")
    (ROOT / "calendar.ics").write_text(ics.render(entries, stamp=now.strftime("%Y%m%dT%H%M%SZ")),
                                       newline="")
    bad = [k for k, s in status.items() if not s["ok"]]
    print(f"{len(entries)} entries, {len(status)} sources, failed: {bad or 'none'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
