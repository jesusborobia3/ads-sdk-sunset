"""Fetch the official timetables, write data/sdks.json and calendar.ics.

    python -m adsunset.build            # fetch live pages
    python -m adsunset.build --offline  # use tests/fixtures (no network)

A source that fails keeps its previous entries (from data/sdks.json) and is
reported in data/status.json, so one broken page never empties the calendar.
"""
import json
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from . import ics
from .sources import GOOGLE_SDKS, IMA_SDKS, MANUAL, google_table, ima_table
from .text import flatten

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
UA = "ads-sdk-sunset/0.1 (+https://github.com/jesusborobia3/ads-sdk-sunset)"


def fetch(url):
    req = urllib.request.Request(url + "?hl=en", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def fixture_name(key):
    url = (GOOGLE_SDKS.get(key) or IMA_SDKS[key])["url"]
    return url.split("developers.google.com/")[1].replace("/deprecation", "").replace("/", "_") + ".txt"


def _track(entries, previous, today):
    """Stamp when each sunset date was first seen (feeds the RSS) and the old
    date when it changes. Matched on key + label."""
    old = {(o["key"], o["label"]): o for o in previous}
    for e in entries:
        o = old.get((e["key"], e["label"]))
        if o and o.get("sunset") == e.get("sunset") and o.get("sunset_seen"):
            e["sunset_seen"] = o["sunset_seen"]
            if o.get("previous_sunset"):
                e["previous_sunset"] = o["previous_sunset"]
        else:
            e["sunset_seen"] = today.isoformat()
            e.pop("previous_sunset", None)
            if o and o.get("sunset") and o.get("sunset") != e.get("sunset"):
                e["previous_sunset"] = o["sunset"]
    return entries


def collect(offline=False, previous=None, today=None):
    previous = previous or []
    today = today or date.today()
    entries, status = [], {}
    tables = [(k, GOOGLE_SDKS[k], google_table) for k in GOOGLE_SDKS]
    tables += [(k, IMA_SDKS[k], ima_table) for k in IMA_SDKS]
    for key, meta, parse in tables:
        try:
            if offline:
                text = (FIXTURES / fixture_name(key)).read_text()
            else:
                text = flatten(fetch(meta["url"]))
            rows = parse(key, text)
            status[key] = {"ok": True, "rows": len(rows)}
        except Exception as exc:  # keep last good data
            rows = [e for e in previous if e["key"] == key]
            status[key] = {"ok": False, "error": str(exc)[:200], "kept": len(rows)}
        entries += rows
    entries += [dict(m) for m in MANUAL]
    _track(entries, previous, today)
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
