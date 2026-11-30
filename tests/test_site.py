import json
import xml.dom.minidom
from datetime import date

from adsunset import site
from adsunset.build import collect

TODAY = date(2026, 11, 30)


def _repo(tmp_path, entries=None, status=None):
    if entries is None:
        entries, st = collect(offline=True, today=TODAY)
        status = status or {"checked": "2026-11-30T00:00:00+00:00", "sources": st}
    (tmp_path / "data").mkdir(exist_ok=True)
    (tmp_path / "data" / "sdks.json").write_text(json.dumps(entries))
    (tmp_path / "data" / "status.json").write_text(json.dumps(status or {"sources": {}}))
    return entries


def test_site_has_one_ics_per_sdk_and_all_files(tmp_path):
    entries = _repo(tmp_path)
    out = site.build(tmp_path, today=TODAY)
    assert {p.stem for p in (out / "ics").glob("*.ics")} == {e["key"] for e in entries}
    for f in ("index.html", "feed.xml", "calendar.ics", "data/sdks.json", "data/status.json", ".nojekyll"):
        assert (out / f).exists(), f
    unity = (out / "ics" / "unity.ics").read_text()
    assert "Unity Plugin" in unity and "Flutter" not in unity
    assert "X-WR-CALNAME:" in unity and "sunsets" in unity


def test_state_follows_dates_not_page_label():
    e = {"deprecated": "2024-06-17", "sunset": "2025-06-17"}
    assert site.state(e, TODAY) == "sunset"
    assert site.state({"deprecated": "2026-02-17", "sunset": "2027-06-30"}, TODAY) == "deprecated"
    assert site.state({"deprecated": "2027-06-30", "sunset": "2028-06-30"}, TODAY) == "supported"


def test_quarter_dates_shown_as_quarter():
    e = {"sunset": "2027-04-01", "sunset_precision": "quarter"}
    assert site.when(e, "sunset") == "Q2 2027"
    assert site.when({"sunset": "2026-12-31", "sunset_precision": "day"}, "sunset") == "2026-12-31"
    assert site.when({}, "sunset") == "not announced"


def test_next_sunset_per_sdk_on_real_tables(tmp_path):
    entries = _repo(tmp_path)
    assert site.next_sunset(entries, "ironsource-ads", TODAY)["sunset"] == "2026-12-31"
    assert site.next_sunset(entries, "android", TODAY)["label"] == "v23.x.x"
    html = site.render_index(entries, {"sources": {}}, TODAY)
    assert html.count('<tr data-sdk="') == len(entries)
    assert html.count('class="card"') == len({e["key"] for e in entries})
    assert "(31 days)" in html  # ironSource from 2026-11-30


def test_failed_source_is_flagged():
    html = site.render_index([], {"sources": {"ios": {"ok": False}}}, TODAY)
    assert "could not read: ios" in html


def test_rss_valid_and_tracks_changes():
    first, _ = collect(offline=True, today=date(2026, 11, 1))
    rss = site.render_rss(first)
    xml.dom.minidom.parseString(rss)
    # Sunsets already past when first read are history, not news.
    assert "2023-06-30" not in rss and "ironSource" in rss
    moved = json.loads(json.dumps(first))
    for e in moved:
        if e["key"] == "ironsource-ads":
            e["sunset"] = "2026-12-01"
    second, _ = collect(offline=True, previous=moved, today=TODAY)
    iron = [e for e in second if e["key"] == "ironsource-ads"][0]
    assert iron["sunset_seen"] == "2026-11-30" and iron["previous_sunset"] == "2026-12-01"
    assert "(was 2026-12-01)" in site.render_rss(second)
    same = [e for e in second if e["key"] == "android" and e["label"] == "v23.x.x"][0]
    assert same["sunset_seen"] == "2026-11-01" and "previous_sunset" not in same
    # A third run with no change keeps the stamp and the old date.
    third, _ = collect(offline=True, previous=json.loads(json.dumps(second)), today=date(2026, 12, 7))
    iron3 = [e for e in third if e["key"] == "ironsource-ads"][0]
    assert iron3["sunset_seen"] == "2026-11-30"


def test_cards_order_and_all_past(tmp_path):
    entries = _repo(tmp_path)
    keys = [k for k, _ in site.sdks(entries)]
    assert keys[0] == "ironsource-ads" and keys[-1] == "ima-ios" and keys.index("cpp") == 6
    html = site.render_index(entries, {"sources": {}}, TODAY)
    cpp = html.split('class="card" data-sdk="cpp"')[1].split("</div>")[0]
    assert "past its sunset" in cpp
