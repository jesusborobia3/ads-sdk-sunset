"""Build the static site in site/ from data/sdks.json and data/status.json.

site/index.html      next sunset per SDK, every version range, filter by SDK
site/calendar.ics    every SDK
site/ics/<key>.ics   one feed per SDK
site/feed.xml        RSS: one item each time a sunset date appears or changes
site/data/           sdks.json and status.json, as published

    python -m adsunset.site [root]
"""
import json
import shutil
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

from . import ics

BASE = "https://jesusborobia3.github.io/ads-sdk-sunset/"
REPO = "https://github.com/jesusborobia3/ads-sdk-sunset"


ORDER = ["ironsource-ads", "android", "android-next-gen", "ios", "unity", "flutter", "cpp", "ima-android", "ima-ios"]


def sdks(entries):
    """(key, name) pairs: known SDKs in ORDER, any new ones after, by name."""
    seen = {}
    for e in entries:
        seen.setdefault(e["key"], e["sdk"])
    rank = lambda k: (ORDER.index(k) if k in ORDER else len(ORDER), seen[k])
    return [(k, seen[k]) for k in sorted(seen, key=rank)]


def when(e, kind):
    d = e.get(kind)
    if not d:
        return "not announced"
    if e.get(f"{kind}_precision") == "quarter":
        return f"Q{(int(d[5:7]) - 1) // 3 + 1} {d[:4]}"
    return d


def state(e, today):
    """Status on a given day, from the dates (the page's own label can lag)."""
    t = today.isoformat()
    if e.get("sunset") and e["sunset"] <= t:
        return "sunset"
    if e.get("deprecated") and e["deprecated"] <= t:
        return "deprecated"
    return "supported"


def next_sunset(entries, key, today):
    t = today.isoformat()
    up = [e for e in entries if e["key"] == key and e.get("sunset") and e["sunset"] > t]
    return min(up, key=lambda e: e["sunset"]) if up else None


def _left(e, today):
    if not e.get("sunset"):
        return ""
    days = (date.fromisoformat(e["sunset"]) - today).days
    if days <= 0:
        return "sunset"
    return f"{days} days" + (" or more" if e.get("sunset_precision") == "quarter" else "")


def _row(e, today):
    st = state(e, today)
    note = escape(e.get("note") or "")
    return (f'<tr data-sdk="{escape(e["key"])}" data-sunset="{escape(e.get("sunset") or "")}" class="{st}">'
            f'<td>{escape(e["sdk"])}</td><td><code>{escape(e["label"])}</code></td>'
            f'<td><span class="st {st}">{st}</span></td>'
            f'<td>{escape(when(e, "deprecated"))}</td><td>{escape(when(e, "sunset"))}</td>'
            f'<td class="left">{_left(e, today)}</td>'
            f'<td class="note">{note} <a href="{escape(e["source"])}">source</a></td></tr>')


def _cards(entries, today):
    out = []
    for key, name in sdks(entries):
        n = next_sunset(entries, key, today)
        if n:
            verb = "loses guaranteed ad serving on" if n.get("soft") else "stops on"
            body = (f'<code>{escape(n["label"])}</code> {verb} <strong>{escape(when(n, "sunset"))}</strong>'
                    f' <span class="muted">({_left(n, today)})</span>')
        elif any(e["key"] == key and e.get("sunset") for e in entries):
            body = "Every listed version is past its sunset date."
        else:
            body = "No sunset announced."
        out.append(f'<div class="card" data-sdk="{escape(key)}"><h3>{escape(name)}</h3><p>{body}</p>'
                   f'<p class="muted"><a href="ics/{escape(key)}.ics">ics/{escape(key)}.ics</a></p></div>')
    return "\n".join(out)


