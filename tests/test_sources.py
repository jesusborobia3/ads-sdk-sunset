from datetime import date
from pathlib import Path

import pytest

from adsunset.build import collect, fixture_name
from adsunset.sources import GOOGLE_SDKS, google_table, parse_date, parse_range

FIX = Path(__file__).parent / "fixtures"


def rows(key):
    return google_table(key, (FIX / fixture_name(key)).read_text())


def by_label(key):
    return {r["label"]: r for r in rows(key)}


def test_parse_date_forms():
    assert parse_date("June 30, 2026") == (date(2026, 6, 30), "day")
    assert parse_date("June, 30 2023") == (date(2023, 6, 30), "day")  # Google typo
    assert parse_date("Q2 2029") == (date(2029, 4, 1), "quarter")
    assert parse_date("Q1 2027") == (date(2027, 1, 1), "quarter")
    assert parse_date("Prior to June 2022") == (None, "unknown")


def test_parse_range_forms():
    assert parse_range("v25.x.x") == ("25.x.x", "25.x.x")
    assert parse_range("v7.x.x - v19.x.x") == ("7.x.x", "19.x.x")
    assert parse_range("8.0.0 - 9.x.x") == ("8.0.0", "9.x.x")
    assert parse_range("v9.1.0 and below") == ("0", "9.1.0")
    assert parse_range("v0.0.1 - v0.12.2+1") == ("0.0.1", "0.12.2+1")


def test_android_table():
    t = by_label("android")
    assert len(t) == 7
    assert t["v22.x.x"]["sunset"] == "2026-06-30"
    assert t["v22.x.x"]["status"] == "sunset"
    assert t["v23.x.x"]["deprecated"] == "2026-02-17"
    assert t["v7.x.x - v19.x.x"]["min"] == "7.x.x"
    assert "maven:com.google.android.gms:play-services-ads" in t["v25.x.x"]["packages"]


def test_ios_quarter_and_footnote():
    t = by_label("ios")
    assert len(t) == 7
    assert t["v11.x.x"]["sunset"] == "2027-04-01"
    assert t["v11.x.x"]["sunset_precision"] == "quarter"
    assert "two months ahead" in t["v11.x.x"]["note"]
    assert t["v10.x.x"]["sunset_precision"] == "day"


def test_unity_typo_row():
    t = by_label("unity")
    assert len(t) == 7
    assert t["v3.0.0 - 5.4.0"]["sunset"] == "2023-06-30"


def test_flutter_and_cpp():
    f = by_label("flutter")
    assert len(f) == 7
    assert f["v3.0.0 - 4.0.0"]["sunset"] == "2026-06-30"
    c = by_label("cpp")
    assert len(c) == 6
    assert c["v9.1.0 and below"]["released"] is None


def test_next_gen_prerelease_rows():
    t = by_label("android-next-gen")
    assert set(t) == {"v1.x.x", "v0.x.x-beta", "v0.x.x-alpha"}
    assert t["v0.x.x-alpha"]["sunset"] == "2027-06-30"


def test_ad_manager_pages_match_admob():
    """Same SDK: the Ad Manager pages must carry the same rows."""
    for plat in ("android", "ios"):
        am = google_table(plat, (FIX / f"ad-manager_mobile-ads-sdk_{plat}.txt").read_text())
        assert [(r["label"], r["sunset"]) for r in am] == [(r["label"], r["sunset"]) for r in rows(plat)]


def test_missing_table_raises():
    with pytest.raises(ValueError):
        google_table("android", "nothing here")


def test_collect_offline_and_fallback():
    entries, status = collect(offline=True)
    assert all(s["ok"] for s in status.values())
    assert len(entries) == 7 + 3 + 7 + 7 + 7 + 6 + 1
    assert any(e["key"] == "ironsource-ads" and e["sunset"] == "2026-12-31" for e in entries)
    sunsets = [e["sunset"] or "9999" for e in entries]
    assert sunsets == sorted(sunsets)


def test_collect_keeps_previous_on_failure(monkeypatch, tmp_path):
    import adsunset.build as b
    prev, _ = collect(offline=True)
    monkeypatch.setattr(b, "FIXTURES", tmp_path)  # every fixture now missing
    entries, status = b.collect(offline=True, previous=prev)
    assert not status["android"]["ok"] and status["android"]["kept"] == 7
    assert len(entries) == len(prev)


def test_every_sdk_has_a_fixture():
    for key in GOOGLE_SDKS:
        assert (FIX / fixture_name(key)).exists()