CSS = """
body{font:16px/1.5 system-ui,sans-serif;max-width:70rem;margin:2rem auto;padding:0 1rem;color:#222}
h1{margin-bottom:.2rem}table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{text-align:left;padding:.35rem .5rem;border-bottom:1px solid #ddd;vertical-align:top}
th{background:#f4f4f4}.muted{color:#777;font-size:.85rem}.note{font-size:.85rem}.left{white-space:nowrap}
.st{font-size:.75rem;padding:0 .35rem;border-radius:3px}.st.sunset{background:#fde2e1;color:#8a1c14}
.st.deprecated{background:#fff3cd}.st.supported{background:#e3f4e1}
tr.soon td.left{color:#b00020;font-weight:600}.hide{display:none}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));gap:.8rem}
.card{border:1px solid #ddd;border-radius:6px;padding:.2rem .8rem}.card h3{font-size:1rem;margin:.5rem 0 .2rem}
fieldset{border:1px solid #ddd}label{margin-right:1rem;white-space:nowrap}.bad{color:#b00020}
.feeds a{margin-right:.8rem}pre{background:#f6f6f6;padding:.6rem;overflow-x:auto}
"""

JS = """
const boxes=[...document.querySelectorAll('input[name=sdk]')];
const past=document.getElementById('past');
const today=new Date().toISOString().slice(0,10);
function apply(){
  const on=new Set(boxes.filter(b=>b.checked).map(b=>b.value));
  document.querySelectorAll('tr[data-sdk]').forEach(tr=>{
    const s=tr.dataset.sunset, gone=s&&s<=today;
    tr.classList.toggle('hide',!on.has(tr.dataset.sdk)||(gone&&!past.checked));
    if(s){const d=Math.round((Date.parse(s)-Date.parse(today))/864e5);
      tr.classList.toggle('soon',d>0&&d<=180);}
  });
  history.replaceState(null,'',on.size===boxes.length?location.pathname:'#'+[...on].join(','));
}
const h=location.hash.slice(1);
if(h){const want=new Set(h.split(','));boxes.forEach(b=>b.checked=want.has(b.value));}
boxes.concat([past]).forEach(b=>b.addEventListener('change',apply));
apply();
"""


def render_index(entries, status, today):
    keys = sdks(entries)
    rows = sorted(entries, key=lambda e: (e.get("sunset") or "9999", e["sdk"], e["label"]))
    boxes = "".join(f'<label><input type="checkbox" name="sdk" value="{escape(k)}" checked> {escape(n)}</label>'
                    for k, n in keys)
    srcs = status.get("sources", {})
    bad = [k for k, v in srcs.items() if not v.get("ok")]
    checked = escape(str(status.get("checked", ""))[:10])
    health = (f'<p class="bad">Last run could not read: {escape(", ".join(bad))}. '
              f'Those rows are from the previous successful read.</p>' if bad else
              f'<p class="muted">All {len(srcs)} sources read correctly on {checked}.</p>')
    body = "\n".join(_row(e, today) for e in rows)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mobile ads SDK sunset calendar</title>
<meta name="description" content="When each version of the Google Mobile Ads SDK (Android, iOS, Unity, Flutter, C++) and ironSource Ads stops serving ads. ICS, RSS, JSON and a GitHub Action.">
<link rel="alternate" type="application/rss+xml" title="Ads SDK sunset dates" href="feed.xml">
<style>{CSS}</style></head><body>
<h1>Mobile ads SDK sunset calendar</h1>
<p>When an ads SDK version reaches its sunset date, the app keeps running but ad requests can come back empty.
There is no crash and no error in your logs, only less revenue. These are the official dates for every version, read every week.</p>
<p class="feeds"><strong>Subscribe:</strong>
<a href="calendar.ics">calendar.ics (all)</a> <a href="feed.xml">RSS</a>
<a href="data/sdks.json">sdks.json</a> <a href="{REPO}">GitHub</a></p>
{health}
<h2>Next sunset per SDK</h2>
<div class="cards">
{_cards(entries, today)}
</div>
<h2>All versions</h2>
<fieldset><legend>SDKs</legend>{boxes}
<label><input type="checkbox" id="past"> show versions already sunset</label></fieldset>
<p class="muted">Red: sunset in 180 days or less. A quarter (Q2 2027) means Google has not given the day yet;
the calendar puts a tentative event on the first day of that quarter so you hear about it early.</p>
<table><thead><tr><th>SDK</th><th>Versions</th><th>Status</th><th>Deprecated</th><th>Sunset</th>
<th>Left</th><th>Notes</th></tr></thead><tbody>
{body}
</tbody></table>
<h2>Check your app in CI</h2>
<p>The <code>ads-sunset-check</code> action reads Gradle, version catalogs, CocoaPods, SwiftPM, pubspec and Unity
(<code>manifest.json</code> and the External Dependency Manager XML) and annotates the line of any ads SDK that is sunset or close to it.</p>
<pre>- uses: actions/checkout@v4
- uses: jesusborobia3/ads-sdk-sunset@main
  with:
    warn-days: "180"
    fail-days: "0"</pre>
<h2>Subscribe to one SDK</h2>
<p>In Google Calendar: Other calendars → From URL, and paste the full link (for example <code>{BASE}ics/unity.ics</code>).
Outlook: Add calendar → Subscribe from web. Apple Calendar: File → New Calendar Subscription.</p>
<h2>Method</h2>
<ul>
<li>A GitHub Actions job reads each official deprecation page every Monday and parses its table. The parsers are tested on saved copies.</li>
<li>If a page fails to load or changes layout, its rows keep last week's dates and the note above says so.</li>
<li>The Unity and Flutter plugins count as sunset when their native SDK is, which is how Google words it.</li>
<li>The IMA SDK (video ads) lists one deprecation date per release. After it, Google no longer guarantees ad serving,
so it goes in the Sunset column; the check action warns on it but does not fail. The DAI pages carry the same table.</li>
<li>ironSource Ads is kept by hand from Unity's announcement, including the mediation adapters of AdMob and AppLovin MAX.</li>
<li>The official page always wins. Every row links to it.</li>
</ul>
<p class="muted">Not affiliated with Google or Unity. Code MIT, data CC0. Missing an ads SDK?
<a href="{REPO}/issues">Open an issue</a>. Built {escape(today.isoformat())}.</p>
<script>{JS}</script>
<script data-goatcounter="https://jesusbs14.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body></html>
"""


def render_rss(entries, limit=100):
    # Only dates that were news when first read: skip sunsets already past then.
    items = [e for e in entries if e.get("sunset") and e.get("sunset_seen")
             and e["sunset"] >= e["sunset_seen"]]
    items.sort(key=lambda e: e["sunset"])
    items.sort(key=lambda e: e["sunset_seen"], reverse=True)
    out = []
    for e in items[:limit]:
        seen = datetime.fromisoformat(e["sunset_seen"]).replace(tzinfo=timezone.utc)
        prev = f" (was {e['previous_sunset']})" if e.get("previous_sunset") else ""
        title = f"{e['sdk']} {e['label']}: sunset {when(e, 'sunset')}{prev}"
        desc = f"{e['sdk']} {e['label']} stops serving ads on {when(e, 'sunset')}{prev}. {e.get('note') or ''}".strip()
        guid = f"{ics.uid(e, 'sunset')}/{e['sunset']}"
        out.append(f"<item><title>{escape(title)}</title><link>{escape(e['source'])}</link>"
                   f"<guid isPermaLink=\"false\">{escape(guid)}</guid>"
                   f"<pubDate>{format_datetime(seen)}</pubDate><description>{escape(desc)}</description></item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
            f"<title>Mobile ads SDK sunset dates</title><link>{BASE}</link>"
            "<description>A new item each time an ads SDK version gets a sunset date or its date changes.</description>"
            + "".join(out) + "</channel></rss>\n")


def build(root=".", today=None):
    root = Path(root)
    today = today or date.today()
    entries = json.loads((root / "data" / "sdks.json").read_text())
    sp = root / "data" / "status.json"
    status = json.loads(sp.read_text()) if sp.exists() else {}
    site = root / "site"
    if site.exists():
        shutil.rmtree(site)
    (site / "ics").mkdir(parents=True)
    (site / "data").mkdir()
    (site / "index.html").write_text(render_index(entries, status, today))
    (site / "feed.xml").write_text(render_rss(entries))
    (site / "calendar.ics").write_text(ics.render(entries), newline="")
    for key, name in sdks(entries):
        sub = [e for e in entries if e["key"] == key]
        (site / "ics" / f"{key}.ics").write_text(ics.render(sub, name=f"{name} sunsets"), newline="")
    for f in ("sdks.json", "status.json"):
        if (root / "data" / f).exists():
            shutil.copy(root / "data" / f, site / "data" / f)
    (site / ".nojekyll").write_text("")
    return site


if __name__ == "__main__":
    print(build(*sys.argv[1:]))
